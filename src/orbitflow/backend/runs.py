"""Trusted-root run catalog and audited projection replay; never device execution.

Registers new application CLI/backend runs without importing historical paths.
The catalog preserves provenance separately from physical source identities.
"""
from datetime import datetime,timezone
from pathlib import Path
from contextlib import nullcontext
import json
from threading import Lock
import errno
import sqlite3
from uuid import uuid4
from orbitflow.run_catalog import APP_TASKS,PROTECTED_TASKS

from orbitflow.result_spool import ResultSpool
from .authorization import Administration
from .security import audit

READ_TASKS=set(APP_TASKS-PROTECTED_TASKS)
TASK_MODULES={
    'inventory_refresh':'orbitflow.inventory_refresh',
    'inventory_validation':'scripts.live_validate_inventory_batch',
    'interface_vlan_report':'orbitflow.reporting',
    'mac_table':'orbitflow.mac_lookup',
    'vlan_compliance':'orbitflow.vlan_compliance',
    'configuration_backup':'orbitflow.configuration_backup',
    'configuration_observation_v2':'orbitflow.configuration.v2.observation',
    'configuration_execution':'orbitflow.configuration.execution',
    'manual_configuration':'orbitflow.configuration.manual',
}
SOURCE_STATES={'created','collecting','collected','interrupted','consuming','consumed','partial_consumed','output_failed'}


class RunConflict(ValueError):
    """Evidence is busy, incomplete, unsupported or belongs to running collection."""


class RunUnavailable(ValueError):
    """Registered evidence is missing, outside trusted roots or invalid."""


class ReplayUnrecorded(RuntimeError):
    """Publication may have committed but completion recording failed."""


def now():
    return datetime.now(timezone.utc).isoformat()


class RunRegistry:
    def __init__(self,database,roots=None):
        self.database=database
        self.roots=tuple(Path(root).absolute() for root in (roots if roots is not None else ('outputs/runs','outputs/reports','outputs/backups')))
        self._replay_lock=Lock()

    def _safe_path(self,path):
        path=Path(path).absolute()
        if path.resolve()!=path or not any(path!=root and path.is_relative_to(root) for root in self.roots):
            raise RunUnavailable('Evidence is outside trusted roots')
        return path

    def _spool(self,path,task=None):
        path=self._safe_path(path)
        try:
            spool=ResultSpool(path)
        except (ValueError,OSError,sqlite3.Error):
            raise RunUnavailable('Evidence is unavailable') from None
        if (not isinstance(spool.manifest.get('task'),str) or spool.manifest.get('task') not in APP_TASKS
                or not isinstance(spool.manifest.get('status'),str) or spool.manifest.get('status') not in SOURCE_STATES
                or type(spool.manifest.get('collection_complete')) is not bool
                or (task is not None and spool.manifest.get('task')!=task)):
            raise RunUnavailable('Evidence task is not registered read-only work')
        return spool

    def register_cli(self,connection,spool):
        """Catalog new application runs only; physical IDs/paths are unchanged."""
        task=spool.manifest['task']
        if task not in APP_TASKS:
            raise RunUnavailable('Unknown application task')
        self._spool(spool.path,task)
        if connection.exec_driver_sql('SELECT 1 FROM retained_runs WHERE path=?',(str(spool.path),)).first():
            raise RunConflict('Run path is already registered')
        run_id=str(uuid4())
        timestamp=now()
        connection.exec_driver_sql('INSERT INTO retained_runs VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)',
            (run_id,None,task,str(spool.path),spool.manifest['status'],'pending' if task in {'mac_table','interface_vlan_report','vlan_compliance'} else 'not_applicable',timestamp,timestamp,
             spool.manifest['run_id'],'cli',int(task in PROTECTED_TASKS),None,None))
        audit(connection,'local_cli','run_registered',run_id)
        return run_id

    def register(self,connection,path,job_id):
        """Register before networking, in the caller's job/audit transaction."""
        spool=self._spool(path)
        request=connection.exec_driver_sql('SELECT selection FROM core_job_requests WHERE job_id=?',(job_id,)).scalar_one_or_none()
        expected='inventory_refresh' if request is None else 'configuration_backup' if json.loads(request).get('kind')=='backup' else 'vlan_compliance' if json.loads(request).get('kind')=='compliance' else 'mac_table' if json.loads(request).get('kind')=='mac' else 'interface_vlan_report'
        if spool.manifest['task']!=expected:
            raise RunConflict('Run task does not match its source job')
        same_path=connection.exec_driver_sql('SELECT run_id,source_job_id FROM retained_runs WHERE path=?',(str(spool.path),)).first()
        if same_path and same_path[1] is None:
            connection.exec_driver_sql("UPDATE retained_runs SET source_job_id=?,origin='backend',updated_at=? WHERE run_id=?",(job_id,now(),same_path[0]))
            connection.exec_driver_sql('UPDATE retained_runs SET protected=? WHERE run_id=?',(int(spool.manifest['task'] in PROTECTED_TASKS),same_path[0]))
            audit(connection,'worker','run_attached',same_path[0])
            return same_path[0]
        run_id=spool.manifest['run_id']
        existing=connection.exec_driver_sql('SELECT path,source_job_id FROM retained_runs WHERE run_id=?',(run_id,)).first()
        if existing:
            if tuple(existing)!=(str(spool.path),job_id):
                raise RunConflict('Run identity collision')
            return run_id
        timestamp=now()
        connection.exec_driver_sql('INSERT INTO retained_runs VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)',
            (run_id,job_id,spool.manifest['task'],str(spool.path),spool.manifest['status'],'pending',timestamp,timestamp,run_id,'backend',int(spool.manifest['task'] in PROTECTED_TASKS),None,None))
        audit(connection,'worker','run_registered',run_id)
        return run_id

    def sync(self,connection,path):
        """Record completed lifecycle without changing device/job outcome history."""
        row=connection.exec_driver_sql('SELECT run_id,source_job_id,task FROM retained_runs WHERE path=?',(str(Path(path).absolute()),)).first()
        if row is None:
            return
        try:
            spool=self._spool(path,row[2])
            state=spool.manifest['status']
            job_state=connection.exec_driver_sql('SELECT state FROM inventory_jobs WHERE job_id=?',(row[1],)).scalar_one_or_none() if row[1] else None
            if job_state=='interrupted' and not spool.manifest['collection_complete']:
                state='interrupted'
        except RunUnavailable:
            state='unavailable'
        expected=connection.exec_driver_sql('SELECT selection,collection_complete FROM core_job_requests WHERE job_id=?',(row[1],)).first()
        projection=connection.exec_driver_sql('SELECT projection_state FROM retained_runs WHERE run_id=?',(row[0],)).scalar_one() if row[1] is None else 'not_applicable'
        if expected:
            pending=connection.exec_driver_sql("SELECT count(*) FROM job_capability_outcomes WHERE job_id=? AND projection_status='pending'",(row[1],)).scalar_one()
            total=connection.exec_driver_sql('SELECT count(*) FROM job_capability_outcomes WHERE job_id=?',(row[1],)).scalar_one()
            targets=connection.exec_driver_sql('SELECT targets FROM inventory_jobs WHERE job_id=?',(row[1],)).scalar_one()
            count=len(json.loads(expected[0])['capabilities'])*len(json.loads(targets))
            projection='complete' if expected[1] and pending==0 and total==count else 'incomplete'
        connection.exec_driver_sql('UPDATE retained_runs SET state=?,projection_state=?,updated_at=? WHERE run_id=?',(state,projection,now(),row[0]))

    def _public(self,row,connection=None):
        value=dict(row._mapping)
        path=value.pop('path')
        value['protected']=bool(value['protected'])
        value['artifact_count']=0;value['artifact_size_bytes']=0
        with (nullcontext(connection) if connection is not None else self.database.engine.connect()) as c:
            for root,size in c.exec_driver_sql('SELECT r.path,a.size_bytes FROM protected_artifacts a JOIN protected_artifact_roots r USING(run_id,kind) WHERE a.run_id=? AND a.available=1',(value['run_id'],)):
                value['artifact_count']+=1
                if not Path(root).is_relative_to(Path(path)):value['artifact_size_bytes']+=size
        value.pop('cleanup_operation_id')
        value['module']=TASK_MODULES.get(value['task'],'unknown')
        value['collection_complete']=None
        if value['deleted_at'] is not None:
            value.update(availability='deleted',size_bytes=None,state='deleted')
            return value
        try:
            spool=self._spool(path,value['task'])
            if value['protected']:
                # Size inspection is not cleanup authority. Protected execution
                # directories legitimately contain summaries/journals/captures.
                import os,stat
                size=0;count=0
                for current,directories,files in os.walk(spool.path,followlinks=False):
                    for name in [*directories,*files]:
                        item=Path(current)/name
                        count+=1
                        if count>10000 or item.is_symlink():raise RunUnavailable('Protected size unavailable')
                        metadata=item.stat()
                        if stat.S_ISREG(metadata.st_mode):
                            if metadata.st_nlink!=1:raise RunUnavailable('Protected size unavailable')
                            size+=metadata.st_size
                        elif not stat.S_ISDIR(metadata.st_mode):raise RunUnavailable('Protected size unavailable')
                value['size_bytes']=size
            else:
                files,scratch=spool._cleanup_contents()
                value['size_bytes']=sum(item.stat().st_size for item in [*files,*(child for _,children in scratch for child in children)])
            value['collection_complete']=spool.manifest['collection_complete']
            value['availability']='available'
            if value['state'] not in {'replaying','replay_failed'} and not (value['state']=='interrupted' and not spool.manifest['collection_complete']):
                value['state']=spool.manifest['status']
        except (RunUnavailable,OSError,ValueError):
            value['availability']='unavailable'
            value['size_bytes']=None
        return value

    def list(self,*,limit=100,offset=0):
        if type(limit) is not int or not 1<=limit<=500 or type(offset) is not int or not 0<=offset<=2147483647:
            raise ValueError('Invalid run pagination')
        with self.database.engine.connect() as connection:
            connection.exec_driver_sql('BEGIN')
            total=connection.exec_driver_sql('SELECT count(*) FROM retained_runs').scalar_one()
            rows=connection.exec_driver_sql('SELECT * FROM retained_runs ORDER BY created_at DESC,run_id LIMIT ? OFFSET ?',(limit,offset)).all()
        return {'items':[self._public(row) for row in rows],'total':total,'limit':limit,'offset':offset}

    def get(self,run_id):
        with self.database.engine.connect() as connection:
            row=connection.exec_driver_sql('SELECT * FROM retained_runs WHERE run_id=?',(run_id,)).first()
        return self._public(row) if row else None

    def _visible(self,connection,actor_id):
        actor=connection.exec_driver_sql('SELECT role,disabled FROM users WHERE user_id=?',(actor_id,)).first()
        if actor is None or actor[1] or actor[0] not in {'admin','operator'}:
            raise PermissionError('Run history not permitted')
        if actor[0]=='admin':return '1=1',()
        # Current address ownership and group membership are checked in the
        # same read snapshot as pagination, including empty/unknown targets.
        return """protected=0 AND source_job_id IN (
            SELECT j.job_id FROM inventory_jobs j WHERE j.actor_id=?
            AND NOT EXISTS (SELECT 1 FROM json_each(j.targets) t WHERE NOT EXISTS (
                SELECT 1 FROM device_addresses a JOIN group_devices d ON a.device_id=d.device_id
                JOIN group_users u ON u.group_id=d.group_id
                WHERE a.management_ip=t.value AND u.user_id=?)))""",(actor_id,actor_id)

    @staticmethod
    def _filters(filters):
        allowed={'task':APP_TASKS,'module':set(TASK_MODULES.values()),
                 'origin':{'cli','backend'},'state':SOURCE_STATES|{'replaying','replay_failed','unavailable','deleted'},
                 'projection_state':{'pending','complete','incomplete','not_applicable'},
                 'availability':{'available','unavailable','deleted'}}
        if set(filters)-set(allowed)-{'protected','collection_complete'}:
            raise ValueError('Unknown catalog filter')
        for name,value in filters.items():
            if value is None:continue
            if name in {'protected','collection_complete'}:
                if type(value) is not bool:raise ValueError('Invalid catalog filter')
            elif not isinstance(value,str) or value not in allowed[name]:
                raise ValueError('Invalid catalog filter')
        return {key:value for key,value in filters.items() if value is not None}

    def _matching(self,connection,actor_id,filters):
        where,args=self._visible(connection,actor_id)
        # Read bounded cursor batches. Filesystem-derived availability/completeness
        # and manifest lifecycle are filtered before counting and pagination.
        cursor=connection.exec_driver_sql('SELECT * FROM retained_runs WHERE '+where+' ORDER BY created_at DESC,run_id',args)
        try:
            for batch in cursor.partitions(128):
                for row in batch:
                    item=self._public(row,connection)
                    if all(item[key]==value for key,value in filters.items()):yield item
        finally:cursor.close()

    def list_for(self,actor_id,limit=100,offset=0,**filters):
        if type(limit) is not int or not 1<=limit<=500 or type(offset) is not int or not 0<=offset<=2147483647:
            raise ValueError('Invalid run pagination')
        filters=self._filters(filters)
        items=[];total=0
        with self.database.engine.connect() as connection:
            connection.exec_driver_sql('BEGIN')
            for item in self._matching(connection,actor_id,filters):
                if offset<=total<offset+limit:items.append(item)
                total+=1
        return {'items':items,'total':total,'limit':limit,'offset':offset}

    def summary_for(self,actor_id,**filters):
        """Bounded metadata scan; never follow links or include unrelated files."""
        filters=self._filters(filters)
        result=dict(total=0,available=0,unavailable=0,deleted=0,protected=0,
                    collection_complete=0,collection_incomplete=0,collection_unknown=0,
                    known_size_bytes=0,unknown_size_count=0)
        with self.database.engine.connect() as connection:
            connection.exec_driver_sql('BEGIN')
            for item in self._matching(connection,actor_id,filters):
                result['total']+=1;result[item['availability']]+=1
                result['protected']+=int(item['protected'])
                completeness=item['collection_complete']
                result['collection_unknown' if completeness is None else 'collection_complete' if completeness else 'collection_incomplete']+=1
                if item['size_bytes'] is None:result['unknown_size_count']+=1
                else:result['known_size_bytes']+=item['size_bytes']+item['artifact_size_bytes']
        return result

    def get_for(self,actor_id,run_id):
        with self.database.engine.connect() as connection:
            connection.exec_driver_sql('BEGIN')
            where,args=self._visible(connection,actor_id)
            row=connection.exec_driver_sql('SELECT * FROM retained_runs WHERE run_id=? AND ('+where+')',(run_id,*args)).first()
        return self._public(row) if row else None

    def protect(self,actor_id,run_id):
        """An administrator may retain additional evidence, never unprotect it."""
        with self.database.transaction() as connection:
            Administration._admin(connection,actor_id)
            row=connection.exec_driver_sql('SELECT deleted_at,cleanup_operation_id FROM retained_runs WHERE run_id=?',(run_id,)).first()
            if row is None:raise RunUnavailable('Run unavailable')
            if row[0] or row[1]:raise RunConflict('Run is deleted or selected for cleanup')
            connection.exec_driver_sql('UPDATE retained_runs SET protected=1,updated_at=? WHERE run_id=?',(now(),run_id))
            audit(connection,actor_id,'run_protected',run_id)
        return self.get(run_id)

    def replay(self,actor_id,run_id):
        """Explicit admin replay under shared source lease, with mandatory audit.

        A stale replay marker can resume only after acquiring the OS-released
        source lease. Configuration/unsupported/incomplete evidence never runs.
        Receipts make publication restart-safe; collection is never replayed.
        """
        if not self._replay_lock.acquire(blocking=False):
            raise RunConflict('A replay is already active')
        try:
            return self._replay(actor_id,run_id)
        finally:
            self._replay_lock.release()

    def _replay(self,actor_id,run_id):
        with self.database.engine.connect() as connection:
            Administration._admin(connection,actor_id)
            row=connection.exec_driver_sql('SELECT * FROM retained_runs WHERE run_id=?',(run_id,)).first()
        if row is None:
            raise RunUnavailable('Run was not found')
        if (row._mapping['protected'] and row._mapping['task']!='configuration_backup') or row._mapping['deleted_at'] or row._mapping['task'] not in {'interface_vlan_report','mac_table','vlan_compliance','configuration_backup'}:
            raise RunConflict('Run evidence is protected or does not support projection replay')
        spool=self._spool(row._mapping['path'],row._mapping['task'])
        if spool.manifest['task']=='inventory_refresh':
            raise RunConflict('Inventory run has no capability replay envelope')
        try:
            with spool.indexed():
                if not spool.manifest['collection_complete']:
                    raise RunConflict('Complete collection required')
                with self.database.transaction() as connection:
                    Administration._admin(connection,actor_id)
                    source=connection.exec_driver_sql('SELECT state FROM inventory_jobs WHERE job_id=?',(row._mapping['source_job_id'],)).scalar_one_or_none() if row._mapping['source_job_id'] else None
                    if source in {'queued','running'}:
                        raise RunConflict('Collection is still active')
                    audit(connection,actor_id,'run_replay_requested',run_id)
                    connection.exec_driver_sql("UPDATE retained_runs SET state='replaying',updated_at=? WHERE run_id=?",(now(),run_id))
                def projected(position,capability,disposition):
                    with self.database.transaction() as connection:
                        Administration._admin(connection,actor_id)
                        if row._mapping['source_job_id'] is None:
                            return
                        updated=connection.exec_driver_sql('UPDATE job_capability_outcomes SET projection_status=? WHERE job_id=? AND position=? AND capability=?',
                            (disposition,row._mapping['source_job_id'],position,capability))
                        if updated.rowcount!=1:
                            raise RunConflict('Missing registered capability outcome')
                def authorize_projection():
                    with self.database.engine.connect() as connection:
                        Administration._admin(connection,actor_id)
                try:
                    from orbitflow.run_catalog import catalog_scope
                    with catalog_scope(self.database):
                        count=self._publish(spool,projected,authorize_projection)
                except Exception:
                    with self.database.transaction() as connection:
                        connection.exec_driver_sql("UPDATE retained_runs SET state='replay_failed',updated_at=? WHERE run_id=?",(now(),run_id))
                        audit(connection,actor_id,'run_replay_failed',run_id,'failed')
                    raise
                try:
                    with self.database.transaction() as connection:
                        self.sync(connection,spool.path)
                        audit(connection,actor_id,'run_replay_completed',run_id)
                except Exception:
                    raise ReplayUnrecorded('Replay completion requires reconciliation') from None
                return {'run':self.get(run_id),'processed':count}
        except BlockingIOError:
            raise RunConflict('Run evidence is busy') from None
        except PermissionError as exc:
            if exc.errno in {errno.EACCES,errno.EAGAIN,errno.EDEADLK}:
                raise RunConflict('Run evidence lease is unavailable') from None
            raise

    def _publish(self,spool,projected,authorize_projection):
        if spool.manifest['task']=='configuration_backup':
            from .backup_metadata import replay_backup_run
            return replay_backup_run(spool,self.database,on_projection=projected,authorize_projection=authorize_projection)
        if spool.manifest['task']=='vlan_compliance':
            from .compliance_projection import replay_compliance_run
            return replay_compliance_run(spool,self.database,on_projection=projected,authorize_projection=authorize_projection)
        if spool.manifest['task']=='mac_table':
            from .mac_projection import replay_mac_run
            return replay_mac_run(spool,self.database,on_projection=projected,authorize_projection=authorize_projection)
        from .producers import replay_core_report
        return replay_core_report(spool,self.database,on_projection=projected,authorize_projection=authorize_projection)
