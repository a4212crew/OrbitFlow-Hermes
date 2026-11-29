"""Policy/evidence publication, offline recovery and scoped HTTP jobs; no devices."""
from copy import deepcopy
from dataclasses import replace
from datetime import timedelta
import json
import httpx
import pytest
from orbitflow import vlan_compliance,mac_lookup
from orbitflow.backend.compliance_projection import ComplianceProjection,compliance_capture,replay_compliance_run
from orbitflow.backend.authorization import Administration
from orbitflow.backend.runs import RunRegistry
from orbitflow.inventory import SqliteInventoryStore
from orbitflow.compliance import evaluate_vlan_compliance
from test_backend_mac_jobs import environment
from test_backend_mac_projection import pipeline
from test_backend_events import run_scenario
from test_vlan_compliance import POLICY,POLICY_DATA,state
from test_inventory_refresh import CONFIG,NOW


def test_policy_versions_failure_staleness_empty_and_receipts(environment):
    db,_,_,admin,jobs,_=environment
    # Verified identity created through the existing collection producer.
    mac_lookup.run_lookup([dict(management_ip='192.0.2.1',username='fixture-user',password='fixture-password')],CONFIG,inventory_path=db.path,export=False)
    ctx=SqliteInventoryStore(db).contexts()[0]
    findings=evaluate_vlan_compliance(ctx,[],state(),POLICY)
    item=compliance_capture(ctx,POLICY,findings,NOW)
    service=ComplianceProjection(db)
    assert service.publish('new',1,item)=='published'
    assert service.publish('new',1,item)=='published'
    assert service.publish('old',1,dict(item,observed_at=(NOW-timedelta(days=1)).isoformat()))=='superseded'
    assert service.publish('failed',1,dict(item,observed_at=(NOW+timedelta(days=1)).isoformat(),success=False))=='failed'
    saved=service.saved(ctx.device_id,POLICY.policy_id,item['policy_digest'])
    assert saved['assessment']['source_run_id']=='new' and saved['latest_attempt']['status']=='failed'
    changed=replace(POLICY,required_vlans=(200,))
    other=compliance_capture(ctx,changed,[],NOW)
    assert other['policy_digest']!=item['policy_digest']
    service.publish('different-version',1,other)
    assert service.saved(ctx.device_id,POLICY.policy_id,item['policy_digest'])['assessment']['findings']
    empty=dict(item,findings=[],observed_at=(NOW+timedelta(days=2)).isoformat())
    service.publish('empty',1,empty)
    assert service.saved(ctx.device_id,POLICY.policy_id,item['policy_digest'])['assessment']['findings']==[]
    assert service.history(ctx.device_id,limit=2)['total']==5


def test_compliance_http_jobs_saved_scopes_replay_and_cancellation(environment,monkeypatch,tmp_path):
    db,_,connections,admin,jobs,app=environment
    monkeypatch.setattr(vlan_compliance,'connect_device',mac_lookup.connect_device)
    monkeypatch.setattr(vlan_compliance.InterfaceService,'collect',lambda *a,**kw:[])
    monkeypatch.setattr(vlan_compliance.VlanService,'collect',lambda *a,**kw:state())
    errors=[]
    original=vlan_compliance.collect_compliance
    def capture_error(*args,**kwargs):
        try:return original(*args,**kwargs)
        except Exception as exc:
            errors.append(exc);raise
    monkeypatch.setattr(vlan_compliance,'collect_compliance',capture_error)
    # Use no Excel adapter on HTTP path.
    import orbitflow.compliance_report as report
    monkeypatch.setattr(report,'export_compliance_spool',lambda *a,**kw:pytest.fail('HTTP exported Excel'))
    async def scenario():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as c:
            login=await c.post('/api/v1/auth/login',json=dict(username='admin',password='fixture-password'))
            headers={'X-CSRF-Token':login.json()['csrf_token'],'Idempotency-Key':'compliance-one'}
            url='/api/v1/compliance-collection-jobs'
            body=dict(management_ips=['192.0.2.1'],policy=POLICY_DATA)
            assert (await c.post(url,json=body)).status_code==403
            response=await c.post(url,json=body,headers=headers)
            assert response.status_code==202,response.text
            queued=response.json()
            assert connections==[]
            result=jobs.run_next(CONFIG,authorize_actor=True)
            if errors:raise errors[0]
            assert result['state']=='completed',result
            assert result['projection_state']=='complete'
            assert (await c.get(url+'/'+queued['job_id'])).status_code==200
            assert (await c.get('/api/v1/core-collection-jobs/'+queued['job_id'])).status_code==404
            assert (await c.post(url,json=body,headers=headers)).json()['job_id']==queued['job_id']
            ctx=SqliteInventoryStore(db).contexts()[0]
            route=f'/api/v1/devices/{ctx.device_id}/compliance'
            saved=await c.get(route,params=dict(policy_id=POLICY.policy_id,policy_digest=result['policy_digest']))
            assert saved.status_code==200,saved.text
            assert saved.json()['data_available']
            assert 'evidence' not in saved.json()['assessment']['findings'][0]
            assert (await c.get(route+'/history')).json()['total']==1
            unknown=await c.get(route,params=dict(policy_id=POLICY.policy_id,policy_digest='0'*64))
            assert unknown.json()['data_available'] is False
            source=next(row for row in RunRegistry(db,(jobs.run_root,)).list_for(admin)['items'] if row['source_job_id']==queued['job_id'])
            assert RunRegistry(db,(jobs.run_root,)).replay(admin,source['run_id'])['processed']==1
            count=len(connections)
            assert count==1
            bad=deepcopy(POLICY_DATA);bad['policy_id']='password=private-input'
            assert (await c.post(url,json=dict(body,policy=bad),headers=headers)).status_code==422
            assert len(connections)==count
            cancel=jobs.submit(admin,['192.0.2.1'],compliance_options=POLICY_DATA)
            assert jobs.cancel(admin,cancel)['state']=='cancelled'
            assert jobs.run_next(CONFIG) is None
            viewer=Administration(db).put_user(admin,'viewer','viewer',password='fixture-password')['user_id']
            await c.post('/api/v1/auth/logout',headers=headers)
            await c.post('/api/v1/auth/login',json=dict(username='viewer',password='fixture-password'))
            assert (await c.get(route+'/history')).status_code==403
    run_scenario(scenario)


def test_compliance_unable_to_assess_and_incomplete_never_become_pass(environment):
    db,_,_,admin,jobs,_=environment
    mac_lookup.run_lookup([dict(management_ip='192.0.2.1',username='fixture-user',password='fixture-password')],CONFIG,inventory_path=db.path,export=False)
    ctx=SqliteInventoryStore(db).contexts()[0]
    findings=evaluate_vlan_compliance(ctx,None,None,POLICY)
    assert {finding['status'] for finding in findings}=={'unable_to_assess'}
    item=compliance_capture(ctx,POLICY,findings,NOW)
    service=ComplianceProjection(db)
    assert service.publish('unable',1,item)=='published'
    assert all(f['status']=='unable_to_assess' for f in service.saved(ctx.device_id,POLICY.policy_id,item['policy_digest'])['assessment']['findings'])
    assert service.publish('incomplete',1,dict(item,complete_for_scope=False,observed_at=(NOW+timedelta(days=1)).isoformat()))=='incomplete'
    assert service.saved(ctx.device_id,POLICY.policy_id,item['policy_digest'])['assessment']['source_run_id']=='unable'
    with pytest.raises(ValueError):service.publish('bad',1,dict(item,findings=[dict(item['findings'][0],observed='private configuration')]))
