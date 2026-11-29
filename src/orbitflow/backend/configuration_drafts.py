"""Validated input versions and retained-evidence planning; no live observation."""
from datetime import datetime,timezone
import json
import os
from pathlib import Path
from uuid import uuid4

from orbitflow.configuration.v2.catalogue import CATALOGUE,BY_SHEET,VERSION
from orbitflow.configuration.v2.planning import request,plan
from orbitflow.configuration.v2.observation import request_digest,bounded_observations
from orbitflow.configuration.v2.recovery import validate_retained_observation
from orbitflow.indexed_json import close_json_resources
from .configuration_plans import ConfigurationPlans
from .authorization import Administration
from .runs import RunRegistry,RunConflict,RunUnavailable,now
from .security import audit


class Requests(list):
    errors=()
    source_digest=None


class ConfigurationDrafts:
    def __init__(self,database,*,root='outputs/runs/configuration_drafts',plans_root='outputs/runs/configuration_api',run_roots=None):
        self.database=database
        self.root=Path(root).absolute()
        self.plans=ConfigurationPlans(database,plans_root)
        self.registry=RunRegistry(database,run_roots)

    @staticmethod
    def catalogue():
        return dict(version=VERSION,items=[dict(template_id=t.id,family=t.family,function=t.function,
            required=['management_ip',*t.required],optional=list(t.optional),sheet=t.sheet,
            execution_family_supported=t.family in {'C3750X','C3850X','ME3600X','ASR920','EdgeSwitch'}) for t in CATALOGUE])

    @staticmethod
    def _normalize(rows,layout):
        if type(rows) is not list or not 1<=len(rows)<=5000:raise ValueError('Invalid input count')
        normalized=Requests(request(**dict({'row':index+3},**row)) for index,row in enumerate(rows))
        normalized.layout=layout if layout is not None else ['Introduction',*BY_SHEET]
        normalized.errors=[]
        checked=plan(normalized,source='api-draft')
        try:
            normalized=Requests(checked.view()['requests'])
            normalized.layout=checked.view()['layout']
            normalized.errors=[]
            return normalized
        finally:close_json_resources(checked.view())

    def _path(self,path):
        path=Path(path).absolute()
        if path.resolve()!=path or path.parent.parent!=self.root:raise RunUnavailable('Draft path unavailable')
        return path

    def _store(self,path,requests):
        content=json.dumps(dict(requests=list(requests),layout=requests.layout),sort_keys=True,separators=(',',':'),ensure_ascii=True)
        if len(content.encode())>8*1024*1024:raise ValueError('Draft size limit exceeded')
        path=self._path(path)
        path.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
        # A lost metadata commit can leave exactly this immutable version file.
        if path.exists():
            if path.stat().st_size>8*1024*1024 or path.read_text()!=content:raise RunConflict('Draft version artifact conflict')
            return
        descriptor=os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
        with os.fdopen(descriptor,'w',encoding='utf-8') as file:
            file.write(content);file.flush();os.fsync(file.fileno())

    def _row(self,c,actor_id,identity):
        Administration._admin(c,actor_id)
        row=c.exec_driver_sql('SELECT * FROM configuration_drafts WHERE draft_id=?',(identity,)).first()
        if row is None:raise RunUnavailable('Draft unavailable')
        return dict(row._mapping)

    def create(self,actor_id,rows,layout=None):
        with self.database.engine.connect() as c:Administration._admin(c,actor_id)
        requests=self._normalize(rows,layout)
        identity=str(uuid4())
        with self.database.transaction() as c:
            Administration._admin(c,actor_id)
            audit(c,actor_id,'configuration_draft_created',identity)
            path=self.root/identity/'v1.json'
            self._store(path,requests)
            stamp=now()
            c.exec_driver_sql('INSERT INTO configuration_drafts VALUES (?,?,?,?,?)',(identity,actor_id,1,stamp,stamp))
            c.exec_driver_sql('INSERT INTO configuration_draft_versions VALUES (?,?,?,?)',(identity,1,request_digest(requests),str(path)))
        return self.get(actor_id,identity)

    def update(self,actor_id,identity,expected_version,rows,layout=None):
        if type(expected_version) is not int or expected_version<1:raise ValueError('Invalid version')
        with self.database.engine.connect() as c:self._row(c,actor_id,identity)
        requests=self._normalize(rows,layout)
        with self.database.transaction() as c:
            current=self._row(c,actor_id,identity)
            if current['version']!=expected_version:raise RunConflict('Draft version conflict')
            version=expected_version+1
            audit(c,actor_id,'configuration_draft_versioned',identity)
            path=self.root/identity/('v'+str(version)+'.json')
            self._store(path,requests)
            c.exec_driver_sql('INSERT INTO configuration_draft_versions VALUES (?,?,?,?)',(identity,version,request_digest(requests),str(path)))
            c.exec_driver_sql('UPDATE configuration_drafts SET version=?,updated_at=? WHERE draft_id=?',(version,now(),identity))
        return self.get(actor_id,identity)

    def _load(self,actor_id,identity,version=None):
        with self.database.engine.connect() as c:
            c.exec_driver_sql('BEGIN')
            item=self._row(c,actor_id,identity)
            selected=version if version is not None else item['version']
            row=c.exec_driver_sql('SELECT request_digest,path FROM configuration_draft_versions WHERE draft_id=? AND version=?',(identity,selected)).first()
        if row is None:raise RunUnavailable('Draft version unavailable')
        path=self._path(row[1])
        if path.stat().st_size>8*1024*1024:raise RunUnavailable('Draft artifact limit exceeded')
        data=json.loads(path.read_text())
        if set(data)!={'requests','layout'}:raise RunUnavailable('Invalid draft artifact')
        requests=self._normalize(data['requests'],data['layout'])
        if request_digest(requests)!=row[0]:raise RunUnavailable('Draft integrity mismatch')
        item.update(version=selected,request_digest=row[0],requests=list(requests),layout=requests.layout)
        return item,requests

    def get(self,actor_id,identity,version=None):return self._load(actor_id,identity,version)[0]

    def build(self,actor_id,identity,version,source_run_id=None,max_evidence_age=3600):
        if type(max_evidence_age) is not int or not 1<=max_evidence_age<=86400:raise ValueError('Invalid evidence age')
        _,requests=self._load(actor_id,identity,version)
        if source_run_id is None:
            result=plan(requests,source='api-draft:'+identity,max_evidence_age=max_evidence_age)
            try:return self.plans.create(actor_id,result.content)
            finally:close_json_resources(result.view())
        with self.database.engine.connect() as c:
            Administration._admin(c,actor_id)
            row=c.exec_driver_sql('SELECT path,task,deleted_at,cleanup_operation_id FROM retained_runs WHERE run_id=?',(source_run_id,)).first()
        if row is None or row[1]!='configuration_observation_v2' or row[2] or row[3]:raise RunConflict('Source evidence unavailable')
        spool=self.registry._spool(row[0],row[1])
        with spool.indexed() as index:
            requests.source_digest=(spool.manifest.get('binding') or {}).get('workbook_digest')
            current=datetime.now(timezone.utc)
            validate_retained_observation(requests,spool,index,now=current,max_evidence_age=max_evidence_age)
            observations=bounded_observations(spool)
            result=None
            try:
                result=plan(requests,observations,source='retained-run:'+source_run_id,now=current,max_evidence_age=max_evidence_age)
                return self.plans.create(actor_id,result.content,source_run_id)
            finally:
                if result is not None:close_json_resources(result.view())
                close_json_resources(observations)
