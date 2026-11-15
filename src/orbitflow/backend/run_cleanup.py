"""Explicit selected cleanup, audited before filesystem mutation and recoverable."""
from datetime import datetime,timezone
import hashlib
import hmac
import json
import time
from uuid import uuid4

from .authorization import Administration
from .runs import RunConflict,RunUnavailable,now
from .security import audit
from orbitflow.run_catalog import selected_removal


class CleanupService:
    def __init__(self,registry):
        self.registry=registry
        self.database=registry.database

    def _eligibility(self,connection,run_id,operation_id=None):
        row=connection.exec_driver_sql('SELECT * FROM retained_runs WHERE run_id=?',(run_id,)).first()
        if row is None:return {'run_id':run_id,'eligible':False,'reason':'not_found'}
        item=row._mapping
        reason=None
        if item['deleted_at']:reason='deleted'
        elif item['protected']:reason='protected'
        elif item['cleanup_operation_id'] not in {None,operation_id}:reason='cleanup_in_progress'
        elif item['projection_state'] not in {'complete','not_applicable'}:reason='projection_incomplete'
        elif connection.exec_driver_sql('SELECT 1 FROM run_dependencies WHERE run_id=? LIMIT 1',(run_id,)).first():reason='protected_dependency'
        elif item['source_job_id'] and connection.exec_driver_sql("SELECT 1 FROM inventory_jobs WHERE job_id=? AND state IN ('queued','running')",(item['source_job_id'],)).first():reason='active_job'
        if reason:return {'run_id':run_id,'eligible':False,'reason':reason}
        try:
            spool=self.registry._spool(item['path'],item['task'])
            snapshot=spool.cleanup_snapshot()
            if snapshot['manifest'].get('cleanup_operation_id') not in {None,operation_id}:
                return {'run_id':run_id,'eligible':False,'reason':'cleanup_in_progress'}
            if not snapshot['manifest']['collection_complete']:
                return {'run_id':run_id,'eligible':False,'reason':'collection_incomplete'}
            return {'run_id':run_id,'eligible':True,'reason':'eligible','fingerprint':snapshot['fingerprint']}
        except (RunUnavailable,OSError,ValueError):
            return {'run_id':run_id,'eligible':False,'reason':'unavailable_busy_or_unknown_contents'}

    def preview(self,actor_id,run_ids):
        if not 1<=len(run_ids)<=100 or len(set(run_ids))!=len(run_ids):raise ValueError('Select 1–100 unique registered run IDs')
        operation_id=str(uuid4())
        with self.database.transaction() as connection:
            Administration._admin(connection,actor_id)
            selection=[self._eligibility(connection,run_id) for run_id in run_ids]
            encoded=json.dumps(selection,sort_keys=True,separators=(',',':'))
            digest=hashlib.sha256(encoded.encode()).hexdigest()
            expires=time.time()+600
            connection.exec_driver_sql('INSERT INTO run_cleanup_operations VALUES (?,?,?,?,?,?)',(operation_id,actor_id,encoded,digest,expires,'preview'))
            audit(connection,actor_id,'run_cleanup_preview',operation_id)
        return {'operation_id':operation_id,'confirmation_digest':digest,'expires_at':expires,'items':selection}

    def confirm(self,actor_id,operation_id,digest):
        with self.database.transaction() as connection:
            Administration._admin(connection,actor_id)
            operation=connection.exec_driver_sql('SELECT actor_id,selection,digest,expires_at,state FROM run_cleanup_operations WHERE operation_id=?',(operation_id,)).first()
            if operation is None or operation[0]!=actor_id or not hmac.compare_digest(operation[2],digest):raise RunConflict('Cleanup confirmation does not match')
            selection=json.loads(operation[1])
            if operation[4]=='preview':
                if operation[3]<time.time():raise RunConflict('Cleanup preview expired')
                audit(connection,actor_id,'run_cleanup_confirmed',operation_id)
                connection.exec_driver_sql("UPDATE run_cleanup_operations SET state='confirmed' WHERE operation_id=?",(operation_id,))
                for item in selection:
                    if item['eligible']:
                        connection.exec_driver_sql('UPDATE retained_runs SET cleanup_operation_id=? WHERE run_id=? AND cleanup_operation_id IS NULL',(operation_id,item['run_id']))
        results=[]
        for item in selection:
            run_id=item['run_id']
            try:
                with self.database.transaction() as connection:
                    Administration._admin(connection,actor_id)
                    prior=connection.exec_driver_sql('SELECT status,reason FROM run_cleanup_results WHERE operation_id=? AND run_id=?',(operation_id,run_id)).first()
                    if prior and prior[0]=='deleted':
                        results.append({'run_id':run_id,'status':prior[0],'reason':prior[1]});continue
                    row=connection.exec_driver_sql('SELECT * FROM retained_runs WHERE run_id=?',(run_id,)).first()
                    if row is None:raise RunConflict('not_found')
                    value=row._mapping
                    if not item['eligible']:raise RunConflict(item['reason'])
                    if value['cleanup_operation_id']!=operation_id:raise RunConflict('cleanup_in_progress')
                    # A missing path after a durable confirmation is reconciled as
                    # absence, without claiming this process removed its bytes.
                    path=self.registry._safe_path(value['path'])
                    if value['protected']:raise RunConflict('protected')
                    if connection.exec_driver_sql('SELECT 1 FROM run_dependencies WHERE run_id=? LIMIT 1',(run_id,)).first():raise RunConflict('protected_dependency')
                    if path.exists():
                        current=self._eligibility(connection,run_id,operation_id)
                        if not current['eligible']:raise RunConflict(current['reason'])
                        spool=self.registry._spool(value['path'],value['task'])
                        def recheck(source,manifest):
                            Administration._admin(connection,actor_id)
                            resumed=manifest.get('cleanup_started') and manifest.get('cleanup_operation_id')==operation_id
                            if not resumed and source.cleanup_snapshot()['fingerprint']!=item['fingerprint']:
                                raise RunConflict('source_changed')
                        with selected_removal(spool.path,operation_id):
                            if not spool.remove(before=datetime.max.replace(tzinfo=timezone.utc),validate=recheck):raise RunConflict('cleanup_deferred')
                        reason='deleted'
                    else:
                        reason='absence_reconciled'
                    connection.exec_driver_sql("UPDATE retained_runs SET state='deleted',deleted_at=?,updated_at=? WHERE run_id=?",(now(),now(),run_id))
                    audit(connection,actor_id,'run_cleanup_completed',run_id,reason)
                    connection.exec_driver_sql('INSERT INTO run_cleanup_results VALUES (?,?,?,?) ON CONFLICT(operation_id,run_id) DO UPDATE SET status=excluded.status,reason=excluded.reason',(operation_id,run_id,'deleted',reason))
                results.append({'run_id':run_id,'status':'deleted','reason':reason})
            except PermissionError:
                raise
            except (RunConflict,RunUnavailable,OSError,ValueError) as exc:
                reason=str(exc) if isinstance(exc,RunConflict) and str(exc) in {'not_found','protected','deleted','cleanup_in_progress','projection_incomplete','protected_dependency','active_job','collection_incomplete','unavailable_busy_or_unknown_contents','source_changed','cleanup_deferred'} else 'cleanup_failed'
                with self.database.transaction() as connection:
                    Administration._admin(connection,actor_id)
                    audit(connection,actor_id,'run_cleanup_rejected',run_id,reason)
                    if connection.exec_driver_sql('SELECT 1 FROM retained_runs WHERE run_id=?',(run_id,)).first():
                        # A refusal before mutation may be previewed again. Once
                        # a cleanup marker exists, only its bound operation may
                        # resume, including after partial filesystem failure.
                        retained=connection.exec_driver_sql('SELECT path,task FROM retained_runs WHERE run_id=? AND cleanup_operation_id=?',(run_id,operation_id)).first()
                        if retained:
                            try:
                                source=self.registry._spool(retained[0],retained[1])
                                if not source.manifest.get('cleanup_started'):
                                    connection.exec_driver_sql('UPDATE retained_runs SET cleanup_operation_id=NULL WHERE run_id=? AND cleanup_operation_id=?',(run_id,operation_id))
                            except (RunUnavailable,OSError,ValueError):
                                pass
                        connection.exec_driver_sql('INSERT INTO run_cleanup_results VALUES (?,?,?,?) ON CONFLICT(operation_id,run_id) DO UPDATE SET status=excluded.status,reason=excluded.reason',(operation_id,run_id,'denied',reason))
                results.append({'run_id':run_id,'status':'denied','reason':reason})
        return {'operation_id':operation_id,'items':results}
