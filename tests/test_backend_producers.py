"""Actual report producers -> retained r.db -> independently saved core state."""
from datetime import timedelta
from io import StringIO
from unittest.mock import Mock

import pytest

from orbitflow import reporting
from orbitflow.backend.producers import replay_core_report
from orbitflow.backend.projection import ProjectionService
from orbitflow.inventory import open_inventory_store
from orbitflow.models import InterfaceRecord, InterfaceVlanObservation, VlanObject, VlanState
from orbitflow.result_spool import ResultSpool
from orbitflow.transport import DeviceSession
from test_cli_lifecycle import Channel
from test_inventory_refresh import NOW, CONFIG


@pytest.fixture
def collection(tmp_path,monkeypatch):
    monkeypatch.chdir(tmp_path)
    state = {'fail':None,'empty':False,'time':NOW}
    connections = []
    def connect(*args,**kw):
        connections.append(args[0])
        channel = Channel('router#',{'':'','terminal length 0':'',
            'show version':'Cisco IOS Software, Version 15.2\nrouter uptime is 4 days\nWS-C3750X',
            'show inventory':'NAME: chassis\nPID: WS-C3750X, VID: V02\nSN: SERIAL1'})
        return DeviceSession(Mock(invoke_shell=Mock(return_value=channel)),lambda:None)
    def interfaces(*args,**kw):
        if state['fail']=='interfaces': raise ValueError('synthetic interface failure')
        return [] if state['empty'] else [InterfaceRecord('router','192.0.2.1','cisco_ios','Gi0/1','fixture-password','up','up',state['time'])]
    def vlans(*args,**kw):
        if state['fail']=='vlans': raise ValueError('synthetic VLAN failure')
        detail = InterfaceVlanObservation('Gi0/1',outer_vlan=100,inner_vlan=200,bridge_domains=('named-vsi',),service_mappings=('100/200 -> named-vsi',))
        records = () if state['empty'] else (InterfaceVlanObservation('Gi0/1',tagged_vlans='ALL',service_details=(detail,)),InterfaceVlanObservation('Gi0/2',tagged_vlans='NONE'))
        objects = () if state['empty'] else (VlanObject('vsi','named-vsi',domain_id='named-vsi'),)
        return VlanState('router','192.0.2.1','cisco_ios',records,objects,state['time'])
    monkeypatch.setattr(reporting,'connect_device',connect)
    monkeypatch.setattr(reporting,'InterfaceService',lambda:Mock(collect=interfaces))
    monkeypatch.setattr(reporting,'VlanService',lambda:Mock(collect=vlans))
    monkeypatch.setattr(reporting,'AggregationService',lambda:Mock(collect=lambda *a,**kw:None))
    def collect():
        return reporting.run_report([{'management_ip':'192.0.2.1','username':'fixture-user','password':'fixture-password'}],
            CONFIG,reports_dir=tmp_path/'reports',spool_root=tmp_path/'runs',log_root=tmp_path/'logs',
            output=StringIO(),clock=lambda:state['time'])
    return state,connections,collect


@pytest.mark.parametrize('failed', ['interfaces','vlans',None])
def test_capabilities_publish_independently_after_durable_collection(collection,tmp_path,failed):
    state,connections,collect=collection
    state['fail']=failed
    assert collect().is_file()
    store=open_inventory_store(writable=False)
    service=ProjectionService(store.database)
    device=store.contexts()[0].device_id
    assert service.saved(device,'interfaces')['data_available']==(failed!='interfaces')
    assert service.saved(device,'forwarding')['data_available']==(failed!='vlans')
    assert service.saved(device,'vlan_objects')['data_available']==(failed!='vlans')
    run=next((tmp_path/'runs').iterdir())
    spool=ResultSpool(run)
    assert spool.database_path.is_file() and spool.manifest['collection_complete']
    assert replay_core_report(run,store.database)==3
    assert connections==['192.0.2.1']
    with store.database.engine.connect() as connection:
        assert connection.exec_driver_sql('SELECT count(*) FROM projection_checkpoints').scalar_one()==3
    if failed!='interfaces':
        assert service.saved(device,'interfaces')['items'][0]['port_description']=='[REDACTED]'
    if failed!='vlans':
        forwarded=service.saved(device,'forwarding')['items']
        assert [item['tagged_vlans'] for item in forwarded]==['ALL','NONE']
        detail=forwarded[0]['service_details'][0]
        assert (detail['outer_vlan'],detail['inner_vlan'])==(100,200)
        assert detail['bridge_domains']==['named-vsi']
        assert service.saved(device,'vlan_objects')['items'][0]['bridge_domain_id']=='named-vsi'


def test_excel_failure_preserves_saved_state_and_replay_source(collection,tmp_path,monkeypatch):
    state,connections,collect=collection
    monkeypatch.setattr(reporting,'write_workbook',Mock(side_effect=OSError('output failure')))
    with pytest.raises(OSError):collect()
    store=open_inventory_store(writable=False)
    device=store.contexts()[0].device_id
    assert ProjectionService(store.database).saved(device,'interfaces')['data_available']
    run=next((tmp_path/'runs').iterdir())
    monkeypatch.setattr(reporting,'connect_device',Mock(side_effect=AssertionError('no replay networking')))
    assert replay_core_report(run,store.database)==3
    assert ResultSpool(run).database_path.is_file()


def test_failure_preserves_facts_then_authoritative_empty_clears(collection):
    state,_,collect=collection
    collect()
    store=open_inventory_store(writable=False)
    device=store.contexts()[0].device_id
    service=ProjectionService(store.database)
    state.update(fail='interfaces',time=NOW+timedelta(seconds=1))
    collect()
    assert len(service.saved(device,'interfaces')['items'])==1
    assert service.saved(device,'interfaces')['attempts'][-1]['status']=='failed'
    state.update(fail=None,empty=True,time=NOW+timedelta(seconds=2))
    collect()
    for capability in ('interfaces','forwarding','vlan_objects'):
        saved=service.saved(device,capability)
        assert saved['data_available'] and saved['items']==[]


def test_projection_failure_retains_completed_source_for_offline_resume(collection,tmp_path,monkeypatch):
    state,connections,collect=collection
    original=ProjectionService.publish
    count=0
    def fail_after_one(self,capture):
        nonlocal count
        count+=1
        if count==2:raise OSError('projection storage unavailable')
        return original(self,capture)
    monkeypatch.setattr(ProjectionService,'publish',fail_after_one)
    with pytest.raises(OSError):collect()
    run=next((tmp_path/'runs').iterdir())
    assert ResultSpool(run).manifest['collection_complete']
    assert list((tmp_path/'reports').glob('*.xlsx'))==[]
    monkeypatch.setattr(ProjectionService,'publish',original)
    store=open_inventory_store(writable=False)
    assert replay_core_report(run,store.database)==3
    assert connections==['192.0.2.1']
    with store.database.engine.connect() as connection:
        assert connection.exec_driver_sql('SELECT count(*) FROM projection_checkpoints').scalar_one()==3
