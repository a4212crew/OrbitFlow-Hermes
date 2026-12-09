"""Durable read-only cancellation, safe worker drain and restart reconciliation."""
from pathlib import Path
import httpx
import pytest
from orbitflow.backend.authorization import Administration
from orbitflow.backend.jobs import SubmissionConflict
from orbitflow.backend.workbook import WorkbookTargets
from orbitflow.config import ExecutionConfig
from orbitflow.result_spool import ResultSpool
from test_backend_mac_jobs import environment
from test_backend_mac_projection import pipeline
from test_inventory_refresh import CONFIG
from test_backend_events import run_scenario


def test_queued_cancellation_is_durable_idempotent_and_never_connects(environment):
    db,_,connections,admin,jobs,app=environment
    job=jobs.submit(admin,['192.0.2.1'],mac_options={})
    assert jobs.cancel(admin,job)['state']=='cancelled'
    assert jobs.cancel(admin,job)['cancellation_requested']
    db.initialize()
    assert jobs.run_next(CONFIG) is None and connections==[]
    assert jobs.events(job)[-1]['state']=='cancelled'


def test_running_cancellation_drains_active_target_and_stops_new_targets(environment,monkeypatch):
    import orbitflow.mac_lookup as mac
    db,_,connections,admin,jobs,_=environment
    WorkbookTargets(db,jobs.workbook).put(admin,'192.0.2.2','fixture-user','fixture-password')
    job=jobs.submit(admin,['192.0.2.1','192.0.2.2'],mac_options={})
    original=mac.MacService.collect
    def collect(*args,**kwargs):
        jobs.cancel(admin,job)
        return original(*args,**kwargs)
    monkeypatch.setattr(mac.MacService,'collect',collect)
    result=jobs.run_next(CONFIG,execution_config=ExecutionConfig(1,0,0),authorize_actor=True)
    assert result['state']=='cancelled' and result['completed']==1 and result['unfinished']==1
    assert connections==['192.0.2.1']
    spool=ResultSpool(result['run_path'])
    assert not spool.manifest['collection_complete'] and len(list(spool.records()))==1
    assert jobs.events(job)[-1]['state']=='cancelled'


def test_cancelled_restart_and_completed_history_are_not_replayed(environment):
    db,_,connections,admin,jobs,_=environment
    job=jobs.submit(admin,['192.0.2.1'])
    with db.transaction() as c:c.exec_driver_sql("UPDATE inventory_jobs SET state='running' WHERE job_id=?",(job,))
    jobs.cancel(admin,job)
    jobs.recover()
    assert jobs.get(job)['state']=='cancelled' and jobs.run_next(CONFIG) is None
    assert connections==[]
    second=jobs.submit(admin,['192.0.2.1'],mac_options={})
    jobs.run_next(CONFIG,authorize_actor=True)
    with pytest.raises(SubmissionConflict):jobs.cancel(admin,second)
    assert jobs.get(second)['state']=='completed'


def test_cancel_authorization_audit_rollback_and_migration_preserve_children(environment,monkeypatch):
    import orbitflow.backend.jobs as module
    db,_,_,admin,jobs,_=environment
    job=jobs.submit(admin,['192.0.2.1'],mac_options={})
    viewer=Administration(db).put_user(admin,'viewer','viewer',password='fixture-password')['user_id']
    with pytest.raises(PermissionError):jobs.cancel(viewer,job)
    original=module.audit
    monkeypatch.setattr(module,'audit',lambda *a:(_ for _ in ()).throw(OSError('private audit error')))
    with pytest.raises(OSError):jobs.cancel(admin,job)
    assert not jobs.cancel_requested(job) and jobs.get(job)['state']=='queued'
    monkeypatch.setattr(module,'audit',original)
    jobs.run_next(CONFIG,authorize_actor=True)
    before=jobs.get(job);events=jobs.events(job)
    with db.transaction() as c:
        for table in ['configuration_observation_events','configuration_observation_outcomes','configuration_observation_keys','configuration_observation_jobs']:
            c.exec_driver_sql('DROP TABLE '+table)
        c.exec_driver_sql('DROP INDEX inventory_jobs_queue')
        c.exec_driver_sql('DROP TABLE configuration_draft_versions')
        c.exec_driver_sql('DROP TABLE configuration_drafts')
        c.exec_driver_sql('DROP TABLE configuration_operation_events')
        c.exec_driver_sql('DROP TABLE configuration_operations')
        c.exec_driver_sql('DROP TABLE job_cancellations')
        for later in ('protected_artifacts','protected_artifact_roots','configuration_backup_attempts','legacy_approval_operations','legacy_configuration_plans','manual_operation_events','manual_operations','compliance_assessments','configuration_backups'):c.exec_driver_sql('DROP TABLE '+later)
        from test_unms_sync import remove_empty_unms_tables_for_historical_fixture
        remove_empty_unms_tables_for_historical_fixture(c)
        c.exec_driver_sql("UPDATE alembic_version SET version_num='0014_configuration_plans'")
    db.initialize()
    assert jobs.get(job)==before and jobs.events(job)==events
    with db.engine.connect() as c:assert c.exec_driver_sql('PRAGMA foreign_key_check').all()==[]


def test_cancel_http_csrf_and_terminal_sse_state(environment):
    _,_,connections,_,jobs,app=environment
    async def scenario():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as c:
            job=jobs.submit(environment[3],['192.0.2.1'])
            url='/api/v1/jobs/'+job+'/cancel'
            assert (await c.post(url)).status_code==401
            login=await c.post('/api/v1/auth/login',json={'username':'admin','password':'fixture-password'})
            assert (await c.post(url)).status_code==403
            result=await c.post(url,headers={'X-CSRF-Token':login.json()['csrf_token']})
            assert result.status_code==200,result.text
            assert result.json()['state']=='cancelled'
    run_scenario(scenario)
    assert connections==[]


def test_parallel_cancellation_drains_all_active_workers_without_fabricated_failures():
    from threading import Barrier,Event
    from orbitflow.cancellation import cancellation_scope,ExecutionCancelled
    from orbitflow.execution import execute_devices
    barrier=Barrier(2)
    stopped=Event()
    delivered=[]
    def worker(value):
        barrier.wait(timeout=5)
        stopped.set()
        return value
    with cancellation_scope(stopped.is_set),pytest.raises(ExecutionCancelled):
        execute_devices(range(4),worker,config=ExecutionConfig(2,0,0),on_outcome=delivered.append)
    assert len(delivered)==2 and {item.value for item in delivered}=={0,1}
    assert all(not item.error_category for item in delivered)
