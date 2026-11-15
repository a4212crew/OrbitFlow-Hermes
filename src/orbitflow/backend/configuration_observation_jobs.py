"""Durable draft-bound read-only configuration observations, no Excel export."""
import hashlib
import re
from uuid import uuid4
from pathlib import Path

from orbitflow.cancellation import cancellation_scope,ExecutionCancelled
from orbitflow.run_catalog import catalog_scope
from orbitflow.configuration.v2.catalogue import BY_ID
from .configuration_drafts import ConfigurationDrafts
from .authorization import Administration
from .runs import RunRegistry,RunConflict,RunUnavailable,now
from .security import audit
from .job_diagnostics import record as diagnostic


class ConfigurationObservationJobs:
    def __init__(self,database,workbook='data/input/devices.xlsx',*,drafts_root='outputs/runs/configuration_drafts',run_root='outputs/runs/configuration_observation'):
        self.database=database
        self.workbook=workbook
        self.drafts=ConfigurationDrafts(database,root=drafts_root)
        self.run_root=Path(run_root).absolute()

    def _row(self,c,actor_id,job_id):
        Administration._admin(c,actor_id)
        row=c.exec_driver_sql('SELECT * FROM configuration_observation_jobs WHERE job_id=?',(job_id,)).first()
        if row is None:raise RunUnavailable('Observation job unavailable')
        return dict(row._mapping)

    def submit(self,actor_id,draft_id,version,idempotency_key=None):
        if type(version) is not int or version<1:raise ValueError('Invalid draft version')
        key=None
        if idempotency_key is not None:
            if not isinstance(idempotency_key,str) or re.fullmatch(r'[A-Za-z0-9._:-]{1,128}',idempotency_key) is None:raise ValueError('Invalid idempotency key')
            key=hashlib.sha256(idempotency_key.encode()).hexdigest()
        def receipt(c):
            if key is None:return None
            row=c.exec_driver_sql('SELECT j.job_id,j.draft_id,j.version FROM configuration_observation_keys k JOIN configuration_observation_jobs j ON k.job_id=j.job_id WHERE k.actor_id=? AND k.key_digest=?',(actor_id,key)).first()
            if row and (row[1],row[2])!=(draft_id,version):raise RunConflict('Submission key already bound')
            return row[0] if row else None
        with self.database.engine.connect() as c:
            Administration._admin(c,actor_id)
            prior=receipt(c)
        if prior:return self.get(actor_id,prior)
        _,requests=self.drafts._load(actor_id,draft_id,version)
        targets=list(dict.fromkeys(r['inputs']['management_ip'] for r in requests if BY_ID[r['template_id']].family!='All'))
        if not 1<=len(targets)<=1500:raise ValueError('Select 1–1500 predefined targets')
        from .workbook import WorkbookTargets
        available=WorkbookTargets(self.database,self.workbook).addresses()
        if any(available.count(ip)!=1 for ip in targets):raise ValueError('Target unavailable or ambiguous')
        identity=str(uuid4())
        with self.database.transaction() as c:
            Administration._admin(c,actor_id)
            prior=receipt(c)
            if prior:identity=prior
            else:
                from .queue_limits import pending_count,PENDING_LIMIT
                if pending_count(c)>=PENDING_LIMIT:raise RunConflict('Observation queue full')
                stamp=now()
                c.exec_driver_sql('INSERT INTO configuration_observation_jobs(job_id,draft_id,version,requested,actor_id,state,run_path,cancellation_requested,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?)',(identity,draft_id,version,len(targets),actor_id,'queued',None,0,stamp,stamp))
                if key:c.exec_driver_sql('INSERT INTO configuration_observation_keys VALUES (?,?,?)',(actor_id,key,identity))
                audit(c,actor_id,'configuration_observation_queued',identity)
        return self.get(actor_id,identity)

    def get(self,actor_id,job_id):
        with self.database.engine.connect() as c:
            c.exec_driver_sql('BEGIN')
            item=self._row(c,actor_id,job_id)
            item['outcomes']=[dict(row._mapping) for row in c.exec_driver_sql('SELECT position,management_ip,status FROM configuration_observation_outcomes WHERE job_id=? ORDER BY position',(job_id,))]
            item['run_id']=c.exec_driver_sql('SELECT run_id FROM retained_runs WHERE path=?',(item['run_path'],)).scalar_one_or_none() if item['run_path'] else None
        path=item.pop('run_path')
        item['collection_complete']=False
        if path:
            try:item['collection_complete']=RunRegistry(self.database,(self.run_root,))._spool(path,'configuration_observation_v2').manifest['collection_complete']
            except RunUnavailable:item['collection_complete']=None
        item['completed']=len(item['outcomes'])
        item['succeeded']=sum(row['status']=='success' for row in item['outcomes'])
        item['failed']=item['completed']-item['succeeded']
        item['unfinished']=item['requested']-item['completed']
        item['cancellation_requested']=bool(item['cancellation_requested'])
        return item

    def events(self,actor_id,job_id,after=0):
        if type(after) is not int or not 0<=after<=9223372036854775807:raise ValueError('Invalid cursor')
        with self.database.engine.connect() as c:
            self._row(c,actor_id,job_id)
            if after and c.exec_driver_sql('SELECT 1 FROM configuration_observation_events WHERE job_id=? AND event_id=?',(job_id,after)).first() is None:raise RunConflict('Foreign event cursor')
            return [dict(row._mapping) for row in c.exec_driver_sql('SELECT event_id,kind,state,completed,succeeded,created_at FROM configuration_observation_events WHERE job_id=? AND event_id>? ORDER BY event_id LIMIT 1000',(job_id,after))]

    def cancel(self,actor_id,job_id):
        with self.database.transaction() as c:
            item=self._row(c,actor_id,job_id)
            if item['state'] not in {'queued','running','cancelled'}:raise RunConflict('Job terminal')
            if not item['cancellation_requested']:
                state='cancelled' if item['state']=='queued' else item['state']
                c.exec_driver_sql('UPDATE configuration_observation_jobs SET cancellation_requested=1,state=?,updated_at=? WHERE job_id=?',(state,now(),job_id))
                audit(c,actor_id,'configuration_observation_cancellation',job_id)
        return self.get(actor_id,job_id)

    def recover(self):
        with self.database.transaction() as c:
            ids=list(c.exec_driver_sql("SELECT job_id FROM configuration_observation_jobs WHERE state='running'").scalars())
            for identity in ids:
                c.exec_driver_sql("UPDATE configuration_observation_jobs SET state=CASE WHEN cancellation_requested=1 THEN 'cancelled' ELSE 'interrupted' END,updated_at=? WHERE job_id=?",(now(),identity))
                audit(c,'worker','configuration_observation_interrupted',identity)

    def _cancelled(self,identity):
        with self.database.engine.connect() as c:return bool(c.exec_driver_sql('SELECT cancellation_requested FROM configuration_observation_jobs WHERE job_id=?',(identity,)).scalar_one())

    def run_next(self,transport_config,execution_config=None):
        with self.database.transaction() as c:
            row=c.exec_driver_sql("SELECT * FROM configuration_observation_jobs WHERE state='queued' ORDER BY created_at,job_id LIMIT 1").first()
            if row is None:return None
            item=dict(row._mapping)
            c.exec_driver_sql("UPDATE configuration_observation_jobs SET state='running',updated_at=? WHERE job_id=?",(now(),item['job_id']))
            audit(c,'worker','configuration_observation_started',item['job_id'])
        identity=item['job_id']
        expected_targets=[]
        def authorize(ip):
            if self._cancelled(identity):raise ExecutionCancelled()
            with self.database.engine.connect() as c:Administration._admin(c,item['actor_id'])
            from .workbook import WorkbookTargets
            if WorkbookTargets(self.database,self.workbook).addresses().count(ip)!=1:raise PermissionError('Target no longer authorized')
        def retain(path):
            spool=RunRegistry(self.database,(self.run_root,))._spool(path,'configuration_observation_v2')
            with self.database.transaction() as c:
                c.exec_driver_sql('UPDATE configuration_observation_jobs SET run_path=? WHERE job_id=?',(str(spool.path),identity))
                c.exec_driver_sql("UPDATE retained_runs SET origin='backend' WHERE path=?",(str(spool.path),))
                audit(c,'worker','configuration_observation_run_registered',identity)
        def outcome(position,ip,status):
            if (status not in {'success','failed'} or type(position) is not int or not 1<=position<=len(expected_targets)
                    or expected_targets[position-1]!=ip):raise ValueError('Invalid observation outcome association')
            with self.database.transaction() as c:c.exec_driver_sql('INSERT INTO configuration_observation_outcomes VALUES (?,?,?,?)',(identity,position,ip,status))
        diagnostic(self.database,'job_started',identity,workflow='configuration_observation')
        state='failed'
        try:
            _,requests=self.drafts._load(item['actor_id'],item['draft_id'],item['version'])
            from orbitflow.targets import load_targets
            from orbitflow.transport import DeviceCredentials
            from orbitflow.configuration.v2.observation import collect
            expected_targets[:]=list(dict.fromkeys(r['inputs']['management_ip'] for r in requests if BY_ID[r['template_id']].family!='All'))
            selected=expected_targets
            raw=load_targets(self.workbook)
            credentials={}
            for ip in selected:
                authorize(ip)
                matches=[target for target in raw if target['management_ip']==ip]
                if len(matches)!=1:raise PermissionError('Target unavailable')
                target=matches[0]
                credentials[ip]=DeviceCredentials(target['username'],target['password'],secret=target.get('secret'))
            with catalog_scope(self.database),cancellation_scope(lambda:self._cancelled(identity)):
                collect(requests,credentials,transport_config,inventory_path=self.database.path,spool_root=self.run_root,
                    execution_config=execution_config,authorize_target=authorize,on_spool_created=retain,on_attempt=outcome)
            result=self.get(item['actor_id'],identity)
            if result['completed']!=result['requested'] or result['collection_complete'] is not True:raise ValueError('Incomplete durable observation outcomes')
            failures=sum(row['status']=='failed' for row in result['outcomes'])
            state='partial' if failures and failures<len(result['outcomes']) else 'failed' if failures else 'completed'
        except ExecutionCancelled:state='cancelled'
        except Exception as exc:
            state='failed'
            diagnostic(self.database,'job_failed',identity,workflow='configuration_observation',state=state,exception=exc)
        with self.database.transaction() as c:
            if c.exec_driver_sql('SELECT cancellation_requested FROM configuration_observation_jobs WHERE job_id=?',(identity,)).scalar_one():state='cancelled'
            c.exec_driver_sql('UPDATE configuration_observation_jobs SET state=?,updated_at=? WHERE job_id=?',(state,now(),identity))
            audit(c,'worker','configuration_observation_finished',identity,state)
        diagnostic(self.database,'job_finished',identity,workflow='configuration_observation',state=state)
        return dict(job_id=identity,state=state)
