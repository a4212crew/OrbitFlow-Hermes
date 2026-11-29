"""HTTP -> shared durable queue -> real core producer -> saved state, offline."""
import asyncio
import json
from pathlib import Path

import httpx
import pytest

from orbitflow.backend.api import create_app
from orbitflow.backend.database import ApplicationDatabase
from orbitflow.backend.jobs import InventoryJobs, SubmissionConflict
from orbitflow.backend.security import bootstrap
from orbitflow.backend.workbook import WorkbookTargets
from orbitflow.backend.projection import ProjectionService
from orbitflow.inventory import SqliteInventoryStore
from orbitflow.result_spool import ResultSpool
from test_backend_producers import collection
from test_inventory_refresh import CONFIG


@pytest.fixture
def core(collection,tmp_path):
    db=ApplicationDatabase('data/application/orbitflow.db')
    db.initialize()
    admin=bootstrap(db,'admin','fixture-password')
    workbook=tmp_path/'devices.xlsx'
    WorkbookTargets(db,workbook).put(admin,'192.0.2.1','fixture-user','fixture-password')
    jobs=InventoryJobs(db,workbook,run_root=tmp_path/'core-runs',log_root=tmp_path/'logs')
    app=create_app(db,workbook=workbook,secure_cookies=False,log_root=tmp_path/'logs')
    yield collection,db,admin,jobs,app
    db.close()


def test_http_core_job_full_and_exact_scope_preserve_unrelated_state(core,monkeypatch,tmp_path):
    (state,connections,_),db,admin,jobs,app=core
    from orbitflow import reporting
    monkeypatch.setattr(reporting,'write_workbook',lambda *a,**kw:pytest.fail('API must not export'))
    async def scenario():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as client:
            url='/api/v1/core-collection-jobs'
            assert (await client.post(url,json={'management_ips':['192.0.2.1']})).status_code==401
            login=await client.post('/api/v1/auth/login',json={'username':'admin','password':'fixture-password'})
            headers={'X-CSRF-Token':login.json()['csrf_token'],'Idempotency-Key':'full-1'}
            assert (await client.post(url,json={'management_ips':['192.0.2.1']})).status_code==403
            queued=await client.post(url,headers=headers,json={'management_ips':['192.0.2.1']})
            assert queued.status_code==202,queued.text
            job_id=queued.json()['job_id']
            assert queued.json()['projection_state']=='not_started'
            assert connections==[]
            result=jobs.run_next(CONFIG,authorize_actor=True)
            assert result['state']=='completed' and result['collection_state']=='complete'
            assert result['projection_state']=='complete' and len(result['capability_outcomes'])==3
            assert all(item['projection_status']=='published' for item in result['capability_outcomes'])
            saved=await client.get(url+'/'+job_id)
            assert saved.status_code==200 and saved.json()['projection_state']=='complete'
            assert (await client.get('/api/v1/inventory-refresh-jobs/'+job_id)).status_code==404
            retry=await client.post(url,headers=headers,json={'management_ips':['192.0.2.1']})
            assert retry.json()['job_id']==job_id and jobs.run_next(CONFIG) is None
            conflict=await client.post(url,headers=headers,json={'management_ips':['192.0.2.1'],'capabilities':['interfaces']})
            assert conflict.status_code==409
            device=SqliteInventoryStore(db).contexts()[0].device_id
            forward='/api/v1/devices/'+device+'/forwarding'
            assert len((await client.get(forward)).json()['items'])==2
            state['empty']=True
            exact=await client.post(url,headers={**headers,'Idempotency-Key':'exact-1'},json={
                'management_ips':['192.0.2.1'],'capabilities':['forwarding'], 'scopes':{'forwarding':'Gi0/1'}})
            assert exact.status_code==202
            second=jobs.run_next(CONFIG,authorize_actor=True)
            assert second['state']=='completed' and len(second['capability_outcomes'])==1
            assert second['capability_outcomes'][0]['scope']=='Gi0/1'
            assert [item['interface_name'] for item in (await client.get(forward)).json()['items']]==['Gi0/2']
            assert len(ProjectionService(db).saved(device,'interfaces')['items'])==1
    from test_backend_events import run_scenario
    run_scenario(scenario)
    assert connections==['192.0.2.1','192.0.2.1']
    assert len(list((tmp_path/'core-runs').glob('*/r.db')))==2
    assert not list((tmp_path/'outputs').rglob('*.xlsx'))


@pytest.mark.parametrize('failed',['interfaces','vlans'])
def test_core_job_independent_capability_failure_and_retained_evidence(core,failed):
    (state,connections,_),db,admin,jobs,app=core
    state['fail']=failed
    job_id=jobs.submit(admin,['192.0.2.1'],capabilities=['interfaces','forwarding','vlan_objects'])
    result=jobs.run_next(CONFIG,authorize_actor=True)
    assert result['state']=='partial' and result['failed']==1 and result['succeeded']==0
    assert result['projection_state']=='complete' and result['collection_state']=='complete'
    statuses={item['capability']:item['status'] for item in result['capability_outcomes']}
    assert statuses['interfaces']==('failed' if failed=='interfaces' else 'success')
    assert statuses['forwarding']==('failed' if failed=='vlans' else 'success')
    assert ResultSpool(result['run_path']).manifest['collection_complete']
    assert len(jobs.events(job_id))>=4


def test_core_projection_failure_is_not_invented_device_failure(core,monkeypatch):
    (_,connections,_),db,admin,jobs,app=core
    jobs.submit(admin,['192.0.2.1'],capabilities=['interfaces','forwarding'])
    original=ProjectionService.publish
    calls=0
    def fail(self,capture):
        nonlocal calls
        calls+=1
        if calls==2:raise OSError('synthetic projection failure')
        return original(self,capture)
    monkeypatch.setattr(ProjectionService,'publish',fail)
    result=jobs.run_next(CONFIG,authorize_actor=True)
    assert result['state']=='failed' and result['error_category']=='collection_failed'
    assert result['succeeded']==1 and result['failed']==0 and result['unfinished']==0
    assert result['collection_state']=='complete' and result['projection_state']=='incomplete'
    assert sorted(item['projection_status'] for item in result['capability_outcomes'])==['pending','published']
    assert ResultSpool(result['run_path']).manifest['collection_complete']
    assert connections==['192.0.2.1'] and jobs.run_next(CONFIG) is None


def test_selection_validation_and_cross_kind_idempotency(core):
    _,db,admin,jobs,app=core
    first=jobs.submit(admin,['192.0.2.1'],idempotency_key='shared')
    with pytest.raises(SubmissionConflict):
        jobs.submit(admin,['192.0.2.1'],idempotency_key='shared',capabilities=['interfaces'])
    for capabilities,scopes in [([],{}),(['interfaces','interfaces'],{}),(['unknown'],{}),(['interfaces'],{'forwarding':'Gi1'}),(['interfaces'],{'interfaces':'x\n'}),(['vlan_objects'],{'vlan_objects':'not-json'})]:
        with pytest.raises(ValueError):jobs.submit(admin,['192.0.2.1'],capabilities=capabilities,scopes=scopes)
    assert jobs.get(first)['state']=='queued'
    exact=jobs.submit(admin,['192.0.2.1'],capabilities=['vlan_objects'],scopes={'vlan_objects':'["vsi", "named-vsi"]'},idempotency_key='object')
    assert jobs.get(exact)['scopes']['vlan_objects']=='["vsi","named-vsi"]'
    assert jobs.submit(admin,['192.0.2.1'],capabilities=['vlan_objects'],scopes={'vlan_objects':'["vsi","named-vsi"]'},idempotency_key='object')==exact


def test_core_recover_never_recollects_interrupted_job(core):
    _,db,admin,jobs,app=core
    job_id=jobs.submit(admin,['192.0.2.1'],capabilities=['interfaces'])
    with db.transaction() as connection:
        connection.exec_driver_sql("UPDATE inventory_jobs SET state='running' WHERE job_id=?",(job_id,))
    jobs.recover()
    result=jobs.get(job_id)
    assert result['state']=='interrupted' and result['projection_state']=='incomplete'
    assert result['completed']==0 and result['unfinished']==1
    assert jobs.run_next(CONFIG) is None


def test_core_http_scopes_viewer_and_mixed_batch_denial(core):
    _,db,admin,jobs,app=core
    from orbitflow.backend.authorization import Administration
    from test_inventory_refresh import seed
    service=Administration(db)
    operator=service.put_user(admin,'operator','operator',password='fixture-password')['user_id']
    viewer=service.put_user(admin,'viewer','viewer',password='fixture-password')['user_id']
    device=seed(SqliteInventoryStore(db),'192.0.2.1','SERIAL1')
    service.put_group(admin,'edge',[operator,viewer],[device.device_id])
    async def scenario():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as client:
            login=await client.post('/api/v1/auth/login',json={'username':'viewer','password':'fixture-password'})
            assert (await client.post('/api/v1/core-collection-jobs',headers={'X-CSRF-Token':login.json()['csrf_token']},json={'management_ips':['192.0.2.1']})).status_code==403
            login=await client.post('/api/v1/auth/login',json={'username':'operator','password':'fixture-password'})
            headers={'X-CSRF-Token':login.json()['csrf_token']}
            assert (await client.post('/api/v1/core-collection-jobs',headers=headers,json={'management_ips':['192.0.2.1','192.0.2.2']})).status_code==403
            accepted=await client.post('/api/v1/core-collection-jobs',headers=headers,json={'management_ips':['192.0.2.1'],'capabilities':['interfaces']})
            assert accepted.status_code==202
            result=jobs.run_next(CONFIG,authorize_actor=True)
            assert result['state']=='completed'
            url='/api/v1/core-collection-jobs/'+accepted.json()['job_id']
            assert (await client.get(url)).json()['run_path'] is None
            service.put_group(admin,'edge',[],[])
            assert (await client.get(url)).status_code==403
            assert (await client.get(url+'/events')).status_code==403
    from test_backend_events import run_scenario
    run_scenario(scenario)


def test_1500_core_targets_use_bounded_shared_runner_and_durable_positions(core,monkeypatch,tmp_path):
    from dataclasses import replace
    from orbitflow import reporting
    from orbitflow.config import ExecutionConfig
    from orbitflow.inventory.store import _serialize
    from orbitflow.models import VlanState
    from test_inventory_refresh import seed,NOW
    import sqlite3
    import threading
    (_,connections,_),db,admin,jobs,app=core
    reference=seed(SqliteInventoryStore(db),'192.0.2.1','SERIAL1')
    addresses=[f'198.18.{position//256}.{position%256}' for position in range(1500)]
    contexts={ip:replace(reference,device_id='device-'+str(position),management_ip=ip,
        observed_management_ips=(ip,),serial_number='serial-'+str(position)) for position,ip in enumerate(addresses)}
    with db.transaction() as connection:
        for context in contexts.values():
            connection.exec_driver_sql('INSERT INTO devices VALUES (?,?)',(context.device_id,json.dumps(_serialize(context))))
    from openpyxl import Workbook
    book=Workbook()
    book.active.append(['management_ip','username','password'])
    for ip in addresses:book.active.append([ip,'fixture-user','fixture-password'])
    book.save(jobs.workbook)
    book.close()
    monkeypatch.setattr(reporting.DeviceInventoryResolver,'resolve',lambda self,session,*,management_ip,cli:contexts[management_ip])
    lock=threading.Lock()
    active=peak=0
    def interfaces(session,context,**kw):
        nonlocal active,peak
        with lock:
            active+=1
            peak=max(peak,active)
        try:return []
        finally:
            with lock:active-=1
    monkeypatch.setattr(reporting,'InterfaceService',lambda:type('Service',(),{'collect':staticmethod(interfaces)})())
    job_id=jobs.submit(admin,addresses,capabilities=['interfaces'])
    result=jobs.run_next(CONFIG,authorize_actor=True,execution_config=ExecutionConfig(5,0))
    assert result['state']=='completed' and result['requested']==result['completed']==result['succeeded']==1500
    assert len(result['capability_outcomes'])==1500 and result['projection_state']=='complete'
    assert len(connections)==1500 and 1<=peak<=5
    spool=ResultSpool(result['run_path'])
    with sqlite3.connect(spool.database_path) as connection:
        positions=[row[0] for row in connection.execute('SELECT position FROM results ORDER BY position')]
    assert positions==list(range(1,1501))
    assert jobs.get(job_id)['unfinished']==0


def test_wrong_scope_callback_rolls_back_job_outcome_without_inventing_failure(core,monkeypatch):
    from orbitflow import reporting
    (_,connections,_),db,admin,jobs,app=core
    original=reporting.run_report
    def wrong_scope(*args,**kwargs):
        sink=kwargs['on_attempt']
        def alter(position,address,payload):
            payload[4][0]['scope']='foreign-interface'
            sink(position,address,payload)
        kwargs['on_attempt']=alter
        return original(*args,**kwargs)
    monkeypatch.setattr(reporting,'run_report',wrong_scope)
    jobs.submit(admin,['192.0.2.1'],capabilities=['interfaces'],scopes={'interfaces':'Gi0/1'})
    result=jobs.run_next(CONFIG,authorize_actor=True)
    assert result['state']=='failed' and result['unfinished']==1
    assert result['completed']==result['failed']==0 and result['capability_outcomes']==[]
    assert Path(result['run_path']).is_dir()
    with db.engine.connect() as connection:
        assert connection.exec_driver_sql('SELECT count(*) FROM projection_checkpoints').scalar_one()==0
