"""Authenticated full/exact/VLAN MAC jobs through the existing worker, offline."""
import asyncio
from pathlib import Path

import httpx
import pytest

from orbitflow import mac_lookup
from orbitflow.backend.api import create_app
from orbitflow.backend.authorization import Administration
from orbitflow.backend.jobs import InventoryJobs
from orbitflow.backend.security import bootstrap
from orbitflow.backend.workbook import WorkbookTargets
from orbitflow.backend.mac_projection import replay_mac_run,mac_capture
from orbitflow.backend.projection import ProjectionService
from orbitflow.capabilities.mac import MacEntry,MacSnapshot
from orbitflow.inventory import SqliteInventoryStore
from orbitflow.result_spool import ResultSpool
from test_backend_mac_projection import pipeline
from test_inventory_refresh import CONFIG,seed,NOW


@pytest.fixture
def environment(pipeline,tmp_path,monkeypatch):
    db,state,connections,_=pipeline
    admin=bootstrap(db,'admin','fixture-password')
    source=tmp_path/'devices.xlsx'
    WorkbookTargets(db,source).put(admin,'192.0.2.1','fixture-user','fixture-password')
    jobs=InventoryJobs(db,source,run_root=tmp_path/'jobs',log_root=tmp_path/'logs')
    app=create_app(db,workbook=source,secure_cookies=False,log_root=tmp_path/'logs')
    state['unknown']=False
    def snapshot(*args,**kwargs):
        if state['fail']:raise ValueError('fixture-password not public')
        first=MacEntry('aa:bb:cc:dd:ee:ff','100','Gi0/1','DYNAMIC','dynamic','vlan')
        other=MacEntry('00:11:22:33:44:55','unknown' if state['unknown'] else '200','CPU','STATIC','static','vlan')
        return MacSnapshot(() if state['empty'] else (first,first,other),0 if state['empty'] else 3,source='show mac address-table')
    monkeypatch.setattr(mac_lookup.MacService,'collect',snapshot)
    monkeypatch.setattr(mac_lookup,'write_tables',lambda *a,**kw:pytest.fail('HTTP collection exported Excel'))
    return db,state,connections,admin,jobs,app


def test_mac_http_vlan_job_read_scope_duplicate_totals_and_idempotency(environment):
    db,state,connections,admin,jobs,app=environment
    async def scenario():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as client:
            url='/api/v1/mac-collection-jobs'
            body={'management_ips':['192.0.2.1'],'vlan':100}
            assert (await client.post(url,json=body)).status_code==401
            login=await client.post('/api/v1/auth/login',json={'username':'admin','password':'fixture-password'})
            headers={'X-CSRF-Token':login.json()['csrf_token'],'Idempotency-Key':'vlan-job'}
            assert (await client.post(url,json=body)).status_code==403
            queued=await client.post(url,json=body,headers=headers)
            assert queued.status_code==202,queued.text
            job_id=queued.json()['job_id']
            assert queued.json()['kind']=='mac' and queued.json()['scopes']=={'mac_vlan':'[100,null]'}
            assert connections==[]
            result=jobs.run_next(CONFIG,authorize_actor=True)
            assert result['state']=='completed' and result['projection_state']=='complete'
            assert result['capability_outcomes'][0]['status']=='success'
            assert (await client.get(url+'/'+job_id)).status_code==200
            assert (await client.get('/api/v1/core-collection-jobs/'+job_id)).status_code==404
            assert (await client.post(url,json=body,headers=headers)).json()['job_id']==job_id
            assert (await client.post(url,json={**body,'vlan':200},headers=headers)).status_code==409
            assert jobs.run_next(CONFIG) is None
            device=SqliteInventoryStore(db).contexts()[0].device_id
            route=f'/api/v1/devices/{device}/mac-addresses'
            saved=await client.get(route+'?vlan=100')
            assert saved.status_code==200 and saved.json()['vlan']==100
            assert len(saved.json()['items'][0]['entries'])==2
            assert saved.json()['metadata'][0]['selection_total']==2
            assert not (await client.get(route)).json()['data_available']
            assert (await client.get(route+'?vlan=200')).json()['items']==[]
            for bad in (0,4095,'wrong'):
                assert (await client.get(route+'?vlan='+str(bad))).status_code==422
    from test_backend_events import run_scenario
    run_scenario(scenario)
    assert connections==['192.0.2.1']


def test_unknown_vlan_mapping_is_incomplete_and_does_not_clear_previous(environment):
    db,state,connections,admin,jobs,app=environment
    jobs.submit(admin,['192.0.2.1'],mac_options={'vlan':100})
    first=jobs.run_next(CONFIG,authorize_actor=True)
    device=SqliteInventoryStore(db).contexts()[0].device_id
    state['unknown']=True
    jobs.submit(admin,['192.0.2.1'],mac_options={'vlan':100})
    result=jobs.run_next(CONFIG,authorize_actor=True)
    assert result['state']=='failed' and result['error_category'] is None
    assert result['outcomes'][0]['error_category']=='incomplete_scope'
    assert result['capability_outcomes'][0]['status']=='incomplete'
    assert result['capability_outcomes'][0]['projection_status']=='incomplete'
    assert result['projection_state']=='complete' and result['collection_state']=='complete'
    assert len(ProjectionService(db).saved(device,'mac_vlan',vlan=100)['items'][0]['entries'])==2
    jobs.submit(admin,['192.0.2.1'],mac_options={'mac':'aabb.ccdd.eeff','vlan':100})
    assert jobs.run_next(CONFIG,authorize_actor=True)['state']=='completed'


def test_mac_api_input_validation_and_scope_revocation(environment):
    db,state,connections,admin,jobs,app=environment
    administration=Administration(db)
    operator=administration.put_user(admin,'operator','operator',password='fixture-password')['user_id']
    device=seed(SqliteInventoryStore(db),'192.0.2.1','SERIAL1')
    administration.put_group(admin,'edge',[operator],[device.device_id])
    async def scenario():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as client:
            login=await client.post('/api/v1/auth/login',json={'username':'operator','password':'fixture-password'})
            headers={'X-CSRF-Token':login.json()['csrf_token']}
            url='/api/v1/mac-collection-jobs'
            for extra in ({'vlan':True},{'vlan':'100'},{'vlan':0},{'vlan':4095},{'vlan':1.5},{'mac':'bad'},{'xr_location':'bad;command'},{'password':'forbidden'}):
                assert (await client.post(url,headers=headers,json={'management_ips':['192.0.2.1'],**extra})).status_code==422
            assert (await client.post(url,headers=headers,json={'management_ips':['192.0.2.2']})).status_code==403
            accepted=await client.post(url,headers=headers,json={'management_ips':['192.0.2.1']})
            assert accepted.status_code==202
            job_id=accepted.json()['job_id']
            administration.put_group(admin,'edge',[],[])
            assert (await client.get(url+'/'+job_id)).status_code==403
            assert (await client.get(url+'/'+job_id+'/events')).status_code==403
            assert jobs.run_next(CONFIG,authorize_actor=True)['state']=='failed'
            assert connections==[]
    from test_backend_events import run_scenario
    run_scenario(scenario)


def test_mac_projection_failure_retains_completed_source_and_restart_does_not_recollect(environment,monkeypatch):
    db,state,connections,admin,jobs,app=environment
    job_id=jobs.submit(admin,['192.0.2.1'],mac_options={})
    original=ProjectionService.publish
    monkeypatch.setattr(ProjectionService,'publish',lambda *a:(_ for _ in ()).throw(OSError('synthetic storage failure')))
    result=jobs.run_next(CONFIG,authorize_actor=True)
    assert result['state']=='failed' and result['succeeded']==1 and result['failed']==0
    assert result['collection_state']=='complete' and result['projection_state']=='incomplete'
    assert ResultSpool(result['run_path']).manifest['collection_complete']
    monkeypatch.setattr(ProjectionService,'publish',original)
    assert replay_mac_run(result['run_path'],db)==1
    jobs.recover()
    assert jobs.run_next(CONFIG) is None and connections==['192.0.2.1']


def test_mac_queue_mandatory_audit_rollback_and_version_one_replay(environment,tmp_path):
    db,state,connections,admin,jobs,app=environment
    with db.transaction() as connection:
        connection.exec_driver_sql("CREATE TRIGGER reject_mac_queue BEFORE INSERT ON audit_events WHEN NEW.action='inventory_refresh_queued' BEGIN SELECT RAISE(ABORT,'audit unavailable'); END")
    with pytest.raises(Exception):jobs.submit(admin,['192.0.2.1'],mac_options={},idempotency_key='once')
    with db.engine.connect() as connection:
        for table in ('inventory_jobs','core_job_requests','inventory_submission_keys'):
            assert connection.exec_driver_sql('SELECT count(*) FROM '+table).scalar_one()==0
    device=seed(SqliteInventoryStore(db),'192.0.2.1','SERIAL1')
    entry=MacEntry('aa:bb:cc:dd:ee:ff','100','Gi1','DYNAMIC','dynamic','vlan')
    envelope=mac_capture(device.device_id,NOW,MacSnapshot((entry,),1))
    envelope['version']=1
    del envelope['capability'];del envelope['complete_for_scope']
    from orbitflow.execution import DeviceOutcome
    spool=ResultSpool.create(tmp_path/'legacy','mac_table',1)
    with spool.collection():spool.append(DeviceOutcome(1),payload=[[],[],[],[],[],envelope],target='192.0.2.1')
    assert replay_mac_run(spool.path,db)==1 and replay_mac_run(spool.path,db)==1


def test_mac_permissions_rechecked_at_connection_without_inventory_failure(environment,monkeypatch):
    db,state,connections,admin,jobs,app=environment
    administration=Administration(db)
    operator=administration.put_user(admin,'operator','operator',password='fixture-password')['user_id']
    device=seed(SqliteInventoryStore(db),'192.0.2.1','SERIAL1')
    administration.put_group(admin,'edge',[operator],[device.device_id])
    original=mac_lookup.run_lookup
    def revoke_before_dispatch(*args,**kwargs):
        administration.put_group(admin,'edge',[],[])
        return original(*args,**kwargs)
    monkeypatch.setattr(mac_lookup,'run_lookup',revoke_before_dispatch)
    jobs.submit(operator,['192.0.2.1'],mac_options={})
    result=jobs.run_next(CONFIG,authorize_actor=True)
    assert result['outcomes'][0]['stage']=='authorization'
    assert result['outcomes'][0]['error_category']=='permission_denied'
    assert result['capability_outcomes'][0]['status']=='not_collected' and connections==[]
    assert SqliteInventoryStore(db).contexts()[0].collection_status=='success'


def test_network_permission_error_is_not_misclassified_as_scope_denial(environment,monkeypatch):
    db,state,connections,admin,jobs,app=environment
    def unavailable(*args,**kwargs):raise PermissionError('synthetic device transport denial')
    monkeypatch.setattr(mac_lookup,'connect_device',unavailable)
    jobs.submit(admin,['192.0.2.1'],mac_options={})
    result=jobs.run_next(CONFIG,authorize_actor=True)
    assert result['outcomes'][0]['stage']=='collection'
    assert result['outcomes'][0]['error_category']=='device_failure'
