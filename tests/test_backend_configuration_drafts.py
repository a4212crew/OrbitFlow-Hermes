"""Versioned structured input and exact retained-observation planning, offline."""
from datetime import datetime,timezone
import httpx
import pytest
from orbitflow.backend.configuration_drafts import ConfigurationDrafts
from orbitflow.backend.runs import RunRegistry,RunConflict
from orbitflow.configuration.v2.observation import request_digest
from orbitflow.result_spool import ResultSpool
from orbitflow.execution import DeviceOutcome
from orbitflow.run_catalog import catalog_scope
from test_backend_mac_jobs import environment
from test_backend_mac_projection import pipeline
from test_configuration_execution import make_plan,IP
from test_backend_events import run_scenario


def test_draft_versions_are_immutable_and_use_existing_validation(environment,tmp_path):
    db,_,connections,admin,_,_=environment
    service=ConfigurationDrafts(db,root=tmp_path/'drafts',plans_root=tmp_path/'plans')
    _,request,plan=make_plan()
    first=service.create(admin,[request])
    changed=dict(request,inputs={**request['inputs'],'name':'NewName'},source_inputs={**request['source_inputs'],'name':'NewName'})
    second=service.update(admin,first['draft_id'],1,[changed])
    assert second['version']==2 and second['request_digest']!=first['request_digest']
    assert service.get(admin,first['draft_id'],1)['requests']==first['requests']
    with pytest.raises(RunConflict):service.update(admin,first['draft_id'],1,[request])
    built=service.build(admin,first['draft_id'],1)
    assert built['execution_authorized'] is False and connections==[]


def test_bound_evidence_build_matches_input_and_blocks_cross_draft_evidence(environment,tmp_path):
    db,_,connections,admin,_,_=environment
    root=tmp_path/'runs'
    service=ConfigurationDrafts(db,root=tmp_path/'drafts',plans_root=tmp_path/'plans',run_roots=(root,))
    _,request,plan=make_plan()
    saved=service.create(admin,[request])
    _,requests=service._load(admin,saved['draft_id'])
    with catalog_scope(db):
        spool=ResultSpool.create(root,'configuration_observation_v2',1)
        spool.bind(dict(request_digest=request_digest(requests),workbook_digest=None))
        with spool.collection():spool.append(DeviceOutcome(1),target=IP,payload=plan.to_dict()['observations'][IP])
    run_id=RunRegistry(db,(root,)).list()['items'][0]['run_id']
    result=service.build(admin,saved['draft_id'],1,run_id)
    assert result['source_run_id']==run_id and result['execution_authorized'] is False
    changed=dict(request,inputs={**request['inputs'],'name':'Other'},source_inputs={**request['source_inputs'],'name':'Other'})
    service.update(admin,saved['draft_id'],1,[changed])
    with pytest.raises(ValueError):service.build(admin,saved['draft_id'],2,run_id)
    assert connections==[]


def test_draft_http_closed_input_and_version_semantics(environment):
    _,_,connections,_,_,app=environment
    _,request,plan=make_plan()
    async def scenario():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as c:
            login=await c.post('/api/v1/auth/login',json={'username':'admin','password':'fixture-password'})
            headers={'X-CSRF-Token':login.json()['csrf_token']}
            response=await c.post('/api/v1/configuration/drafts',headers=headers,json={'requests':[request]})
            assert response.status_code==200,response.text
            identity=response.json()['draft_id']
            response=await c.post('/api/v1/configuration/drafts/'+identity+'/plans',headers=headers,json={'expected_version':1})
            assert response.status_code==200,response.text
            assert response.json()['execution_authorized'] is False
            catalogue=await c.get('/api/v1/configuration/templates')
            assert catalogue.status_code==200 and catalogue.json()['items']
            response=await c.post('/api/v1/configuration/drafts',headers=headers,json={'requests':[{**request,'inputs':{**request['inputs'],'password':'unsafe-value'}}]})
            assert response.status_code==422 and 'unsafe-value' not in response.text
    run_scenario(scenario)
    assert connections==[]
