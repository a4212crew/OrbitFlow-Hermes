"""Fresh MAC CLI workflow -> durable envelope -> scoped saved HTTP, offline."""
import asyncio
from datetime import datetime,timedelta,timezone
from pathlib import Path
from unittest.mock import Mock

import httpx
import pytest

from orbitflow import mac_lookup
from orbitflow.backend.api import create_app
from orbitflow.backend.database import ApplicationDatabase
from orbitflow.backend.mac_projection import replay_mac_run
from orbitflow.backend.projection import ProjectionService
from orbitflow.backend.security import bootstrap
from orbitflow.capabilities.mac import MacEntry,MacSnapshot
from orbitflow.inventory import SqliteInventoryStore
from orbitflow.transport import DeviceSession
from test_cli_lifecycle import Channel
from test_inventory_refresh import CONFIG


@pytest.fixture
def pipeline(tmp_path,monkeypatch):
    monkeypatch.chdir(tmp_path)
    db=ApplicationDatabase('data/application/orbitflow.db')
    db.initialize()
    state={'fail':False,'empty':False}
    connections=[]
    def connect(ip,*a,**kw):
        connections.append(ip)
        channel=Channel('router#',{'':'','terminal length 0':'',
            'show version':'Cisco IOS Software, Version 15.2\nrouter uptime is 4 days\nWS-C3750X',
            'show inventory':'NAME: chassis\nPID: WS-C3750X, VID: V02\nSN: SERIAL1'})
        return DeviceSession(Mock(invoke_shell=Mock(return_value=channel)),lambda:None)
    def snapshot(*a,**kw):
        if state['fail']:raise ValueError('sensitive failure fixture-password')
        first=MacEntry('aa:bb:cc:dd:ee:ff','BD-named','Gi0/1','DYNAMIC','dynamic','slot-one')
        second=MacEntry('00:11:22:33:44:55','VLAN-scope','CPU','STATIC','static')
        entries=() if state['empty'] else (first,first,second)
        return MacSnapshot(entries,len(entries),(('slot-one',2 if entries else 0),),source='show mac address-table')
    monkeypatch.setattr(mac_lookup,'connect_device',connect)
    monkeypatch.setattr(mac_lookup.MacService,'collect',snapshot)
    monkeypatch.setattr(mac_lookup.InterfaceService,'collect',lambda *a,**kw:[])
    monkeypatch.setattr(mac_lookup.VlanService,'collect',lambda *a,**kw:None)
    def collect(**kwargs):
        return mac_lookup.run_lookup([{'management_ip':'192.0.2.1','username':'fixture-user','password':'fixture-password'}],CONFIG,
            inventory_path=db.path,reports_dir=tmp_path/'reports',spool_root=tmp_path/'runs',log_root=tmp_path/'logs',**kwargs)
    yield db,state,connections,collect
    db.close()


def test_full_exact_duplicate_totals_and_empty_scope(pipeline):
    db,state,connections,collect=pipeline
    assert collect().is_file()
    device=SqliteInventoryStore(db).contexts()[0].device_id
    service=ProjectionService(db)
    saved=service.saved(device,'mac')
    assert len(saved['items'])==2 and len(saved['items'][1]['entries'])==2
    assert saved['metadata'][0]['table_total']==3 and saved['metadata'][0]['selection_total']==3
    assert saved['items'][1]['entries'][0]['domain']=='BD-named'
    state['empty']=True
    collect(mac='aabb.ccdd.eeff')
    saved=service.saved(device,'mac')
    assert [item['mac'] for item in saved['items']]==['00:11:22:33:44:55']
    assert saved['metadata'][-1]['scope']=='aa:bb:cc:dd:ee:ff' and saved['metadata'][-1]['selection_total']==0
    collect()
    assert service.saved(device,'mac')['items']==[]
    assert service.saved(device,'mac')['data_available']


def test_failure_retains_previous_mac_and_records_failed_attempt(pipeline):
    db,state,connections,collect=pipeline
    collect()
    device=SqliteInventoryStore(db).contexts()[0].device_id
    state['fail']=True
    collect()
    saved=ProjectionService(db).saved(device,'mac')
    assert len(saved['items'])==2 and saved['attempts'][-1]['status']=='failed'
    assert 'fixture-password' not in db.path.read_bytes().decode('latin1')


def test_export_failure_retains_projection_and_offline_idempotent_replay(pipeline,tmp_path,monkeypatch):
    db,state,connections,collect=pipeline
    monkeypatch.setattr(mac_lookup,'write_tables',Mock(side_effect=OSError('export failure')))
    with pytest.raises(OSError):collect(mac='aabb.ccdd.eeff')
    device=SqliteInventoryStore(db).contexts()[0].device_id
    saved=ProjectionService(db).saved(device,'mac')
    assert len(saved['items'])==1 and len(saved['items'][0]['entries'])==2
    assert saved['metadata'][0]['table_total']==3 and saved['metadata'][0]['selection_total']==2
    run=next((tmp_path/'runs').iterdir())
    assert replay_mac_run(run,db)==1 and replay_mac_run(run,db)==1
    assert connections==['192.0.2.1']
    with db.engine.connect() as connection:
        assert connection.exec_driver_sql("SELECT count(*) FROM projection_checkpoints WHERE capability='mac'").scalar_one()==1


def test_vlan_filtered_report_does_not_publish_full_or_inferred_state(pipeline):
    db,state,connections,collect=pipeline
    collect(vlan=100)
    device=SqliteInventoryStore(db).contexts()[0].device_id
    assert not ProjectionService(db).saved(device,'mac')['data_available']


def test_saved_mac_http_is_typed_offline_and_group_scoped(pipeline,tmp_path,monkeypatch):
    db,state,connections,collect=pipeline
    collect()
    admin=bootstrap(db,'admin','fixture-password')
    device=SqliteInventoryStore(db).contexts()[0].device_id
    from orbitflow.backend.authorization import Administration
    administration=Administration(db)
    viewer=administration.put_user(admin,'viewer','viewer',password='fixture-password')['user_id']
    app=create_app(db,secure_cookies=False,log_root=tmp_path/'logs')
    monkeypatch.setattr(mac_lookup,'connect_device',Mock(side_effect=AssertionError('saved GET connected')))
    async def scenario():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as client:
            url=f'/api/v1/devices/{device}/mac-addresses'
            assert (await client.get(url)).status_code==401
            await client.post('/api/v1/auth/login',json={'username':'viewer','password':'fixture-password'})
            assert (await client.get(url)).status_code==403
            administration.put_group(admin,'edge',[viewer],[device])
            response=await client.get(url)
            assert response.status_code==200 and response.json()['metadata'][0]['table_total']==3
            assert len(response.json()['items'][1]['entries'])==2
            administration.put_group(admin,'edge',[],[])
            assert (await client.get(url)).status_code==403
    from test_backend_events import run_scenario
    run_scenario(scenario)
    assert connections==['192.0.2.1']


def test_standalone_collect_device_keeps_five_group_contract(pipeline):
    db,state,connections,collect=pipeline
    target={'management_ip':'192.0.2.1','username':'fixture-user','password':'fixture-password'}
    groups=mac_lookup.collect_device(target,CONFIG,SqliteInventoryStore(db))
    assert len(groups)==5
    state['fail']=True
    with pytest.raises(ValueError):mac_lookup.collect_device(target,CONFIG,SqliteInventoryStore(db))


def test_invalid_mac_metadata_cannot_replace_facts_or_receipt(pipeline):
    from dataclasses import replace
    from orbitflow.backend.projection import Capture
    from orbitflow.backend.observation_models import MacGroup
    db,state,connections,collect=pipeline
    collect()
    device=SqliteInventoryStore(db).contexts()[0].device_id
    service=ProjectionService(db)
    before=service.saved(device,'mac')
    capture=Capture('invalid-metadata',device,'mac',datetime.now(timezone.utc)+timedelta(seconds=1),(),
        metadata={'table_total':0,'selection_total':1,'scoped_totals':[],'source':'show mac address-table'})
    with pytest.raises(ValueError,match='selection total'):service.publish(capture)
    assert service.saved(device,'mac')==before
    with db.engine.connect() as connection:
        assert connection.exec_driver_sql("SELECT count(*) FROM projection_checkpoints WHERE run_id='invalid-metadata'").scalar_one()==0


def test_saved_mac_facts_and_metadata_share_read_snapshot(pipeline):
    from sqlalchemy import event
    from orbitflow.backend.projection import Capture
    db,state,connections,collect=pipeline
    collect()
    device=SqliteInventoryStore(db).contexts()[0].device_id
    service=ProjectionService(db)
    published=False
    def interleave(connection,cursor,statement,parameters,context,many):
        nonlocal published
        if not published and statement.startswith('SELECT scope, generation, run_id, facts FROM observations'):
            published=True
            service.publish(Capture('concurrent-empty',device,'mac',datetime.now(timezone.utc)+timedelta(seconds=1),(),
                metadata={'table_total':0,'selection_total':0,'scoped_totals':[],'source':'show mac address-table'}))
    event.listen(db.engine,'after_cursor_execute',interleave)
    try:saved=service.saved(device,'mac')
    finally:event.remove(db.engine,'after_cursor_execute',interleave)
    assert published and len(saved['items'])==2 and saved['metadata'][0]['table_total']==3
    latest=service.saved(device,'mac')
    assert latest['items']==[] and latest['metadata'][0]['table_total']==0
