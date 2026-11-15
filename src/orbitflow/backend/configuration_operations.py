"""Audited predefined execution adapter; never replay uncertain device writes."""
from dataclasses import asdict
import json
from pathlib import Path
from uuid import uuid4

from orbitflow.configuration.execution import ExecutionService,ApplySettings
from orbitflow.configuration.v2.planning import load
from orbitflow.indexed_json import close_json_resources
from orbitflow.result_spool import _lease
from orbitflow.run_catalog import catalog_scope
from orbitflow.cancellation import cancellation_scope,ExecutionCancelled
from .authorization import Administration
from .configuration_plans import ConfigurationPlans
from .runs import RunConflict,RunUnavailable,RunRegistry,now
from .security import audit
from .job_diagnostics import record as diagnostic


class ConfigurationOperations:
    def __init__(self,database,workbook='data/input/devices.xlsx',*,plans_root='outputs/runs/configuration_api',authority_root='data/configuration/http_execution',run_root='outputs/runs/configuration_execution'):
        self.database=database
        self.workbook=workbook
        self.plans=ConfigurationPlans(database,plans_root)
        self.authority_root=Path(authority_root).absolute()
        self.run_root=Path(run_root).absolute()

    def _root(self):
        if self.authority_root.resolve()!=self.authority_root:raise RunUnavailable('Authority path is linked')
        self.authority_root.mkdir(parents=True,exist_ok=True,mode=0o700)
        import os
        if os.name=='posix':self.authority_root.chmod(0o700)
        return self.authority_root

    def _service(self):
        return ExecutionService(self._root())

    def _existing_service(self):
        path=self.authority_root/'confirmations.sqlite3'
        if path.resolve()!=path or not path.is_file():raise RunUnavailable('Confirmation authority unavailable')
        return ExecutionService(self.authority_root)

    def _lease(self,operation_id):
        # IDs originate in SQLite, never a caller-supplied path.
        from uuid import UUID
        if str(UUID(operation_id))!=operation_id:raise RunUnavailable('Invalid operation identity')
        directory=self._root()/'operations'/operation_id
        if directory.resolve()!=directory:raise RunUnavailable('Operation path is linked')
        directory.mkdir(parents=True,exist_ok=True,mode=0o700)
        return _lease(directory)

    def _row(self,c,actor_id,operation_id):
        Administration._admin(c,actor_id)
        row=c.exec_driver_sql('SELECT * FROM configuration_operations WHERE operation_id=?',(operation_id,)).first()
        if row is None:raise RunUnavailable('Operation unavailable')
        return dict(row._mapping)

    def _plan(self,c,actor_id,item):
        row=self.plans._row(c,actor_id,item['plan_id'])
        if row['digest']!=item['plan_digest'] or row['version']!=item['review_version']:raise RunConflict('Reviewed plan changed')
        review=c.exec_driver_sql('SELECT decisions FROM configuration_reviews WHERE plan_id=? AND version=?',(item['plan_id'],item['review_version'])).first()
        if review is None:raise RunConflict('Review required')
        return dict(row),json.loads(review[0])

    def _transition(self,c,item,state,action,actor_id=None):
        c.exec_driver_sql('UPDATE configuration_operations SET state=?,updated_at=? WHERE operation_id=?',(state,now(),item['operation_id']))
        audit(c,actor_id if actor_id is not None else item['actor_id'],action,item['operation_id'],state)

    def prepare(self,actor_id,plan_id,digest,version,settings=None):
        settings=asdict(ApplySettings(**(settings or {})))
        encoded=json.dumps(settings,sort_keys=True,separators=(',',':'))
        operation_id=str(uuid4())
        with self.database.transaction() as c:
            item=dict(operation_id=operation_id,plan_id=plan_id,actor_id=actor_id,plan_digest=digest,review_version=version)
            plan,_=self._plan(c,actor_id,item)
            existing=c.exec_driver_sql('SELECT operation_id FROM configuration_operations WHERE plan_id=? AND review_version=? AND actor_id=? AND settings=?',(plan_id,version,actor_id,encoded)).first()
            if existing:operation_id=existing[0]
            else:
                stamp=now()
                c.exec_driver_sql('INSERT INTO configuration_operations(operation_id,plan_id,review_version,actor_id,plan_digest,settings,state,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?)',(operation_id,plan_id,version,actor_id,digest,encoded,'preparing',stamp,stamp))
                if plan['source_run_id']:
                    source=c.exec_driver_sql('SELECT deleted_at,cleanup_operation_id FROM retained_runs WHERE run_id=?',(plan['source_run_id'],)).first()
                    if source is None or source[0] or source[1]:raise RunConflict('Evidence unavailable')
                    c.exec_driver_sql('INSERT INTO run_dependencies VALUES (?,?)',(plan['source_run_id'],'execution:'+operation_id))
                audit(c,actor_id,'configuration_prepare_requested',operation_id)
        with self._lease(operation_id):
            with self.database.engine.connect() as c:item=self._row(c,actor_id,operation_id)
            if item['state']=='preparing':self._finish_prepare(actor_id,item)
        return self.get(actor_id,operation_id)

    def _finish_prepare(self,actor_id,item):
        with self.database.engine.connect() as c:plan,decisions=self._plan(c,actor_id,item)
        original=load(self.plans._path(plan['path']))
        try:
            if original.digest!=item['plan_digest']:raise RunConflict('Plan digest mismatch')
            result=self._service().prepare(original,decisions,expected_digest=item['plan_digest'],settings=ApplySettings(**json.loads(item['settings'])))
            if result['status']!='awaiting_confirmation':raise RunConflict('Confirmation already consumed')
            with self.database.transaction() as c:
                current=self._row(c,actor_id,item['operation_id'])
                if current['state']!='preparing':raise RunConflict('Preparation no longer active')
                self._plan(c,actor_id,current)
                c.exec_driver_sql('UPDATE configuration_operations SET reference=?,summary_digest=? WHERE operation_id=?',(result['reference'],result['summary_digest'],item['operation_id']))
                self._transition(c,current,'awaiting_confirmation','configuration_prepared',actor_id)
        finally:close_json_resources(original.view())

    def get(self,actor_id,operation_id):
        with self.database.engine.connect() as c:item=self._row(c,actor_id,operation_id)
        result={key:item[key] for key in ('operation_id','actor_id','plan_id','review_version','plan_digest','state','summary_digest','cancellation_requested','started_at','created_at','updated_at')}
        with self.database.engine.connect() as c:
            result['run_id']=c.exec_driver_sql("SELECT run_id FROM retained_runs WHERE path=? AND task='configuration_execution'",(item['run_path'],)).scalar_one_or_none() if item['run_path'] else None
        result['cancellation_requested']=bool(result['cancellation_requested'])
        result['requires_review']=item['started_at'] is not None and item['state'] in {'unknown','cancelled'}
        if item['reference']:
            result['summary']=self._existing_service().inspect(item['reference'],summary_digest=item['summary_digest'])['summary']
        else:result['summary']=None
        return result

    def list(self,actor_id,plan_id,limit=100,offset=0):
        if type(limit) is not int or not 1<=limit<=500 or type(offset) is not int or offset<0:raise ValueError('Invalid page')
        with self.database.engine.connect() as c:
            c.exec_driver_sql('BEGIN')
            self.plans._row(c,actor_id,plan_id)
            total=c.exec_driver_sql('SELECT count(*) FROM configuration_operations WHERE plan_id=?',(plan_id,)).scalar_one()
            ids=list(c.exec_driver_sql('SELECT operation_id FROM configuration_operations WHERE plan_id=? ORDER BY created_at DESC,operation_id LIMIT ? OFFSET ?',(plan_id,limit,offset)).scalars())
        return dict(items=[self.get(actor_id,value) for value in ids],total=total,limit=limit,offset=offset)

    def outcomes(self,actor_id,operation_id,limit=100,offset=0):
        if type(limit) is not int or not 1<=limit<=100 or type(offset) is not int or offset<0:raise ValueError('Invalid outcome page')
        with self.database.engine.connect() as c:item=self._row(c,actor_id,operation_id)
        if not item['run_path']:
            return dict(items=[],total=0,limit=limit,offset=offset)
        spool=RunRegistry(self.database,(self.run_root,))._spool(item['run_path'],'configuration_execution')
        items=[];total=0
        for record in spool.records():
            if offset<=total<offset+limit:
                payload=record['payload']
                rows=[dict(row_id=row['row_id'],status=row.get('status','Unknown'),
                           error_category=row.get('error_category'),verification_status=(row.get('verification') or {}).get('status')) for row in payload.get('rows',[])]
                items.append(dict(position=record['input_position'],management_ip=record['target'],
                    rows=rows,save_status=(payload.get('save') or {}).get('status','Unknown')))
            total+=1
        return dict(items=items,total=total,limit=limit,offset=offset)

    def status(self,actor_id,operation_id):
        with self.database.engine.connect() as c:
            item=self._row(c,actor_id,operation_id)
        return dict(state=item['state'])

    def events(self,actor_id,operation_id,after=0):
        if type(after) is not int or not 0<=after<=9223372036854775807:raise ValueError('Invalid event cursor')
        with self.database.engine.connect() as c:
            self._row(c,actor_id,operation_id)
            if after and c.exec_driver_sql('SELECT 1 FROM configuration_operation_events WHERE operation_id=? AND event_id=?',(operation_id,after)).first() is None:raise RunConflict('Invalid operation event cursor')
            return [dict(row._mapping) for row in c.exec_driver_sql('SELECT event_id,state,created_at FROM configuration_operation_events WHERE operation_id=? AND event_id>? ORDER BY event_id LIMIT 1000',(operation_id,after))]

    def confirm(self,actor_id,operation_id,summary_digest,*,apply=False):
        if apply is not True:raise ValueError('Explicit apply intent required')
        with self.database.transaction() as c:
            item=self._row(c,actor_id,operation_id)
            self._plan(c,actor_id,item)
            if item['actor_id']!=actor_id:raise PermissionError('Prepared actor must confirm')
            if item['summary_digest']!=summary_digest:raise RunConflict('Summary mismatch')
            if item['state']=='queued':pass
            elif item['state']!='awaiting_confirmation':raise RunConflict('Operation not confirmable')
            else:
                authority=self._existing_service().inspect(item['reference'],summary_digest=summary_digest)
                if authority['status']!='awaiting_confirmation':raise RunConflict('Confirmation authority already consumed')
                from .queue_limits import pending_count,PENDING_LIMIT
                if pending_count(c)>=PENDING_LIMIT:raise RunConflict('Execution queue full')
                self._transition(c,item,'queued','configuration_execution_confirmed',actor_id)
        return self.get(actor_id,operation_id)

    def cancel(self,actor_id,operation_id):
        with self.database.transaction() as c:
            item=self._row(c,actor_id,operation_id)
            if item['state'] not in {'preparing','awaiting_confirmation','queued','running','cancelled'}:raise RunConflict('Operation terminal')
            if not item['cancellation_requested']:
                c.exec_driver_sql('UPDATE configuration_operations SET cancellation_requested=1,updated_at=? WHERE operation_id=?',(now(),operation_id))
                audit(c,actor_id,'configuration_cancellation_requested',operation_id)
            if item['state']!='running':self._transition(c,item,'cancelled','configuration_cancelled',actor_id)
        return self.get(actor_id,operation_id)

    def recover(self,actor_id=None,operation_id=None):
        with self.database.engine.connect() as c:
            if actor_id is not None:Administration._admin(c,actor_id)
            ids=list(c.exec_driver_sql("SELECT operation_id FROM configuration_operations WHERE state IN ('running','preparing')"+(' AND operation_id=?' if operation_id else ''),(operation_id,) if operation_id else ()).scalars())
        for identity in ids:
            try:
                with self._lease(identity),self.database.transaction() as c:
                    row=c.exec_driver_sql('SELECT * FROM configuration_operations WHERE operation_id=?',(identity,)).one()
                    item=dict(row._mapping)
                    if item['state']=='running':self._transition(c,item,'unknown','configuration_execution_interrupted',actor_id or 'worker')
                    # Preparation is offline/idempotent; explicit retry below,
                    # never restart uncertain configuration execution.
            except BlockingIOError:continue
        if operation_id and actor_id is not None:
            with self._lease(operation_id):
                with self.database.engine.connect() as c:item=self._row(c,actor_id,operation_id)
                if item['state']=='preparing':self._finish_prepare(actor_id,item)
            return self.get(actor_id,operation_id)

    def _cancelled(self,operation_id):
        with self.database.engine.connect() as c:return bool(c.exec_driver_sql('SELECT cancellation_requested FROM configuration_operations WHERE operation_id=?',(operation_id,)).scalar_one())

    def run_next(self,transport_config):
        with self.database.engine.connect() as c:identity=c.exec_driver_sql("SELECT operation_id FROM configuration_operations WHERE state='queued' ORDER BY created_at,operation_id LIMIT 1").scalar_one_or_none()
        if identity is None:return None
        with self._lease(identity):return self._execute(identity,transport_config)

    def _record_run(self,identity,path):
        spool=RunRegistry(self.database,(self.run_root,))._spool(path,'configuration_execution')
        with self.database.transaction() as c:
            previous=c.exec_driver_sql('SELECT run_path FROM configuration_operations WHERE operation_id=?',(identity,)).scalar_one()
            if previous is not None and previous!=str(spool.path):raise RunConflict('Operation source changed')
            row=c.exec_driver_sql('SELECT run_id FROM retained_runs WHERE path=?',(str(spool.path),)).first()
            if row is None:raise RunUnavailable('Execution source was not registered')
            c.exec_driver_sql('UPDATE configuration_operations SET run_path=? WHERE operation_id=?',(str(spool.path),identity))
            c.exec_driver_sql("UPDATE retained_runs SET origin='backend' WHERE path=?",(str(spool.path),))
            c.exec_driver_sql('INSERT OR IGNORE INTO run_dependencies VALUES (?,?)',(row[0],'execution:'+identity))
            audit(c,'worker','configuration_run_registered',identity)

    def _execute(self,identity,transport_config):
        with self.database.transaction() as c:
            item=dict(c.exec_driver_sql('SELECT * FROM configuration_operations WHERE operation_id=?',(identity,)).one()._mapping)
            if item['state']!='queued':return None
            self._transition(c,item,'running','configuration_execution_started','worker')
            c.exec_driver_sql('UPDATE configuration_operations SET started_at=? WHERE operation_id=?',(now(),identity))
        state='unknown'
        path=None
        def started(value):
            nonlocal path
            path=Path(value)
            self._record_run(identity,path)
        diagnostic(self.database,'execution_started',identity,workflow='predefined_configuration')
        def authorize(address):
            with self.database.engine.connect() as c:
                current=self._row(c,item['actor_id'],identity)
                if current['state']!='running' or current['cancellation_requested']:raise PermissionError('Execution permission or cancellation boundary')
            from .workbook import WorkbookTargets
            if WorkbookTargets(self.database,self.workbook).addresses().count(address)!=1:raise PermissionError('Target no longer authorized')
        try:
            service=self._existing_service()
            with self.database.engine.connect() as c:self._plan(c,item['actor_id'],item)
            from orbitflow.targets import load_targets
            from orbitflow.transport import DeviceCredentials
            prepared=service.inspect(item['reference'],summary_digest=item['summary_digest'])
            selected={entry['request']['inputs']['management_ip'] for entry in prepared['summary']['selected']}
            targets=load_targets(self.workbook) if selected else []
            credentials={}
            for address in selected:
                authorize(address)
                matches=[target for target in targets if target['management_ip']==address]
                if len(matches)!=1:raise PermissionError('Target unavailable')
                target=matches[0]
                credentials[address]=DeviceCredentials(target['username'],target['password'],secret=target.get('secret'))
            with catalog_scope(self.database),cancellation_scope(lambda:self._cancelled(identity)):
                spool=service.confirm(item['reference'],summary_digest=item['summary_digest'],apply=True,credentials=credentials,
                    transport_config=transport_config,inventory_path=self.database.path,run_root=self.run_root,authorize_target=authorize,on_started=started)
            path=spool.path
            state='completed'
        except ExecutionCancelled:state='cancelled'
        except Exception as exc:
            state='unknown'
            diagnostic(self.database,'execution_failed',identity,workflow='predefined_configuration',state=state,exception=exc)
        with self.database.transaction() as c:
            current=dict(c.exec_driver_sql('SELECT * FROM configuration_operations WHERE operation_id=?',(identity,)).one()._mapping)
            if current['cancellation_requested'] and state!='unknown':state='cancelled'
            if path is not None and current['run_path'] is None:
                c.exec_driver_sql('UPDATE configuration_operations SET run_path=? WHERE operation_id=?',(str(path),identity))
            self._transition(c,current,state,'configuration_execution_finished','worker')
        diagnostic(self.database,'execution_finished',identity,workflow='predefined_configuration',state=state)
        return dict(operation_id=identity,state=state)
