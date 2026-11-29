"""Predefined preparation/queue/recovery binds existing authority; no live device."""
import httpx
import pytest
from orbitflow.backend.configuration_operations import ConfigurationOperations
from orbitflow.backend.configuration_plans import ConfigurationPlans
from orbitflow.backend.runs import RunConflict
from orbitflow.backend.api import create_app
from orbitflow.backend.authorization import Administration
from test_backend_mac_jobs import environment
from test_backend_mac_projection import pipeline
from test_backend_events import run_scenario
from test_configuration_execution import make_plan


@pytest.fixture
def prepared(environment,tmp_path):
    db,_,_,admin,jobs,_=environment
    plans=ConfigurationPlans(db,tmp_path/'plans')
    _,request,plan=make_plan()
    saved=plans.create(admin,plan.content)
    plans.review(admin,saved['plan_id'],plan.digest,0,{request['row_id']:'Approve'})
    operations=ConfigurationOperations(db,jobs.workbook,plans_root=tmp_path/'plans',authority_root=tmp_path/'authority',run_root=tmp_path/'runs')
    return operations,plans,admin,saved['plan_id'],plan


def test_preparation_is_idempotent_audited_and_not_execution(environment,prepared):
    service,plans,admin,identity,plan=prepared
    op=service.prepare(admin,identity,plan.digest,1)
    assert op['state']=='awaiting_confirmation' and op['summary']['selected']
    assert 'reference' not in op and 'run_path' not in op
    assert service.prepare(admin,identity,plan.digest,1)['operation_id']==op['operation_id']
    with pytest.raises(RunConflict):service.confirm(admin,op['operation_id'],'0'*64,apply=True)
    with pytest.raises(ValueError):service.confirm(admin,op['operation_id'],op['summary_digest'])
    queued=service.confirm(admin,op['operation_id'],op['summary_digest'],apply=True)
    assert queued['state']=='queued' and environment[2]==[]
    assert service.cancel(admin,op['operation_id'])['state']=='cancelled'
    assert service.run_next(None) is None


def test_review_change_and_role_revocation_block_preparation(environment,prepared):
    service,plans,admin,identity,plan=prepared
    op=service.prepare(admin,identity,plan.digest,1)
    plans.review(admin,identity,plan.digest,1,{})
    with pytest.raises(RunConflict):service.confirm(admin,op['operation_id'],op['summary_digest'],apply=True)
    viewer=Administration(environment[0]).put_user(admin,'viewer','viewer',password='fixture-password')['user_id']
    with pytest.raises(PermissionError):service.get(viewer,op['operation_id'])


def test_interrupted_execution_becomes_unknown_and_cannot_replay(environment,prepared):
    service,_,admin,identity,plan=prepared
    op=service.prepare(admin,identity,plan.digest,1)
    service.confirm(admin,op['operation_id'],op['summary_digest'],apply=True)
    with environment[0].transaction() as c:c.exec_driver_sql("UPDATE configuration_operations SET state='running',started_at='fixture' WHERE operation_id=?",(op['operation_id'],))
    recovered=service.recover(admin,op['operation_id'])
    assert recovered['state']=='unknown' and recovered['requires_review']
    with pytest.raises(RunConflict):service.confirm(admin,op['operation_id'],op['summary_digest'],apply=True)
    assert service.run_next(None) is None and environment[2]==[]


def test_preparation_audit_failure_prevents_authority_creation(environment,prepared,monkeypatch):
    import orbitflow.backend.configuration_operations as module
    service,_,admin,identity,plan=prepared
    monkeypatch.setattr(module,'audit',lambda *a:(_ for _ in ()).throw(OSError('private diagnostic')))
    with pytest.raises(OSError):service.prepare(admin,identity,plan.digest,1)
    assert not service.authority_root.exists()


def test_http_preparation_confirm_csrf_and_cancel(environment):
    db,_,connections,admin,_,app=environment
    _,request,plan=make_plan()
    plans=ConfigurationPlans(db)
    saved=plans.create(admin,plan.content)
    plans.review(admin,saved['plan_id'],plan.digest,0,{request['row_id']:'Approve'})
    async def scenario():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as c:
            login=await c.post('/api/v1/auth/login',json={'username':'admin','password':'fixture-password'})
            headers={'X-CSRF-Token':login.json()['csrf_token']}
            route='/api/v1/configuration/plans/'+saved['plan_id']+'/preparations'
            body={'expected_digest':plan.digest,'expected_version':1}
            assert (await c.post(route,json=body)).status_code==403
            response=await c.post(route,json=body,headers=headers)
            assert response.status_code==200,response.text
            op=response.json()
            route='/api/v1/configuration/operations/'+op['operation_id']
            response=await c.post(route+'/confirm',headers=headers,json={'summary_digest':op['summary_digest'],'apply':True})
            assert response.status_code==202,response.text
            assert response.json()['state']=='queued'
            assert (await c.post(route+'/cancel',headers=headers)).json()['state']=='cancelled'
    run_scenario(scenario)
    assert connections==[]


def test_managed_execution_uses_original_safety_engine_and_preserves_results(environment,prepared,monkeypatch):
    from test_configuration_execution import fake_runtime,IP
    from orbitflow.backend.workbook import WorkbookTargets
    service,_,admin,identity,plan=prepared
    ctx,_,_=make_plan()
    saves=fake_runtime(monkeypatch,ctx,plan.to_dict()['observations'][IP])
    WorkbookTargets(environment[0],service.workbook).put(admin,IP,'fixture-user','fixture-password')
    op=service.prepare(admin,identity,plan.digest,1,{'connection_start_interval':0,'connection_retry_delay':0})
    service.confirm(admin,op['operation_id'],op['summary_digest'],apply=True)
    result=service.run_next(None)
    assert result['state']=='completed' and len(saves)==1
    outcomes=service.outcomes(admin,op['operation_id'])
    assert outcomes['total']==1 and outcomes['items'][0]['save_status']=='Saved'
    assert outcomes['items'][0]['rows'][0]['status']=='Verified'
    events=service.events(admin,op['operation_id'])
    assert [e['state'] for e in events]==['preparing','awaiting_confirmation','queued','running','completed']
    assert service.events(admin,op['operation_id'],events[-1]['event_id'])==[]
    with pytest.raises(RunConflict):service.confirm(admin,op['operation_id'],op['summary_digest'],apply=True)
    assert service.run_next(None) is None


def test_active_cancellation_stops_new_commands_without_replay(environment,prepared,monkeypatch):
    from test_configuration_execution import fake_runtime,IP,WorkerCLI
    from orbitflow.backend.workbook import WorkbookTargets
    service,_,admin,identity,plan=prepared
    ctx,_,_=make_plan()
    fake_runtime(monkeypatch,ctx,plan.to_dict()['observations'][IP])
    WorkbookTargets(environment[0],service.workbook).put(admin,IP,'fixture-user','fixture-password')
    op=service.prepare(admin,identity,plan.digest,1,{'connection_start_interval':0,'connection_retry_delay':0})
    original=WorkerCLI.run_command
    def cancelled(cli,command,**kwargs):
        result=original(cli,command,**kwargs)
        if command=='vlan 445':service.cancel(admin,op['operation_id'])
        return result
    monkeypatch.setattr(WorkerCLI,'run_command',cancelled)
    service.confirm(admin,op['operation_id'],op['summary_digest'],apply=True)
    assert service.run_next(None)['state']=='cancelled'
    assert 'name Customer' not in WorkerCLI.instances[0].sent
    assert WorkerCLI.instances[0].closed
    assert service.get(admin,op['operation_id'])['requires_review']
    assert service.run_next(None) is None


def test_lost_preparation_completion_recovers_without_executing(environment,prepared,monkeypatch):
    import orbitflow.backend.configuration_operations as module
    service,_,admin,identity,plan=prepared
    original=module.audit
    def lost(c,actor,action,*args):
        if action=='configuration_prepared':raise OSError('recording lost')
        return original(c,actor,action,*args)
    monkeypatch.setattr(module,'audit',lost)
    with pytest.raises(OSError):service.prepare(admin,identity,plan.digest,1)
    row=service.list(admin,identity)['items'][0]
    assert row['state']=='preparing'
    monkeypatch.setattr(module,'audit',original)
    recovered=service.recover(admin,row['operation_id'])
    assert recovered['state']=='awaiting_confirmation' and environment[2]==[]
    import os
    if os.name=='posix':assert service.authority_root.stat().st_mode&0o077==0


def test_restored_configuration_intent_cannot_automatically_run(environment,prepared,tmp_path):
    from orbitflow.backend.maintenance import backup,restore
    from orbitflow.backend.database import ApplicationDatabase
    service,_,admin,identity,plan=prepared
    op=service.prepare(admin,identity,plan.digest,1)
    service.confirm(admin,op['operation_id'],op['summary_digest'],apply=True)
    folder=backup(environment[0],tmp_path/'snapshots')
    recovered=ApplicationDatabase(restore(folder,tmp_path/'restored.db'))
    with recovered.engine.connect() as c:
        row=c.exec_driver_sql('SELECT state,started_at FROM configuration_operations WHERE operation_id=?',(op['operation_id'],)).one()
        assert row[0]=='unknown' and row[1] is not None
    assert service.get(admin,op['operation_id'])['state']=='queued'
    assert environment[2]==[]


def test_revoked_actor_never_starts_a_queued_configuration(environment,prepared):
    service,_,admin,identity,plan=prepared
    op=service.prepare(admin,identity,plan.digest,1)
    service.confirm(admin,op['operation_id'],op['summary_digest'],apply=True)
    with environment[0].transaction() as c:c.exec_driver_sql("UPDATE users SET role='viewer' WHERE user_id=?",(admin,))
    assert service.run_next(None)['state']=='unknown'
    assert service.run_next(None) is None and environment[2]==[]


def test_confirmation_actor_binding_and_cancellation_audit_identity(environment,prepared):
    service,_,admin,identity,plan=prepared
    op=service.prepare(admin,identity,plan.digest,1)
    other=Administration(environment[0]).put_user(admin,'other_admin','admin',password='fixture-password')['user_id']
    with pytest.raises(PermissionError):service.confirm(other,op['operation_id'],op['summary_digest'],apply=True)
    service.cancel(other,op['operation_id'])
    with environment[0].engine.connect() as c:
        actor=c.exec_driver_sql("SELECT actor_id FROM audit_events WHERE action='configuration_cancelled' AND resource_id=?",(op['operation_id'],)).scalar_one()
    assert actor==other


def test_single_managed_worker_alternates_confirmed_configuration_and_collections(environment):
    import sys
    if sys.platform!='linux':pytest.skip('Managed worker is Linux-only')
    from threading import Event
    from orbitflow.backend.worker import run_worker
    stop=Event()
    seen=[]
    class Reads:
        database=environment[0]
        def recover(self):pass
        def run_next(self,*args,**kwargs):
            seen.append('read')
            if len(seen)==4:stop.set()
            return {'state':'completed'}
    class Configurations:
        def recover(self):pass
        def run_next(self,*args):
            seen.append('configuration')
            return {'state':'completed'}
    run_worker(Reads(),None,stop=stop,readiness=lambda _:True,configuration_operations=Configurations())
    assert seen==['configuration','read','configuration','read']


def test_operation_sse_replays_terminal_events_with_validated_cursors(environment):
    from orbitflow.backend.configuration_plans import ConfigurationPlans
    db,_,_,admin,jobs,app=environment
    _,row,plan=make_plan()
    plans=ConfigurationPlans(db)
    saved=plans.create(admin,plan.content)
    plans.review(admin,saved['plan_id'],plan.digest,0,{row['row_id']:'Approve'})
    service=ConfigurationOperations(db,jobs.workbook)
    op=service.prepare(admin,saved['plan_id'],plan.digest,1)
    service.cancel(admin,op['operation_id'])
    async def scenario():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as c:
            await c.post('/api/v1/auth/login',json={'username':'admin','password':'fixture-password'})
            url='/api/v1/configuration/operations/'+op['operation_id']+'/stream'
            invalid=await c.get(url,headers={'Last-Event-ID':'-1'})
            assert invalid.status_code==422
            response=await c.get(url)
            assert response.status_code==200 and 'cancelled' in response.text
            ids=[int(line[4:]) for line in response.text.splitlines() if line.startswith('id: ')]
            assert len(ids)==3 and ids==sorted(set(ids))
            replay=await c.get(url,headers={'Last-Event-ID':str(ids[-1])})
            assert replay.status_code==200 and 'id: ' not in replay.text
    run_scenario(scenario)


def test_execution_source_is_audited_before_any_connection(environment,prepared,monkeypatch):
    from test_configuration_execution import fake_runtime,IP
    from orbitflow.backend.workbook import WorkbookTargets
    from orbitflow.configuration import execution
    service,_,admin,identity,plan=prepared
    ctx,_,_=make_plan()
    fake_runtime(monkeypatch,ctx,plan.to_dict()['observations'][IP])
    WorkbookTargets(environment[0],service.workbook).put(admin,IP,'fixture-user','fixture-password')
    op=service.prepare(admin,identity,plan.digest,1)
    original=execution.connect_device
    checked=[]
    def connect(*args,**kwargs):
        with environment[0].engine.connect() as c:
            path=c.exec_driver_sql('SELECT run_path FROM configuration_operations WHERE operation_id=?',(op['operation_id'],)).scalar_one()
            assert path
            assert c.exec_driver_sql("SELECT 1 FROM audit_events WHERE action='configuration_run_registered' AND resource_id=?",(op['operation_id'],)).first()
        checked.append(True)
        return original(*args,**kwargs)
    monkeypatch.setattr(execution,'connect_device',connect)
    service.confirm(admin,op['operation_id'],op['summary_digest'],apply=True)
    assert service.run_next(None)['state']=='completed' and checked==[True]
    assert service.get(admin,op['operation_id'])['run_id']


def test_missing_source_audit_never_connects(environment,prepared,monkeypatch):
    from test_configuration_execution import fake_runtime,IP,WorkerCLI
    from orbitflow.backend.workbook import WorkbookTargets
    service,_,admin,identity,plan=prepared
    ctx,_,_=make_plan()
    fake_runtime(monkeypatch,ctx,plan.to_dict()['observations'][IP])
    WorkbookTargets(environment[0],service.workbook).put(admin,IP,'fixture-user','fixture-password')
    op=service.prepare(admin,identity,plan.digest,1)
    monkeypatch.setattr(service,'_record_run',lambda *a:(_ for _ in ()).throw(OSError('audit unavailable')))
    service.confirm(admin,op['operation_id'],op['summary_digest'],apply=True)
    assert service.run_next(None)['state']=='unknown' and WorkerCLI.instances==[]


def test_no_executable_rows_finish_without_loading_target_credentials(environment,prepared,monkeypatch,tmp_path):
    from orbitflow.configuration.v2.planning import plan as build
    from orbitflow.configuration import execution
    service,plans,admin,_,_=prepared
    _,row,_=make_plan()
    empty=build([row])
    registered=plans.create(admin,empty.content)
    plans.review(admin,registered['plan_id'],empty.digest,0,{row['row_id']:'Approve'})
    op=service.prepare(admin,registered['plan_id'],empty.digest,1)
    assert op['summary']['selected']==[]
    service.workbook=tmp_path/'missing.xlsx'
    monkeypatch.setattr(execution,'connect_device',lambda *a,**k:pytest.fail('empty execution connected'))
    service.confirm(admin,op['operation_id'],op['summary_digest'],apply=True)
    assert service.run_next(None)['state']=='completed'
    assert service.outcomes(admin,op['operation_id'])['total']==0


def test_worker_stop_during_empty_queue_does_not_dispatch_next_queue(environment):
    import sys
    if sys.platform!='linux':pytest.skip('Managed worker is Linux-only')
    from threading import Event
    from orbitflow.backend.worker import run_worker
    stopped=Event()
    class Reads:
        database=environment[0]
        def recover(self):pass
        def run_next(self,*a,**kw):pytest.fail('shutdown dispatched another queue')
    class Configurations:
        def recover(self):pass
        def run_next(self,*a):stopped.set();return None
    run_worker(Reads(),None,stop=stopped,readiness=lambda _:True,configuration_operations=Configurations())
