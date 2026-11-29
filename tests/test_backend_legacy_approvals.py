"""Signed v1 approvals preserve original authority; synthetic offline identities."""
from datetime import datetime,timedelta,timezone
from uuid import uuid4
import sqlite3
import pytest
from orbitflow.backend.legacy_approvals import LegacyApprovals
from orbitflow.backend.runs import RunUnavailable,RunConflict
from orbitflow.backend.authorization import Administration
from orbitflow.configuration import PlanError
from orbitflow.inventory import SqliteInventoryStore
from test_backend_mac_jobs import environment
from test_backend_mac_projection import pipeline
from test_configuration_plans import context,request_data


@pytest.fixture
def legacy(environment,context,request_data,tmp_path):
    db,_,_,admin,_,_=environment
    SqliteInventoryStore(db,id_factory=lambda:'switch-1').reconcile(context)
    service=LegacyApprovals(db,tmp_path/'legacy-plans',tmp_path/'authority')
    return service,admin,service.create(admin,request_data)


def test_signed_decision_idempotency_actor_expiry_and_tamper(legacy):
    service,admin,plan=legacy
    identity=plan['plan_id'];operation=str(uuid4());expiry=(datetime.now(timezone.utc)+timedelta(hours=1)).isoformat()
    with pytest.raises(RunUnavailable):service.verify(admin,identity)
    assert not service.authority.exists()
    result=service.decide(admin,identity,operation,plan['digest'],'approved',expiry)
    assert result['state']=='completed'
    assert service.verify(admin,identity)['actor']==admin
    assert service.decide(admin,identity,operation,plan['digest'],'approved',expiry)==result
    assert len(service.history(admin,identity)['items'])==1
    with pytest.raises(RunConflict):service.decide(admin,identity,operation,plan['digest'],'rejected')
    service.decide(admin,identity,str(uuid4()),plan['digest'],'rejected')
    with pytest.raises(PlanError):service.verify(admin,identity)
    with sqlite3.connect(service.authority/'approvals.sqlite3') as c:c.execute("UPDATE decisions SET signature='tampered' WHERE sequence=1")
    with pytest.raises(PlanError):service.history(admin,identity)


def test_lost_completion_recovers_without_duplicate_signatures(legacy,monkeypatch):
    import orbitflow.backend.legacy_approvals as module
    service,admin,plan=legacy
    operation=str(uuid4());expiry=(datetime.now(timezone.utc)+timedelta(hours=1)).isoformat()
    original=module.audit
    def audit(c,actor,action,*args):
        if action=='legacy_approval_completed':raise OSError('synthetic private failure')
        return original(c,actor,action,*args)
    monkeypatch.setattr(module,'audit',audit)
    with pytest.raises(OSError):service.decide(admin,plan['plan_id'],operation,plan['digest'],'approved',expiry)
    assert len(service.history(admin,plan['plan_id'])['items'])==1
    monkeypatch.setattr(module,'audit',original)
    service.decide(admin,plan['plan_id'],operation,plan['digest'],'approved',expiry)
    assert len(service.history(admin,plan['plan_id'])['items'])==1
    (service.authority/'approval.key').unlink()
    with pytest.raises(RunUnavailable):service.decide(admin,plan['plan_id'],operation,plan['digest'],'approved',expiry)
    assert not (service.authority/'approval.key').exists()


def test_denied_actor_digest_and_intent_audit_never_sign(legacy,environment,monkeypatch):
    import orbitflow.backend.legacy_approvals as module
    service,admin,plan=legacy
    viewer=Administration(environment[0]).put_user(admin,'viewer','viewer',password='fixture-password')['user_id']
    with pytest.raises(PermissionError):service.history(viewer,plan['plan_id'])
    with pytest.raises(RunConflict):service.decide(admin,plan['plan_id'],str(uuid4()),'0'*64,'rejected')
    monkeypatch.setattr(module,'audit',lambda *args:(_ for _ in ()).throw(OSError('private diagnostic')))
    with pytest.raises(OSError):service.decide(admin,plan['plan_id'],str(uuid4()),plan['digest'],'rejected')
    assert not service.authority.exists()


def test_legacy_http_auth_csrf_binding_and_offline_contract(legacy,environment,request_data,tmp_path,monkeypatch):
    import httpx
    from test_backend_events import run_scenario
    monkeypatch.chdir(tmp_path)
    service,admin,_=legacy
    db,_,connections,_,_,app=environment
    async def scenario():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as c:
            url='/api/v1/configuration/legacy/plans'
            assert (await c.post(url,json={'request':request_data})).status_code==401
            login=await c.post('/api/v1/auth/login',json=dict(username='admin',password='fixture-password'))
            headers={'X-CSRF-Token':login.json()['csrf_token']}
            assert (await c.post(url,json={'request':request_data})).status_code==403
            saved=await c.post(url,json={'request':request_data},headers=headers)
            assert saved.status_code==200,saved.text
            plan=saved.json();route=url+'/'+plan['plan_id']
            body=dict(operation_id=str(uuid4()),expected_digest=plan['digest'],decision='approved',expires_at=(datetime.now(timezone.utc)+timedelta(hours=1)).isoformat())
            assert (await c.post(route+'/decisions',json=dict(body,actor='impersonated'),headers=headers)).status_code==422
            decided=await c.post(route+'/decisions',json=body,headers=headers)
            assert decided.status_code==200,decided.text
            assert (await c.post(route+'/decisions',json=body,headers=headers)).json()==decided.json()
            verified=await c.get(route+'/approval')
            assert verified.status_code==200 and verified.json()['actor']==admin
            assert verified.json()['execution_authorized'] is False
            assert len((await c.get(route+'/decisions')).json()['items'])==1
            assert (await c.post(route+'/decisions',json=dict(body,decision='rejected',expires_at=None),headers=headers)).status_code==409
    run_scenario(scenario)
    assert connections==[]


def test_existing_expired_authority_and_missing_history_fail_closed(legacy):
    service,admin,plan=legacy
    expiry=(datetime.now(timezone.utc)+timedelta(hours=1)).isoformat()
    operation=str(uuid4())
    service.decide(admin,plan['plan_id'],operation,plan['digest'],'approved',expiry)
    _,original=service._plan(admin,plan['plan_id'])
    with pytest.raises(PlanError):service._existing().verify(original,now=datetime.now(timezone.utc)+timedelta(hours=2))
    (service.authority/'approvals.sqlite3').unlink()
    with pytest.raises(RunUnavailable):service.decide(admin,plan['plan_id'],operation,plan['digest'],'approved',expiry)
    assert not (service.authority/'approvals.sqlite3').exists()


def test_protected_execution_size_does_not_grant_cleanup_authority(environment,tmp_path):
    from orbitflow.backend.runs import RunRegistry
    from orbitflow.backend.run_cleanup import CleanupService
    from orbitflow.result_spool import ResultSpool
    db,_,_,admin,_,_=environment
    spool=ResultSpool.create(tmp_path/'owned-runs','configuration_execution',0)
    with spool.collection():pass
    (spool.path/'summary.json').write_text('{"status":"retained"}')
    (spool.path/'backups').mkdir();(spool.path/'backups'/'protected.txt').write_text('protected capture')
    registry=RunRegistry(db,(tmp_path/'owned-runs',))
    with db.transaction() as c:
        row=c.exec_driver_sql('SELECT run_id FROM retained_runs WHERE path=?',(str(spool.path),)).first()
        identity=row[0] if row else registry.register_cli(c,spool)
    public=registry.get(identity)
    assert public['availability']=='available' and public['size_bytes']>0
    assert CleanupService(registry).preview(admin,[identity])['items'][0]['reason']=='protected'
