"""Secret-free manual intents; confirmed requests own execution, never queue passwords."""
from datetime import datetime, timedelta, timezone
import ipaddress
import json
from pathlib import Path
from uuid import UUID, uuid4

from orbitflow.configuration import manual
from orbitflow.configuration.manual_auth import authorize
from orbitflow.config import ExecutionConfig
from orbitflow.result_spool import _lease
from orbitflow.run_catalog import catalog_scope
from .authorization import Administration
from .runs import RunConflict, RunUnavailable, RunRegistry, now
from .security import audit, digest
from .job_diagnostics import record as diagnostic
from .workbook import WorkbookTargets


class ManualOperations:
    """Synchronous explicit confirmation with durable status and no write replay.

    The managed worker must be stopped during manual confirmation. Both paths own
    the same OS worker lock, so manual writes never introduce another device pool.
    Request secrets remain in memory and are resubmitted after preparation; an
    interrupted confirmed request becomes unknown, never queued or resumed.
    """
    def __init__(self, database, workbook='data/input/devices.xlsx', *,
                 profile_path='data/sys_config/configuration-profile.toml', transport_config=None,
                 run_root='outputs/runs/manual_configuration', reports_root='outputs/reports/manual_configuration',
                 backups_root='outputs/backups/configuration', readiness=None):
        self.database, self.workbook = database, workbook
        self.profile_path, self.transport_config = profile_path, transport_config
        self.run_root, self.reports_root, self.backups_root = map(Path, (run_root, reports_root, backups_root))
        self.readiness = readiness

    def _profile(self):
        from orbitflow.environment import load_profile
        return load_profile(self.profile_path)

    def _password(self, profile, password, actor, resource):
        import time
        key=digest('manual-authorization:'+actor)
        stamp=time.time()
        with self.database.transaction() as c:
            Administration._admin(c,actor)
            prior=c.exec_driver_sql('SELECT window_start,attempts FROM login_attempts WHERE account_key=?',(key,)).first()
            count=prior[1] if prior and stamp-prior[0]<60 else 0
            throttled=count>=5
            if throttled:
                audit(c,actor,'manual_authorization_throttled',resource,'denied')
            else:
                c.exec_driver_sql('INSERT INTO login_attempts VALUES (?,?,?) ON CONFLICT(account_key) DO UPDATE SET window_start=excluded.window_start,attempts=excluded.attempts',(key,prior[0] if count else stamp,count+1))
        if throttled:raise PermissionError('Manual authorization denied')
        try:
            authorize(profile,password)
        except ValueError:
            with self.database.transaction() as c:audit(c,actor,'manual_authorization_denied',resource,'denied')
            raise PermissionError('Manual authorization denied') from None
        with self.database.transaction() as c:
            Administration._admin(c,actor)
            c.exec_driver_sql('DELETE FROM login_attempts WHERE account_key=?',(key,))

    def _input(self, inputs, concurrency, settings):
        if type(inputs) is not list or not 1 <= len(inputs) <= 1500:
            raise ValueError('Invalid manual input count')
        if sum(len(item.get('commands','').encode('utf-8')) for item in inputs)>8*1024*1024:
            raise ValueError('Manual input exceeds byte limit')
        rows = []
        for item in inputs:
            if set(item) != {'source_row', 'management_ip', 'commands'}:
                raise ValueError('Invalid manual row schema')
            if type(item['source_row']) is not int or item['source_row'] < 2:
                raise ValueError('Invalid source row')
            rows.append(dict(source_row=item['source_row'], management_ip=str(ipaddress.ip_address(item['management_ip'])),
                             commands=manual.commands(item['commands']), error=''))
        if len({r['source_row'] for r in rows}) != len(rows):
            raise ValueError('Duplicate row identity')
        rows.sort(key=lambda row: row['source_row'])
        config = ExecutionConfig(concurrency)
        capture = manual.CaptureSettings(**(settings or {}))
        return rows, config, capture, manual.summary(rows, config, capture)

    def _row(self, c, actor, identity):
        Administration._admin(c, actor)
        row = c.exec_driver_sql('SELECT * FROM manual_operations WHERE operation_id=?', (identity,)).first()
        if row is None:
            raise RunUnavailable('Manual operation unavailable')
        return dict(row._mapping)

    def _transition(self, c, item, state, actor, action):
        c.exec_driver_sql('UPDATE manual_operations SET state=?,updated_at=? WHERE operation_id=?', (state, now(), item['operation_id']))
        audit(c, actor, action, item['operation_id'], state)

    def _lease(self, identity):
        if str(UUID(identity)) != identity:
            raise RunUnavailable('Invalid manual operation identity')
        root = self.database.path.parent / 'manual_operations' / identity
        if root.resolve() != root:
            raise RunUnavailable('Linked execution lease')
        root.mkdir(parents=True, exist_ok=True, mode=0o700)
        return _lease(root)

    def _targets(self, actor, rows):
        with self.database.engine.connect() as c:
            Administration._admin(c, actor)
        available = WorkbookTargets(self.database, self.workbook).addresses()
        for address in {r['management_ip'] for r in rows}:
            if available.count(address) != 1:
                raise PermissionError('Manual target unavailable')

    def prepare(self, actor, inputs, password, concurrency=1, settings=None):
        with self.database.engine.connect() as c:
            Administration._admin(c, actor)
        self._password(self._profile(), password, actor, 'preparation')
        rows, _, _, summary = self._input(inputs, concurrency, settings)
        self._targets(actor, rows)
        identity = str(uuid4())
        stamp = now()
        expiry = (datetime.now(timezone.utc) + timedelta(minutes=15)).isoformat()
        with self.database.transaction() as c:
            Administration._admin(c, actor)
            c.exec_driver_sql('INSERT INTO manual_operations(operation_id,actor_id,summary_digest,summary,state,created_at,updated_at,expires_at) VALUES (?,?,?,?,?,?,?,?)',
                             (identity, actor, summary['digest'], json.dumps(summary), 'awaiting_confirmation', stamp, stamp, expiry))
            audit(c, actor, 'manual_prepared', identity)
        return self.get(actor, identity)

    def get(self, actor, identity):
        with self.database.engine.connect() as c:
            item = self._row(c, actor, identity)
            run_id = c.exec_driver_sql('SELECT run_id FROM retained_runs WHERE path=?', (item['run_path'],)).scalar_one_or_none() if item['run_path'] else None
        return dict(operation_id=identity, actor_id=item['actor_id'], summary=json.loads(item['summary']),
                    summary_digest=item['summary_digest'], state=item['state'], cancellation_requested=bool(item['cancellation_requested']),
                    requires_review=item['state'] in {'unknown','partial'} or bool(item['run_path'] and item['state']=='cancelled'),
                    run_id=run_id, created_at=item['created_at'], updated_at=item['updated_at'], expires_at=item['expires_at'])

    def cancel(self, actor, identity):
        with self.database.transaction() as c:
            item = self._row(c, actor, identity)
            if item['state'] not in {'awaiting_confirmation', 'running', 'cancelled'}:
                raise RunConflict('Manual operation terminal')
            if not item['cancellation_requested']:
                c.exec_driver_sql('UPDATE manual_operations SET cancellation_requested=1,updated_at=? WHERE operation_id=?', (now(), identity))
                audit(c, actor, 'manual_cancellation_requested', identity)
            if item['state'] == 'awaiting_confirmation':
                self._transition(c, item, 'cancelled', actor, 'manual_cancelled')
        return self.get(actor, identity)

    def _cancelled(self, identity):
        with self.database.engine.connect() as c:
            return bool(c.exec_driver_sql('SELECT cancellation_requested FROM manual_operations WHERE operation_id=?', (identity,)).scalar_one())

    def recover(self, actor, identity):
        with self.database.engine.connect() as c:
            self._row(c, actor, identity)
        with self._lease(identity), self.database.transaction() as c:
            item = self._row(c, actor, identity)
            if item['state'] == 'running':
                self._transition(c, item, 'unknown', actor, 'manual_execution_interrupted')
        return self.get(actor, identity)

    def recover_interrupted(self):
        """Local service startup reconciliation; active leases are never changed."""
        with self.database.engine.connect() as c:
            ids=list(c.exec_driver_sql("SELECT operation_id FROM manual_operations WHERE state='running'").scalars())
        for identity in ids:
            try:
                with self._lease(identity),self.database.transaction() as c:
                    item=dict(c.exec_driver_sql('SELECT * FROM manual_operations WHERE operation_id=?',(identity,)).one()._mapping)
                    if item['state']=='running':
                        self._transition(c,item,'unknown','service_startup','manual_execution_interrupted')
            except BlockingIOError:continue

    def outcomes(self, actor, identity, limit=100, offset=0):
        if type(limit) is not int or not 1<=limit<=100 or type(offset) is not int or offset<0:
            raise ValueError('Invalid manual outcome page')
        with self.database.engine.connect() as c:
            item=self._row(c,actor,identity)
        if item['run_path'] is None:return dict(items=[],total=0,limit=limit,offset=offset)
        spool=RunRegistry(self.database,(self.run_root,))._spool(item['run_path'],'manual_configuration')
        rows={};saves={};unsafe=set()
        for event in manual.ResultJournal(spool.path/'events.jsonl').records():
            ip=event.get('management_ip')
            if event['kind']=='row_result':
                rows[event['source_row']]=dict(source_row=event['source_row'],management_ip=ip,
                    status=event['status'],attempted=event['attempted'],total=event['total'])
            elif event['kind']=='device_save_intent':saves[ip]='Unknown'
            elif event['kind']=='device_save_result':saves[ip]=event['save']
            elif event['kind']=='device_cleanup_failed':unsafe.add(ip)
        result=[]
        for key in sorted(rows):
            row=rows[key];save=saves.get(row['management_ip'],'Not initiated')
            row.update(save=save,unsafe_cleanup=row['management_ip'] in unsafe)
            if row['status']=='Commands completed' and save=='Saved':row['status']='Completed'
            result.append(row)
        return dict(items=result[offset:offset+limit],total=len(result),limit=limit,offset=offset)

    def events(self, actor, identity, after=0):
        if type(after) is not int or not 0 <= after <= 9223372036854775807:
            raise ValueError('Invalid cursor')
        with self.database.engine.connect() as c:
            self._row(c, actor, identity)
            if after and not c.exec_driver_sql('SELECT 1 FROM manual_operation_events WHERE operation_id=? AND event_id=?',(identity,after)).first():
                raise RunConflict('Invalid event cursor')
            return [dict(r._mapping) for r in c.exec_driver_sql('SELECT event_id,state,created_at FROM manual_operation_events WHERE operation_id=? AND event_id>? ORDER BY event_id LIMIT 1000',(identity,after))]

    def confirm(self, actor, identity, inputs, password, summary_digest, *, apply=False, concurrency=1, settings=None):
        if apply is not True:
            raise ValueError('Explicit manual apply required')
        with self.database.engine.connect() as c:
            item = self._row(c, actor, identity)
        if item['actor_id'] != actor:
            raise PermissionError('Preparing actor must confirm')
        if item['state'] != 'awaiting_confirmation':
            raise RunConflict('Manual operation cannot replay')
        profile = self._profile()
        self._password(profile, password, actor, identity)
        rows, config, capture, summary = self._input(inputs, concurrency, settings)
        if summary['digest'] != summary_digest or summary_digest != item['summary_digest']:
            raise RunConflict('Manual summary mismatch')
        self._targets(actor, rows)
        from .worker import worker_ownership, teleport_ready
        if self.transport_config is None or not (self.readiness or teleport_ready)(self.transport_config):
            raise RunConflict('Manual transport not ready')
        # This long-lived HTTP action is intentionally not a password-bearing queue.
        # Reject managed-worker coexistence before consuming the confirmed intent.
        try:
            with self._lease(identity), worker_ownership(self.database):
                return self._execute(actor, identity, rows, password, profile, config, capture, summary_digest)
        except RuntimeError as exc:
            if str(exc) == 'Managed inventory worker already running':
                raise RunConflict('Pause managed worker before manual execution') from None
            raise

    def _execute(self, actor, identity, rows, password, profile, config, capture, summary_digest):
        with self.database.transaction() as c:
            item = self._row(c, actor, identity)
            if item['state'] != 'awaiting_confirmation' or item['cancellation_requested'] or now() >= item['expires_at']:
                raise RunConflict('Manual operation expired or consumed')
            self._transition(c, item, 'running', actor, 'manual_execution_confirmed')
        def permission(address):
            with self.database.engine.connect() as c:
                item = self._row(c, actor, identity)
                if item['state'] != 'running' or item['cancellation_requested']:
                    raise PermissionError('Manual execution denied at boundary')
            self._targets(actor, [dict(management_ip=address)])
        def started(path):
            spool = RunRegistry(self.database, (self.run_root,))._spool(path, 'manual_configuration')
            with self.database.transaction() as c:
                entry = c.exec_driver_sql('SELECT run_id FROM retained_runs WHERE path=?', (str(spool.path),)).first()
                if entry is None:
                    raise RunUnavailable('Manual source not registered')
                c.exec_driver_sql('UPDATE manual_operations SET run_path=? WHERE operation_id=?', (str(spool.path), identity))
                c.exec_driver_sql("UPDATE retained_runs SET origin='backend' WHERE run_id=?", (entry[0],))
                c.exec_driver_sql('INSERT INTO run_dependencies VALUES (?,?)',(entry[0], 'manual:'+identity))
                audit(c, actor, 'manual_run_registered', identity)
        state = 'unknown'
        diagnostic(self.database,'execution_started',identity,workflow='manual_configuration',actor_id=actor)
        try:
            from orbitflow.targets import load_targets
            from orbitflow.transport import DeviceCredentials
            targets = load_targets(self.workbook)
            credentials = {}
            for address in {row['management_ip'] for row in rows}:
                permission(address)
                matches = [target for target in targets if target['management_ip'] == address]
                if len(matches) != 1:
                    raise PermissionError('Manual target no longer unique')
                target = matches[0]
                credentials[address] = DeviceCredentials(target['username'], target['password'], secret=target.get('secret'))
            with catalog_scope(self.database):
                path = manual.execute(rows, profile=profile, password=password, confirmation_digest=summary_digest,
                    credentials=credentials, transport_config=self.transport_config, execution_config=config, settings=capture,
                    inventory_path=self.database.path, run_root=self.run_root, reports_dir=self.reports_root, backups_dir=self.backups_root,
                    on_started=started, authorize_target=permission, cancellation_requested=lambda:self._cancelled(identity), export_report=False)
            spool = RunRegistry(self.database, (self.run_root,))._spool(path, 'manual_configuration')
            outcomes = list(spool.records())
            state = 'completed' if spool.manifest.get('collection_complete') is True and len(outcomes)==len(credentials) and all(record['status']=='success' for record in outcomes) else 'partial'
        except Exception as exc:
            diagnostic(self.database,'execution_failed',identity,workflow='manual_configuration',actor_id=actor,state='unknown',exception=exc)
            # No exception text, raw command or password escapes the durable intent.
            state = 'unknown'
        with self.database.transaction() as c:
            item = dict(c.exec_driver_sql('SELECT * FROM manual_operations WHERE operation_id=?',(identity,)).one()._mapping)
            if item['cancellation_requested'] and state != 'unknown':
                state = 'cancelled'
            self._transition(c, item, state, actor, 'manual_execution_finished')
        diagnostic(self.database,'execution_finished',identity,workflow='manual_configuration',actor_id=actor,state=state)
        return self.get(actor, identity)
