"""Protected manual HTTP lifecycle uses the actual sender with synthetic sessions."""
import json
import sys
import httpx
import pytest
from orbitflow.backend.manual_operations import ManualOperations
from orbitflow.backend.api import create_app
from orbitflow.backend.runs import RunConflict
from orbitflow.backend.authorization import Administration
from orbitflow.environment import save_profile, PATHS
from test_backend_mac_jobs import environment
from test_backend_mac_projection import pipeline
from test_manual_configuration import fake, auth
from test_backend_events import run_scenario

PASSWORD = 'test authorization password'
INPUT = [dict(source_row=2, management_ip='192.0.2.1', commands='interface Gi1\n description Customer\n exit')]


@pytest.fixture
def manual_service(environment, fake, auth, tmp_path):
    db,_,_,admin,jobs,_ = environment
    profile = tmp_path/'profile.toml'
    save_profile(dict(auth,teleport=dict(proxy='example.test',cluster='example.test',bastion_host='jump.test',bastion_user='operator'),
        execution=dict(connection_start_interval=0,connection_retry_delay=0),paths=PATHS),profile)
    service=ManualOperations(db,jobs.workbook,profile_path=profile,transport_config=object(),readiness=lambda _:True,
        run_root=tmp_path/'runs',reports_root=tmp_path/'reports',backups_root=tmp_path/'backups')
    return service,admin


def test_manual_preparation_is_secret_free_and_denials_do_not_execute(manual_service,fake,environment):
    service,admin=manual_service
    with pytest.raises(PermissionError):service.prepare(admin,INPUT,'wrong')
    op=service.prepare(admin,INPUT,PASSWORD)
    assert op['state']=='awaiting_confirmation' and fake[0]==[]
    assert op['summary']['commands']==3 and 'password' not in json.dumps(op)
    changed=[dict(INPUT[0],commands='hostname Another')]
    with pytest.raises(RunConflict):service.confirm(admin,op['operation_id'],changed,PASSWORD,op['summary_digest'],apply=True)
    with pytest.raises(PermissionError):service.confirm(admin,op['operation_id'],INPUT,'wrong',op['summary_digest'],apply=True)
    other=Administration(environment[0]).put_user(admin,'other','admin',password='fixture-password')['user_id']
    with pytest.raises(PermissionError):service.confirm(other,op['operation_id'],INPUT,PASSWORD,op['summary_digest'],apply=True)
    assert service.cancel(other,op['operation_id'])['state']=='cancelled'
    with pytest.raises(RunConflict):service.confirm(admin,op['operation_id'],INPUT,PASSWORD,op['summary_digest'],apply=True)
    assert fake[0]==[]


@pytest.mark.skipif(sys.platform!='linux',reason='Manual execution uses Linux managed worker ownership')
def test_manual_confirm_actual_executor_no_excel_and_no_replay(manual_service,fake,environment):
    service,admin=manual_service
    op=service.prepare(admin,INPUT,PASSWORD)
    result=service.confirm(admin,op['operation_id'],INPUT,PASSWORD,op['summary_digest'],apply=True)
    assert result['state']=='completed' and result['run_id'],result
    assert service.outcomes(admin,op['operation_id'])['items'][0]['save']=='Saved'
    assert service.outcomes(admin,op['operation_id'])['items'][0]['status']=='Completed'
    assert len([c for c in fake[0] if c[0]=='save'])==1
    assert len([c for c in fake[0] if c[0]=='connect'])==1
    assert not list(service.reports_root.rglob('*.xlsx'))
    assert [e['state'] for e in service.events(admin,op['operation_id'])]==['awaiting_confirmation','running','completed']
    with pytest.raises(RunConflict):service.confirm(admin,op['operation_id'],INPUT,PASSWORD,op['summary_digest'],apply=True)
    with environment[0].engine.connect() as c:
        stored=str(c.exec_driver_sql('SELECT * FROM manual_operations').all())
        audit=str(c.exec_driver_sql('SELECT * FROM audit_events').all())
    assert PASSWORD not in stored+audit and INPUT[0]['commands'] not in stored+audit


def test_manual_restart_becomes_unknown_and_lock_prevents_false_recovery(manual_service,environment,fake):
    service,admin=manual_service
    op=service.prepare(admin,INPUT,PASSWORD)
    identity=op['operation_id']
    with environment[0].transaction() as c:c.exec_driver_sql("UPDATE manual_operations SET state='running' WHERE operation_id=?",(identity,))
    with environment[0].engine.connect() as c:
        audit_before = c.exec_driver_sql('SELECT count(*) FROM audit_events').scalar_one()
    events_before = service.events(admin,identity)
    with service._lease(identity):
        with pytest.raises(BlockingIOError):service.recover(admin,identity)
        assert service.get(admin,identity)['state'] == 'running'
        assert service.events(admin,identity) == events_before
        with environment[0].engine.connect() as c:
            assert c.exec_driver_sql('SELECT count(*) FROM audit_events').scalar_one() == audit_before
    service.recover_interrupted()
    assert service.get(admin,identity)['state']=='unknown'
    assert service.recover(admin,identity)['state']=='unknown'
    assert [e['state'] for e in service.events(admin,identity)].count('unknown') == 1
    assert fake[0] == []
    with pytest.raises(RunConflict):service.confirm(admin,identity,INPUT,PASSWORD,op['summary_digest'],apply=True)


@pytest.mark.skipif(sys.platform!='linux',reason='Manual execution uses Linux managed worker ownership')
def test_manual_cancel_during_command_prevents_next_command_and_save(manual_service,fake,monkeypatch):
    from orbitflow.configuration import manual
    service,admin=manual_service
    op=service.prepare(admin,INPUT,PASSWORD)
    original=manual.DeviceCLI.capture_literal
    def capture(cli,*args,**kwargs):
        original(cli,*args,**kwargs)
        service.cancel(admin,op['operation_id'])
    monkeypatch.setattr(manual.DeviceCLI,'capture_literal',capture)
    result=service.confirm(admin,op['operation_id'],INPUT,PASSWORD,op['summary_digest'],apply=True)
    assert result['state']=='cancelled' and result['requires_review']
    assert len([c for c in fake[0] if c[0]=='command'])==1
    assert not [c for c in fake[0] if c[0]=='save']


@pytest.mark.skipif(sys.platform!='linux',reason='Managed worker exclusion integration requires Linux')
def test_manual_managed_worker_conflict_leaves_intent_unconsumed(manual_service,environment):
    from orbitflow.backend.worker import worker_ownership
    service,admin=manual_service
    op=service.prepare(admin,INPUT,PASSWORD)
    with worker_ownership(environment[0]):
        with pytest.raises(RunConflict):service.confirm(admin,op['operation_id'],INPUT,PASSWORD,op['summary_digest'],apply=True)
    assert service.get(admin,op['operation_id'])['state']=='awaiting_confirmation'


def test_manual_http_csrf_and_validation_are_sanitized(manual_service,environment,tmp_path):
    service,admin=manual_service
    app=create_app(environment[0],workbook=service.workbook,secure_cookies=False,log_root=tmp_path/'logs',manual_profile=service.profile_path)
    async def scenario():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as c:
            login=await c.post('/api/v1/auth/login',json=dict(username='admin',password='fixture-password'))
            headers={'X-CSRF-Token':login.json()['csrf_token']}
            body=dict(rows=INPUT,password=PASSWORD)
            url='/api/v1/configuration/manual/preparations'
            assert (await c.post(url,json=body)).status_code==403
            assert (await c.post(url,json=dict(body,password='wrong'),headers=headers)).status_code==403
            result=await c.post(url,json=body,headers=headers)
            assert result.status_code==200,result.text
            op=result.json()
            assert PASSWORD not in result.text and INPUT[0]['commands'] not in result.text
            invalid=await c.post(url,json=dict(body,rows=[dict(INPUT[0],extra='private')]),headers=headers)
            assert invalid.status_code==422 and 'private' not in invalid.text
            assert (await c.post('/api/v1/configuration/manual/operations/'+op['operation_id']+'/cancel',headers=headers)).json()['state']=='cancelled'
            stream_url='/api/v1/configuration/manual/operations/'+op['operation_id']+'/stream'
            streamed=await c.get(stream_url)
            assert streamed.status_code==200 and 'cancelled' in streamed.text
            assert (await c.get(stream_url,headers={'Last-Event-ID':'-1'})).status_code==422
    run_scenario(scenario)
    assert PASSWORD not in ''.join(p.read_text(errors='replace') for p in (tmp_path/'logs').rglob('*.log'))


def test_manual_password_throttle_and_denial_audit(manual_service,environment,monkeypatch):
    import orbitflow.backend.manual_operations as module
    service,admin=manual_service
    calls=[]
    original=module.authorize
    def checked(*args):
        calls.append(1)
        return original(*args)
    monkeypatch.setattr(module,'authorize',checked)
    for _ in range(6):
        with pytest.raises(PermissionError):service.prepare(admin,INPUT,'wrong')
    assert len(calls)==5
    with environment[0].engine.connect() as c:
        assert c.exec_driver_sql("SELECT count(*) FROM audit_events WHERE action='manual_authorization_denied'").scalar_one()==5
        assert c.exec_driver_sql("SELECT count(*) FROM audit_events WHERE action='manual_authorization_throttled'").scalar_one()==1


@pytest.mark.skipif(sys.platform!='linux',reason='Manual execution uses Linux managed worker ownership')
def test_manual_protected_explicit_export_preserves_original_source(manual_service,fake,environment,tmp_path):
    from orbitflow.backend.run_exports import ExportService
    from orbitflow.backend.runs import RunRegistry
    service,admin=manual_service
    op=service.prepare(admin,INPUT,PASSWORD)
    result=service.confirm(admin,op['operation_id'],INPUT,PASSWORD,op['summary_digest'],apply=True)
    registry=RunRegistry(environment[0],(service.run_root,))
    exports=ExportService(registry,tmp_path/'retained-exports')
    exported=exports.create(admin,result['run_id'])
    assert exported['state']=='ready' and registry.get(result['run_id'])['protected']
    assert len([call for call in fake[0] if call[0]=='connect'])==1
