"""Durable read-only inventory queue, consumed by one managed worker.

Claims commit before networking. Interrupted work is never silently replayed.
Only authorized workbook addresses are persisted; credentials are loaded at work
execution time and remain in the existing transport's runtime credential objects.
"""
import json
from contextvars import ContextVar
from orbitflow.cancellation import cancellation_scope,ExecutionCancelled
_active_job=ContextVar('backend_active_job',default=None)
import hashlib
import re
from ipaddress import ip_address
from datetime import datetime, timezone
from uuid import uuid4

from orbitflow.inventory.sqlite_store import SqliteInventoryStore
from orbitflow.inventory_refresh import refresh_inventory_from_excel
from .security import audit


class QueueFull(ValueError):
    """The bounded pending queue cannot accept more work."""


class SubmissionConflict(ValueError):
    """An actor reused a submission key with different ordered targets."""


class InventoryJobs:
    def __init__(self, database, workbook, *, run_root='outputs/runs/inventory_refresh', log_root='outputs/logs'):
        self.database, self.workbook = database, workbook
        self.run_root, self.log_root = run_root, log_root

    def _diagnostic(self,event,**metadata):
        """Only the exclusive worker writes this rotating jobs log."""
        try:
            from orbitflow.logging import module_logger
            metadata.setdefault('job_id',_active_job.get() or '-')
            with module_logger('jobs','jobs',log_root=self.log_root) as (logger,_):
                logger.info('Job lifecycle',extra=dict(event=event,workflow='read_only_collection',run_diagnostic=True,**metadata))
            return True
        except Exception:
            return False

    def submit(self, actor_id, addresses, *, idempotency_key=None, capabilities=None, scopes=None,mac_options=None,compliance_options=None,backup=False):
        """Accept once per actor/key, including after completion or workbook edits.

        Keys are opaque, case-sensitive ASCII identifiers (1–128 characters).
        Only their digest is retained. A retry must preserve target order.
        The receipt and queue/audit/event insertion share one transaction.
        """
        requested = list(addresses)
        from .producers import core_selection
        selection = core_selection(capabilities, scopes) if capabilities is not None else None
        if mac_options is not None:
            if capabilities is not None or scopes:
                raise ValueError('Select one collection kind')
            from .mac_scopes import mac_selection
            selection=mac_selection(**mac_options)
        if compliance_options is not None:
            if selection is not None or scopes:raise ValueError('Select one collection kind')
            from orbitflow.compliance.policy import parse_policy
            from dataclasses import asdict
            from .compliance_projection import digest
            policy=parse_policy(compliance_options)
            policy_digest=digest(asdict(policy))
            selection=dict(kind='compliance',capabilities=['compliance'],scopes={'compliance':policy_digest},policy=compliance_options,policy_digest=policy_digest)
        if backup:
            if backup is not True or selection is not None or scopes:raise ValueError('Select one collection kind')
            selection=dict(kind='backup',capabilities=['backup'],scopes={'backup':None})
        if selection is None and scopes:
            raise ValueError('Core capabilities required for scopes')
        for address in requested:
            ip_address(address)
        if (not requested or len(requested) > 1500 or len(set(requested)) != len(requested)):
            raise ValueError('Select unique authorized workbook targets')
        key_digest = None
        if idempotency_key is not None:
            if not isinstance(idempotency_key, str) or re.fullmatch(r'[A-Za-z0-9._:-]{1,128}', idempotency_key) is None:
                raise ValueError('Invalid idempotency key')
            key_digest = hashlib.sha256(idempotency_key.encode('ascii')).hexdigest()
        def receipt(connection):
            if key_digest is None:
                return None
            row = connection.exec_driver_sql(
                'SELECT j.job_id, j.targets, c.selection FROM inventory_submission_keys k JOIN inventory_jobs j ON j.job_id=k.job_id LEFT JOIN core_job_requests c ON c.job_id=j.job_id WHERE k.actor_id=? AND k.key_digest=?',
                (actor_id, key_digest)).first()
            if row is not None and (json.loads(row[1]) != requested or (json.loads(row[2]) if row[2] else None) != selection):
                raise SubmissionConflict('Submission key already used for different targets')
            return row[0] if row else None
        # Resolve an accepted request before workbook validation: a deleted
        # target must not prevent recovery of an already accepted job identity.
        with self.database.engine.connect() as connection:
            existing = receipt(connection)
        if existing is not None:
            return existing
        from .workbook import WorkbookTargets
        available = WorkbookTargets(self.database, self.workbook).addresses()
        if (not requested or len(requested) > 1500 or len(set(requested)) != len(requested)
                or any(available.count(ip) != 1 for ip in requested)):
            raise ValueError('Select unique authorized workbook targets')
        job_id = str(uuid4())
        with self.database.transaction() as connection:
            existing = receipt(connection)
            if existing is not None:
                return existing
            from .queue_limits import pending_count,PENDING_LIMIT
            if pending_count(connection)>=PENDING_LIMIT:
                raise QueueFull('Inventory queue is full')
            connection.exec_driver_sql('INSERT INTO inventory_jobs (job_id, actor_id, targets, state, run_path, created_at) VALUES (?, ?, ?, ?, NULL, ?)',
                (job_id, actor_id, json.dumps(requested), 'queued', datetime.now(timezone.utc).isoformat()))
            audit(connection, actor_id, 'inventory_refresh_queued', job_id)
            if selection is not None:
                connection.exec_driver_sql('INSERT INTO core_job_requests(job_id,selection) VALUES (?,?)', (job_id,json.dumps(selection,sort_keys=True)))
            if key_digest is not None:
                connection.exec_driver_sql('INSERT INTO inventory_submission_keys VALUES (?, ?, ?)',
                                           (actor_id, key_digest, job_id))
        return job_id

    def get(self, job_id):
        # One SQLite snapshot: terminal state and progressive counts must agree.
        with self.database.engine.connect() as connection:
            connection.exec_driver_sql('BEGIN')
            row = connection.exec_driver_sql('SELECT job_id, state, run_path, error_category, targets FROM inventory_jobs WHERE job_id=?', (job_id,)).first()
            if row is None:
                return None
            result = dict(row._mapping)
            result['cancellation_requested']=connection.exec_driver_sql('SELECT 1 FROM job_cancellations WHERE job_id=?',(job_id,)).first() is not None
            result['requested'] = len(json.loads(result.pop('targets')))
            result['outcomes'] = [dict(item._mapping) for item in connection.exec_driver_sql(
                'SELECT position, management_ip, status, stage, error_category, attempted_at FROM inventory_job_outcomes WHERE job_id=? ORDER BY position', (job_id,))]
            core = connection.exec_driver_sql('SELECT selection,collection_complete FROM core_job_requests WHERE job_id=?', (job_id,)).first()
            if core:
                result.update(json.loads(core[0]))
                result['capability_outcomes'] = [dict(item._mapping) for item in connection.exec_driver_sql(
                    'SELECT position,management_ip,device_id,capability,scope,status,projection_status FROM job_capability_outcomes WHERE job_id=? ORDER BY position,capability', (job_id,))]
        result['succeeded'] = sum(item['status'] == 'refreshed' for item in result['outcomes'])
        result['completed'] = len(result['outcomes'])
        result['failed'] = result['completed'] - result['succeeded']
        result['unfinished'] = result['requested'] - result['completed']
        result['collection_state'] = (
            'not_started' if result['state'] == 'queued' else
            'collecting' if result['state'] == 'running' else
            'complete' if result['unfinished'] == 0 and result['error_category'] is None
                and result['state'] in {'completed', 'partial', 'failed'} else 'incomplete')
        if core:
            if core[1]:
                result['collection_state'] = 'complete'
            expected = result['requested'] * len(result['capabilities'])
            reconciled = len(result['capability_outcomes']) == expected and all(item['projection_status'] != 'pending' for item in result['capability_outcomes'])
            result['projection_state'] = 'complete' if core[1] and reconciled else ('pending' if result['state'] == 'running' else 'not_started' if result['state'] == 'queued' else 'incomplete')
        return result

    def cancel_requested(self,job_id):
        if job_id is None:return False
        with self.database.engine.connect() as c:
            return c.exec_driver_sql('SELECT 1 FROM job_cancellations WHERE job_id=?',(job_id,)).first() is not None

    def cancel(self,actor_id,job_id):
        from .authorization import AccessPolicy
        with self.database.transaction() as c:
            if not AccessPolicy(self.database).job_allowed(actor_id,job_id):raise PermissionError('Job cancellation not permitted')
            row=c.exec_driver_sql('SELECT state FROM inventory_jobs WHERE job_id=?',(job_id,)).first()
            prior=c.exec_driver_sql('SELECT 1 FROM job_cancellations WHERE job_id=?',(job_id,)).first()
            if prior is None:
                if row[0] not in {'queued','running'}:raise SubmissionConflict('Job already terminal')
                c.exec_driver_sql('INSERT INTO job_cancellations VALUES (?,?,?)',(job_id,actor_id,datetime.now(timezone.utc).isoformat()))
                audit(c,actor_id,'job_cancellation_requested',job_id)
                if row[0]=='queued':
                    c.exec_driver_sql("UPDATE inventory_jobs SET state='cancelled',error_category='cancelled' WHERE job_id=?",(job_id,))
                    audit(c,actor_id,'job_cancelled',job_id)
                else:
                    c.exec_driver_sql("INSERT INTO inventory_job_events(job_id,kind,state,completed,succeeded,created_at) SELECT job_id,'cancellation_requested',state,(SELECT count(*) FROM inventory_job_outcomes WHERE job_id=?),(SELECT count(*) FROM inventory_job_outcomes WHERE job_id=? AND status='refreshed'),? FROM inventory_jobs WHERE job_id=?",(job_id,job_id,datetime.now(timezone.utc).isoformat(),job_id))
        return self.get(job_id)

    def events(self, job_id, after=0):
        """Read at most 1000 committed events after an exclusive reconnect cursor."""
        if type(after) is not int or after < 0 or after > 9223372036854775807:
            raise ValueError('Invalid event cursor')
        with self.database.engine.connect() as connection:
            return [dict(row._mapping) for row in connection.exec_driver_sql(
                'SELECT event_id, kind, state, completed, succeeded, created_at FROM inventory_job_events WHERE job_id=? AND event_id>? ORDER BY event_id LIMIT 1000',
                (job_id, after))]

    def valid_cursor(self, job_id, cursor):
        """Zero starts replay; other cursors must belong to this job's journal.

        Event IDs are global, so gaps between this job's events are expected.
        Foreign or future IDs must never silently skip its durable progress.
        """
        if type(cursor) is not int or not 0 <= cursor <= 9223372036854775807:
            return False
        if cursor == 0:
            return True
        with self.database.engine.connect() as connection:
            return connection.exec_driver_sql(
                'SELECT 1 FROM inventory_job_events WHERE job_id=? AND event_id=?',
                (job_id, cursor)).first() is not None

    def recover(self):
        """At exclusive worker startup mark previously claimed jobs interrupted."""
        reconciled=[]
        with self.database.transaction() as connection:
            rows = connection.exec_driver_sql("SELECT job_id,run_path FROM inventory_jobs WHERE state='running'").all()
            for row in rows:
                cancelled=connection.exec_driver_sql('SELECT 1 FROM job_cancellations WHERE job_id=?',(row[0],)).first() is not None
                connection.exec_driver_sql('UPDATE inventory_jobs SET state=?,error_category=? WHERE job_id=?',('cancelled' if cancelled else 'interrupted','cancelled' if cancelled else None,row[0]))
                reconciled.append((row[0],'cancelled' if cancelled else 'interrupted'))
                if cancelled:audit(connection,'worker','job_cancellation_recovered',row[0])
                audit(connection, 'worker', 'inventory_refresh_interrupted', row[0])
                if row[1] is not None:
                    from .runs import RunRegistry
                    RunRegistry(self.database,(self.run_root,)).sync(connection,row[1])

        for job_id,state in reconciled:self._diagnostic('job_recovered',job_id=job_id,status=state)

    def run_next(self, transport_config, *, execution_config=None, authorize_actor=False):
        from orbitflow.run_catalog import catalog_scope
        token=_active_job.set(None)
        try:
            with catalog_scope(self.database,backend=True),cancellation_scope(lambda:self.cancel_requested(_active_job.get())):
                result=self._run_next(transport_config,execution_config=execution_config,authorize_actor=authorize_actor)
                if result is not None and not self._diagnostic('job_finished',status=result['state'],completed_count=result['completed']):
                    try:
                        with self.database.transaction() as c:audit(c,'worker','job_diagnostics_unavailable',result['job_id'],'failed')
                    except Exception:pass
                return result
        finally:_active_job.reset(token)

    def _run_next(self, transport_config, *, execution_config=None, authorize_actor=False):
        """Claim one queued job; use shared workers and transport, without Excel export.

        Caller owns the single worker lifecycle and readiness gating. Failures
        contain no arbitrary exception text. Per-target outcomes are retained in r.db and projected as they finish.
        """
        with self.database.transaction() as connection:
            row = connection.exec_driver_sql("SELECT job_id, targets, actor_id FROM inventory_jobs WHERE state='queued' ORDER BY created_at, job_id LIMIT 1").first()
            if row is None:
                return None
            job_id, targets, actor_id = row
            _active_job.set(job_id)
            core = connection.exec_driver_sql('SELECT selection FROM core_job_requests WHERE job_id=?', (job_id,)).scalar_one_or_none()
            selection = json.loads(core) if core else None
            connection.exec_driver_sql("UPDATE inventory_jobs SET state='running' WHERE job_id=?", (job_id,))
            audit(connection, 'worker', 'inventory_refresh_started', job_id)
        self._diagnostic('job_started',actor_id=actor_id)
        state, path, category = 'failed', None, None
        def retain(spool_path):
            nonlocal path
            path = spool_path
            with self.database.transaction() as connection:
                connection.exec_driver_sql('UPDATE inventory_jobs SET run_path=? WHERE job_id=?', (str(path), job_id))
                from .runs import RunRegistry
                RunRegistry(self.database,(self.run_root,)).register(connection,path,job_id)
            self._diagnostic('job_run_registered',run_id=path.name)
        def record_attempt(attempt, captures=None):
            position, address, _, status, stage, _, attempted_at, _ = attempt
            # Public categories are fixed; arbitrary exception class/text stays private.
            requested = json.loads(targets)
            if (type(position) is not int or position < 1 or position > len(requested)
                    or requested[position - 1] != address or status not in {'refreshed', 'failed'}):
                raise ValueError('Invalid job outcome association')
            safe_category = ('permission_denied' if stage == 'authorization' else 'incomplete_scope' if stage=='coverage' else 'device_failure') if status == 'failed' else None
            with self.database.transaction() as connection:
                if connection.exec_driver_sql('SELECT 1 FROM inventory_job_outcomes WHERE job_id=? AND management_ip=?', (job_id, address)).first():
                    raise ValueError('Duplicate job outcome')
                connection.exec_driver_sql('INSERT INTO inventory_job_outcomes VALUES (?, ?, ?, ?, ?, ?, ?)',
                    (job_id, position, address, status, stage, safe_category, str(attempted_at)))
                if selection is not None:
                    captured = {item['capability']:item for item in (captures or ())}
                    if len(captured) != len(captures or ()) or set(captured) - set(selection['capabilities']):
                        raise ValueError('Invalid capability outcome association')
                    if any(item.get('scope') != selection['scopes'][capability] for capability,item in captured.items()):
                        raise ValueError('Invalid capability scope association')
                    for capability in selection['capabilities']:
                        item = captured.get(capability)
                        connection.exec_driver_sql('INSERT INTO job_capability_outcomes VALUES (?,?,?,?,?,?,?,?)',
                            (job_id,position,address,item['device_id'] if item else None,capability,selection['scopes'][capability],
                             ('success' if item.get('complete_for_scope',item['success']) else 'incomplete') if item and item['success'] else 'failed' if item else 'not_collected','pending' if item else 'not_applicable'))
            self._diagnostic('job_outcome',input_position=position,status=status,stage=stage,error_category=safe_category or '-')
        def core_attempt(position, address, payload):
            errors = payload[2]
            captures = payload[4] if len(payload) > 4 else []
            stage = errors[0][2] if errors else 'complete'
            attempt = (position,address,(), 'failed' if errors or not captures else 'refreshed', stage,'',datetime.now(timezone.utc),())
            record_attempt(attempt, captures)
        def mac_attempt(position,address,payload):
            item=payload[5] if len(payload)>5 else None
            errors=payload[3]
            stage='complete' if item and item['success'] else errors[0][1] if errors else 'identity'
            complete=item is not None and item['success'] and item.get('complete_for_scope',item['success'])
            if item and item['success'] and not complete:
                stage='coverage'
            record_attempt((position,address,(),'refreshed' if complete else 'failed',stage,'',datetime.now(timezone.utc),()),[item] if item else [])
        def compliance_attempt(position,address,payload):
            item=payload.get('capture')
            if item is not None:
                item=dict(item,capability='compliance',scope=selection['policy_digest'])
            success=bool(item and item['success'])
            record_attempt((position,address,(),'refreshed' if success else 'failed','complete' if success else 'collection','',datetime.now(timezone.utc),()),[item] if item else [])
        def backup_attempt(position,address,payload):
            item=payload.get('capture')
            attempt=payload.get('attempt')
            capture=dict(item,capability='backup',scope=None,success=True,complete_for_scope=True) if item else dict(attempt,capability='backup',scope=None,complete_for_scope=False) if attempt else None
            record_attempt((position,address,(),'refreshed' if item else 'failed','complete' if item else attempt['stage'] if attempt else 'collection','',datetime.now(timezone.utc),()),[capture] if capture else [])
        def collection_complete():
            with self.database.transaction() as connection:
                connection.exec_driver_sql('UPDATE core_job_requests SET collection_complete=1 WHERE job_id=?', (job_id,))
        def projected(position, capability, disposition):
            with self.database.transaction() as connection:
                updated = connection.exec_driver_sql('UPDATE job_capability_outcomes SET projection_status=? WHERE job_id=? AND position=? AND capability=?',
                    (disposition,job_id,position,capability))
                if updated.rowcount != 1:
                    raise ValueError('Missing capability outcome')
            self._diagnostic('job_projection',input_position=position,stage_id=capability,outcome=disposition)
        try:
            from .authorization import AccessPolicy
            policy = AccessPolicy(self.database)
            def authorize_target(address):
                if self.cancel_requested(job_id):raise ExecutionCancelled()
                if authorize_actor and not policy.allows(actor_id, management_ip=address, refresh=True):
                    raise PermissionError('Target permission revoked')
            if authorize_actor:
                for address in json.loads(targets):
                    authorize_target(address)
            requested = json.loads(targets)
            from .workbook import WorkbookTargets
            available = WorkbookTargets(self.database, self.workbook).addresses()
            if any(available.count(ip) != 1 for ip in requested):
                raise ValueError('Target authorization changed')
            if selection is None:
                path = refresh_inventory_from_excel(self.workbook, transport_config,
                    inventory_path=self.database.path, export_path=self.database.path.parent / 'unused-export.xlsx',
                    inventory_store=SqliteInventoryStore(self.database), export=False,
                    target_addresses=requested, on_spool_created=retain, on_attempt=record_attempt,
                    authorize_target=authorize_target,
                    spool_root=self.run_root, log_root=self.log_root, execution_config=execution_config)
            elif selection.get('kind')=='backup':
                from orbitflow.configuration_backup import run_backup
                from orbitflow.targets import load_targets
                from orbitflow.terminal_progress import QuietOutput
                by_address={item['management_ip']:item for item in load_targets(self.workbook)}
                run_backup([by_address[ip] for ip in requested],transport_config,
                    inventory_path=self.database.path,spool_root=self.run_root,log_root=self.log_root,output=QuietOutput(),export=False,
                    execution_config=execution_config,authorize_target=authorize_target,on_spool_created=retain,
                    on_attempt=backup_attempt,on_collection_complete=collection_complete,on_projection=projected)
            elif selection.get('kind')=='compliance':
                from orbitflow.vlan_compliance import collect_compliance
                from orbitflow.compliance.policy import parse_policy
                from orbitflow.targets import load_targets
                from orbitflow.terminal_progress import QuietOutput
                from types import SimpleNamespace
                by_address={item['management_ip']:item for item in load_targets(self.workbook)}
                provider=SimpleNamespace(load=lambda:parse_policy(selection['policy']))
                run=collect_compliance([by_address[ip] for ip in requested],transport_config,policy_provider=provider,
                    inventory_path=self.database.path,spool_root=self.run_root,log_root=self.log_root,output=QuietOutput(),
                    execution_config=execution_config,authorize_target=authorize_target,on_spool_created=retain,
                    on_attempt=compliance_attempt,on_collection_complete=collection_complete,on_projection=projected)
                path=run.spool_path
            elif selection.get('kind')=='mac':
                from orbitflow.mac_lookup import run_lookup
                from orbitflow.targets import load_targets
                by_address={item['management_ip']:item for item in load_targets(self.workbook)}
                path=run_lookup([by_address[ip] for ip in requested],transport_config,
                    mac=selection['mac'],vlan=selection['vlan'],xr_location=selection['xr_location'],
                    inventory_path=self.database.path,inventory_store=SqliteInventoryStore(self.database),export=False,
                    authorize_target=authorize_target,on_spool_created=retain,on_attempt=mac_attempt,
                    on_collection_complete=collection_complete,on_projection=projected,
                    spool_root=self.run_root,log_root=self.log_root,execution_config=execution_config)
            else:
                from orbitflow.reporting import run_report
                from orbitflow.targets import load_targets
                from orbitflow.terminal_progress import QuietOutput
                by_address = {item['management_ip']:item for item in load_targets(self.workbook)}
                path = run_report([by_address[ip] for ip in requested],transport_config,
                    inventory_path=self.database.path,inventory_store=SqliteInventoryStore(self.database),export=False,
                    capabilities=selection['capabilities'],scopes=selection['scopes'],authorize_target=authorize_target,
                    on_spool_created=retain,on_attempt=core_attempt,on_collection_complete=collection_complete,on_projection=projected,
                    spool_root=self.run_root,log_root=self.log_root,execution_config=execution_config,output=QuietOutput())
            result = self.get(job_id)
            failed, succeeded = result['failed'], result['succeeded']
            if failed + succeeded != len(requested):
                raise ValueError('Incomplete recorded outcomes')
            state = 'partial' if failed and succeeded else ('failed' if failed else 'completed')
            if selection is not None and failed and any(item['status'] == 'success' for item in result['capability_outcomes']):
                state = 'partial'
        except ExecutionCancelled:
            state,category='cancelled','cancelled'
        except Exception as exc:
            self._diagnostic('job_failure',error_category=type(exc).__name__,stage='collection')
            state, category = 'failed', 'collection_failed' if selection is not None else 'refresh_failed'
        with self.database.transaction() as connection:
            if connection.exec_driver_sql('SELECT 1 FROM job_cancellations WHERE job_id=?',(job_id,)).first():
                state,category='cancelled','cancelled'
                audit(connection,'worker','job_cancelled',job_id)
            connection.exec_driver_sql('UPDATE inventory_jobs SET state=?, run_path=?, error_category=? WHERE job_id=?',
                                       (state, str(path) if path else None, category, job_id))
            audit(connection, 'worker', 'inventory_refresh_finished', job_id, state)
            if path is not None:
                from .runs import RunRegistry
                RunRegistry(self.database,(self.run_root,)).sync(connection,path)
        return self.get(job_id)
