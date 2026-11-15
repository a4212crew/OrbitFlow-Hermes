"""Proof-based VLAN MAC scope and overlap without vendor reinterpretation."""
from dataclasses import replace
from datetime import timedelta

import pytest

from orbitflow.backend.database import ApplicationDatabase
from orbitflow.backend.mac_projection import mac_capture
from orbitflow.backend.mac_scopes import mac_selection,parse_vlan_scope
from orbitflow.backend.projection import Capture,ProjectionService
from orbitflow.backend.observation_models import VlanMacGroup
from orbitflow.capabilities.mac import MacEntry,MacSnapshot
from orbitflow.capabilities.mac_forwarding import enrich
from orbitflow.inventory import SqliteInventoryStore
from test_inventory_refresh import seed,NOW

A='aa:bb:cc:dd:ee:ff'
B='00:11:22:33:44:55'


@pytest.fixture
def state(tmp_path):
    db=ApplicationDatabase(tmp_path/'app.db');db.initialize()
    context=seed(SqliteInventoryStore(db),'192.0.2.1','SERIAL1')
    yield db,context,ProjectionService(db)
    db.close()


def table(domain='100',unknown=False):
    entry=MacEntry(A,domain,'Gi0/1','DYNAMIC','dynamic','vlan')
    other=MacEntry(B,'unproven' if unknown else '200','CPU','STATIC','static','vlan')
    return MacSnapshot((entry,entry,other),3,source='show mac address-table')


def publish(state,snapshot,offset=0,*,mac=None,vlan=100,run=None):
    db,context,service=state
    envelope=mac_capture(context.device_id,NOW+timedelta(seconds=offset),snapshot,mac=mac,vlan=vlan,
        observations=enrich(snapshot,context) if snapshot is not None else None)
    records=tuple(VlanMacGroup(raw['mac'],tuple(MacEntry(**entry) for entry in raw['entries']),raw['vlan']) for raw in envelope['records'])
    disposition=service.publish(Capture(run or 'run-'+str(offset),context.device_id,'mac_vlan',NOW+timedelta(seconds=offset),records,
        scope=envelope['scope'],success=envelope['success'],complete_for_scope=envelope['complete_for_scope'],metadata=envelope['metadata']))
    return envelope,disposition


def test_vlan_views_preserve_duplicates_and_other_vlan_and_mac_scopes(state):
    db,context,service=state
    envelope,disposition=publish(state,table())
    assert disposition=='published' and envelope['complete_for_scope']
    saved=service.saved(context.device_id,'mac_vlan',vlan=100)
    assert len(saved['items'])==1 and len(saved['items'][0]['entries'])==2
    assert saved['metadata'][0]['table_total']==3 and saved['metadata'][0]['selection_total']==2
    publish(state,table(),1,vlan=200)
    assert service.saved(context.device_id,'mac_vlan',vlan=200)['items'][0]['mac']==B
    empty=MacSnapshot((),0,source='show mac address-table')
    publish(state,empty,2,mac=A)
    assert service.saved(context.device_id,'mac_vlan',vlan=100)['items']==[]
    assert len(service.saved(context.device_id,'mac_vlan',vlan=200)['items'])==1
    assert not service.saved(context.device_id,'mac')['data_available']
    publish(state,table(),1.5,run='delayed-covered-full')
    assert service.saved(context.device_id,'mac_vlan',vlan=100)['items']==[]
    publish(state,table(),3)
    assert len(service.saved(context.device_id,'mac_vlan',vlan=100)['items'][0]['entries'])==2


def test_unknown_proof_never_clears_covered_facts_but_exact_mac_is_independent(state):
    db,context,service=state
    publish(state,table())
    envelope,disposition=publish(state,table(unknown=True),1)
    assert not envelope['complete_for_scope'] and disposition=='incomplete'
    assert len(service.saved(context.device_id,'mac_vlan',vlan=100)['items'][0]['entries'])==2
    assert service.saved(context.device_id,'mac_vlan',vlan=100)['attempts'][-1]['status']=='incomplete'
    envelope,disposition=publish(state,table(unknown=True),2,mac=A)
    assert envelope['complete_for_scope'] and disposition=='published'
    _,disposition=publish(state,None,3)
    assert disposition=='failed' and service.saved(context.device_id,'mac_vlan',vlan=100)['items']


@pytest.mark.parametrize('family,platform,scope',[('ME3600X','cisco_ios','bridge-domain'),('ASR920','cisco_xe','bridge-domain'),('NCS540','cisco_xr','bridge-domain')])
def test_service_and_bridge_numbers_are_not_vlan_proof(state,family,platform,scope):
    _,context,_=state
    context=replace(context,device_family=family,platform=platform)
    snapshot=MacSnapshot((MacEntry(A,'100','Gi0/1+Efp100','DYNAMIC','dynamic',scope),),1)
    envelope=mac_capture(context.device_id,NOW,snapshot,vlan=100,observations=enrich(snapshot,context))
    assert not envelope['complete_for_scope'] and envelope['records']==[]


@pytest.mark.parametrize('vlan',[True,0,4095,'100',1.5])
def test_vlan_scope_validation(vlan):
    with pytest.raises(ValueError):mac_selection(vlan=vlan)


def test_scope_identity_validation_and_association(state):
    assert parse_vlan_scope('[100,"aa:bb:cc:dd:ee:ff"]')==(100,A)
    for scope in ('[true,null]','[100, null]','[4095,null]','[100,"aabb.ccdd.eeff"]'):
        with pytest.raises(ValueError):parse_vlan_scope(scope)
    _,context,service=state
    bad=VlanMacGroup(A,(MacEntry(A,'100','Gi1','DYNAMIC','dynamic'),),200)
    with pytest.raises(ValueError,match='scope'):
        service.publish(Capture('bad',context.device_id,'mac_vlan',NOW,(bad,),scope='[100,null]',
            metadata={'table_total':1,'selection_total':1,'scoped_totals':[],'source':'show mac address-table'}))
