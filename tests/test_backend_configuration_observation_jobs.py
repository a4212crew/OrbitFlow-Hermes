"""Draft -> durable observation -> bound plan, using synthetic collector services."""
from contextlib import contextmanager
from types import SimpleNamespace
import httpx
import pytest
from orbitflow.backend.configuration_observation_jobs import ConfigurationObservationJobs
from orbitflow.backend.configuration_drafts import ConfigurationDrafts
from orbitflow.backend.workbook import WorkbookTargets
from orbitflow.backend.runs import RunConflict
from orbitflow.config import ExecutionConfig
from test_backend_mac_jobs import environment
from test_backend_mac_projection import pipeline
from test_configuration_execution import make_plan,IP,WorkerCLI
from test_backend_events import run_scenario


@pytest.fixture
def observation(environment,monkeypatch):
    from orbitflow.configuration.v2 import observation as module
    db,_,_,admin,jobs,_=environment
    ctx,row,plan=make_plan()
    WorkbookTargets(db,jobs.workbook).put(admin,IP,'fixture-user','fixture-password')
    drafts=ConfigurationDrafts(db)
    draft=drafts.create(admin,[row])
    connections=[]
    @contextmanager
    def connect(ip,*args,**kwargs):
        connections.append(ip)
        yield SimpleNamespace(platform=ctx.platform)
    monkeypatch.setattr(module,'connect_device',connect)
    monkeypatch.setattr(module,'DeviceCLI',WorkerCLI)
    monkeypatch.setattr(module,'DeviceInventoryResolver',lambda *a,**kw:SimpleNamespace(resolve=lambda *a,**kw:ctx))
    monkeypatch.setattr(module,'InterfaceService',lambda *a,**kw:SimpleNamespace(collect=lambda *a,**kw:[]))
    monkeypatch.setattr(module,'VlanService',lambda *a,**kw:SimpleNamespace(collect=lambda *a,**kw:None,lookup=lambda *a,**kw:dict(status='present',name='Customer',operational_status='active')))
    monkeypatch.setattr(module,'snapshot',lambda *a,**kw:plan.to_dict()['observations'][IP])
    service=ConfigurationObservationJobs(db,jobs.workbook)
    return service,drafts,draft,admin,connections


def test_observation_retains_bound_source_and_builds_plan_without_recollection(observation):
    service,drafts,draft,admin,connections=observation
    queued=service.submit(admin,draft['draft_id'],1,'stable-key')
    assert queued['state']=='queued' and not connections
    assert service.submit(admin,draft['draft_id'],1,'stable-key')['job_id']==queued['job_id']
    result=service.run_next(None,ExecutionConfig(1,0,0))
    assert result['state']=='completed'
    status=service.get(admin,queued['job_id'])
    assert status['completed']==1 and status['collection_complete'] and status['run_id']
    planned=drafts.build(admin,draft['draft_id'],1,status['run_id'])
    assert planned['source_run_id']==status['run_id'] and connections==[IP]
    assert service.events(admin,queued['job_id'])[-1]['state']=='completed'
    assert service.run_next(None) is None


def test_observation_key_conflicts_cancellation_and_recovery(observation):
    service,drafts,draft,admin,connections=observation
    first=service.submit(admin,draft['draft_id'],1,'stable-key')
    drafts.update(admin,draft['draft_id'],1,draft['requests'])
    with pytest.raises(RunConflict):service.submit(admin,draft['draft_id'],2,'stable-key')
    assert service.cancel(admin,first['job_id'])['state']=='cancelled'
    assert service.run_next(None) is None
    second=service.submit(admin,draft['draft_id'],2)
    with service.database.transaction() as c:c.exec_driver_sql("UPDATE configuration_observation_jobs SET state='running' WHERE job_id=?",(second['job_id'],))
    service.recover()
    assert service.get(admin,second['job_id'])['state']=='interrupted' and not connections


def test_observation_http_accepts_once_and_replays_terminal_sse(environment,observation):
    service,drafts,draft,admin,connections=observation
    app=environment[-1]
    async def scenario():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as c:
            login=await c.post('/api/v1/auth/login',json={'username':'admin','password':'fixture-password'})
            headers={'X-CSRF-Token':login.json()['csrf_token'],'Idempotency-Key':'once'}
            url='/api/v1/configuration/drafts/'+draft['draft_id']+'/observation-jobs'
            assert (await c.post(url,json={'expected_version':1})).status_code==403
            accepted=await c.post(url,json={'expected_version':1},headers=headers)
            assert accepted.status_code==202,accepted.text
            identity=accepted.json()['job_id']
            assert (await c.post(url,json={'expected_version':1},headers=headers)).json()['job_id']==identity
            await c.post('/api/v1/configuration/observation-jobs/'+identity+'/cancel',headers=headers)
            streamed=await c.get('/api/v1/configuration/observation-jobs/'+identity+'/events')
            assert streamed.status_code==200 and 'cancelled' in streamed.text
    run_scenario(scenario)
    assert not connections


def test_observation_queue_budget_includes_existing_collection_jobs(environment,observation):
    service,_,draft,admin,_=observation
    jobs=environment[4]
    for _ in range(100):jobs.submit(admin,['192.0.2.1'])
    with pytest.raises(RunConflict):service.submit(admin,draft['draft_id'],1)
    with service.database.engine.connect() as c:
        assert c.exec_driver_sql('SELECT count(*) FROM configuration_observation_jobs').scalar_one()==0


def test_observation_running_cancellation_drains_source_and_never_repeats(observation,monkeypatch):
    from orbitflow.configuration.v2 import observation as module
    service,_,draft,admin,connections=observation
    job=service.submit(admin,draft['draft_id'],1)
    original=module.snapshot
    def snapshot(*args,**kwargs):
        service.cancel(admin,job['job_id'])
        return original(*args,**kwargs)
    monkeypatch.setattr(module,'snapshot',snapshot)
    assert service.run_next(None,ExecutionConfig(1,0,0))['state']=='cancelled'
    saved=service.get(admin,job['job_id'])
    assert saved['completed']==1 and saved['collection_complete'] is False
    assert service.run_next(None) is None and connections==[IP]


def test_early_empty_development_schema_upgrades_without_resetting_drafts(observation):
    service,_,draft,admin,_=observation
    with service.database.transaction() as c:
        for name in ['created','state','outcome']:c.exec_driver_sql('DROP TRIGGER configuration_observation_event_'+name)
        c.exec_driver_sql('DROP TABLE configuration_observation_events')
        c.exec_driver_sql('ALTER TABLE configuration_observation_jobs DROP COLUMN requested')
        for later in ('protected_artifacts','protected_artifact_roots','configuration_backup_attempts','legacy_approval_operations','legacy_configuration_plans','manual_operation_events','manual_operations','compliance_assessments','configuration_backups'):c.exec_driver_sql('DROP TABLE '+later)
        from test_unms_sync import remove_empty_unms_tables_for_historical_fixture
        remove_empty_unms_tables_for_historical_fixture(c)
        c.exec_driver_sql("UPDATE alembic_version SET version_num='0018_configuration_observation_jobs'")
    service.database.initialize()
    job=service.submit(admin,draft['draft_id'],1)
    assert job['requested']==1
    assert service.cancel(admin,job['job_id'])['state']=='cancelled'
    assert service.events(admin,job['job_id'])[-1]['state']=='cancelled'
    with service.database.engine.connect() as c:assert c.exec_driver_sql('PRAGMA foreign_key_check').all()==[]


def test_forward_normalization_preserves_durable_receipts_and_events(observation):
    service,_,draft,admin,_=observation
    accepted=service.submit(admin,draft['draft_id'],1,'preserve')
    before=service.get(admin,accepted['job_id'])
    events=service.events(admin,accepted['job_id'])
    with service.database.transaction() as c:
        for later in ('protected_artifacts','protected_artifact_roots','configuration_backup_attempts','legacy_approval_operations','legacy_configuration_plans','manual_operation_events','manual_operations','compliance_assessments','configuration_backups'):c.exec_driver_sql('DROP TABLE '+later)
        from test_unms_sync import remove_empty_unms_tables_for_historical_fixture
        remove_empty_unms_tables_for_historical_fixture(c)
        c.exec_driver_sql("UPDATE alembic_version SET version_num='0018_configuration_observation_jobs'")
    service.database.initialize()
    assert service.get(admin,accepted['job_id'])==before
    assert service.events(admin,accepted['job_id'])==events
    assert service.submit(admin,draft['draft_id'],1,'preserve')['job_id']==accepted['job_id']
