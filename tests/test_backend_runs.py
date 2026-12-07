"""Central backend run registration/history, protected local replay and recovery."""
import asyncio
import json
from pathlib import Path
from unittest.mock import Mock

import httpx
import pytest

from orbitflow.backend.api import create_app
from orbitflow.backend.runs import RunRegistry,RunConflict,RunUnavailable,ReplayUnrecorded
from orbitflow.backend.projection import ProjectionService
from orbitflow.backend.authorization import Administration
from orbitflow.result_spool import ResultSpool
from test_backend_mac_jobs import environment
from test_backend_mac_projection import pipeline
from test_inventory_refresh import CONFIG
from test_backend_events import run_scenario


def completed(environment,monkeypatch=None):
    db,state,connections,admin,jobs,app=environment
    job=jobs.submit(admin,['192.0.2.1'],mac_options={'vlan':100})
    original=ProjectionService.publish
    if monkeypatch:
        monkeypatch.setattr(ProjectionService,'publish',Mock(side_effect=OSError('temporary projection failure')))
    result=jobs.run_next(CONFIG,authorize_actor=True)
    if monkeypatch:monkeypatch.setattr(ProjectionService,'publish',original)
    registry=RunRegistry(db,(jobs.run_root,))
    return registry,result,Path(result['run_path']).name


def test_registered_before_collection_and_paginated_history_omits_paths(environment):
    registry,result,run_id=completed(environment)
    db,state,connections,admin,jobs,app=environment
    page=registry.list(limit=1)
    assert page['total']==1 and page['items'][0]['run_id']==run_id
    assert page['items'][0]['projection_state']=='complete' and page['items'][0]['state']=='collected'
    assert page['items'][0]['availability']=='available' and page['items'][0]['size_bytes']>0
    assert 'path' not in page['items'][0] and str(jobs.run_root) not in json.dumps(page)
    assert registry.list(limit=1,offset=1)['items']==[]
    db.initialize()
    assert registry.get(run_id)['source_job_id']==result['job_id']
    assert registry.get('missing') is None
    with db.engine.connect() as connection:
        actions=list(connection.exec_driver_sql("SELECT action FROM audit_events WHERE resource_id=? ORDER BY event_id",(run_id,)).scalars())
    assert 'run_registered' in actions


def test_replay_recovers_projection_without_rewriting_original_job_history(environment,monkeypatch):
    registry,result,run_id=completed(environment,monkeypatch)
    db,state,connections,admin,jobs,app=environment
    assert result['state']=='failed' and registry.get(run_id)['projection_state']=='incomplete'
    replayed=registry.replay(admin,run_id)
    assert replayed['processed']==1 and replayed['run']['projection_state']=='complete'
    job=jobs.get(result['job_id'])
    assert job['state']=='failed' and job['capability_outcomes'][0]['projection_status']=='published'
    assert registry.replay(admin,run_id)['processed']==1 and connections==['192.0.2.1']
    with db.engine.connect() as connection:
        assert connection.exec_driver_sql('SELECT count(*) FROM projection_checkpoints').scalar_one()==1


def test_busy_lease_and_replay_admission_fail_without_mutation(environment):
    registry,result,run_id=completed(environment)
    db,state,connections,admin,jobs,app=environment
    with ResultSpool(result['run_path']).indexed():
        with pytest.raises(RunConflict):registry.replay(admin,run_id)
    registry._replay_lock.acquire()
    try:
        with pytest.raises(RunConflict):registry.replay(admin,run_id)
    finally:registry._replay_lock.release()
    assert registry.replay(admin,run_id)['processed']==1


@pytest.mark.parametrize('case', ['portable', 'symlink'])
def test_missing_outside_root_and_symlink_evidence_fail_closed(environment,tmp_path,case):
    registry,result,run_id=completed(environment)
    db,state,connections,admin,jobs,app=environment
    assert RunRegistry(db,(tmp_path/'other',)).get(run_id)['availability']=='unavailable'
    with pytest.raises(RunUnavailable):RunRegistry(db,(tmp_path/'other',)).replay(admin,run_id)
    original=Path(result['run_path'])
    moved=original.with_name(original.name+'-moved')
    original.rename(moved)
    try:
        assert registry.get(run_id)['availability']=='unavailable'
        if case == 'symlink':
            try:
                original.symlink_to(moved,target_is_directory=True)
            except OSError as error:
                if getattr(error, 'winerror', None) == 1314:
                    pytest.skip('Symlink construction unavailable: WinError 1314')
                raise
            assert registry.get(run_id)['availability']=='unavailable'
            with pytest.raises(RunUnavailable):registry.replay(admin,run_id)
    finally:
        if original.is_symlink():original.unlink()
        moved.rename(original)
    assert registry.get(run_id)['availability']=='available'


def test_replay_requires_mandatory_audit_and_can_reconcile_lost_completion(environment,monkeypatch):
    registry,result,run_id=completed(environment,monkeypatch)
    db,state,connections,admin,jobs,app=environment
    with db.transaction() as connection:
        connection.exec_driver_sql("CREATE TRIGGER deny_replay BEFORE INSERT ON audit_events WHEN NEW.action='run_replay_requested' BEGIN SELECT RAISE(ABORT,'audit unavailable'); END")
    with pytest.raises(Exception):registry.replay(admin,run_id)
    assert registry.get(run_id)['state']=='collected'
    with db.transaction() as connection:
        assert connection.exec_driver_sql('SELECT count(*) FROM projection_checkpoints').scalar_one()==0
        connection.exec_driver_sql('DROP TRIGGER deny_replay')
        connection.exec_driver_sql("CREATE TRIGGER deny_complete BEFORE INSERT ON audit_events WHEN NEW.action='run_replay_completed' BEGIN SELECT RAISE(ABORT,'audit unavailable'); END")
    with pytest.raises(ReplayUnrecorded):registry.replay(admin,run_id)
    assert registry.get(run_id)['state']=='replaying'
    with db.transaction() as connection:
        connection.exec_driver_sql('DROP TRIGGER deny_complete')
    assert registry.replay(admin,run_id)['run']['projection_state']=='complete'
    assert connections==['192.0.2.1']


def test_protected_metadata_cannot_attach_to_read_job(environment,tmp_path):
    db,state,connections,admin,jobs,app=environment
    job=jobs.submit(admin,['192.0.2.1'])
    spool=ResultSpool.create(jobs.run_root,'manual_configuration',1)
    registry=RunRegistry(db,(jobs.run_root,))
    with db.transaction() as connection:
        with pytest.raises(RunConflict):registry.register(connection,spool.path,job)
        assert connection.exec_driver_sql('SELECT protected FROM retained_runs WHERE path=?',(str(spool.path),)).scalar_one()==1


def test_run_http_admin_csrf_replay_and_no_client_paths(environment,monkeypatch,tmp_path):
    registry,result,run_id=completed(environment,monkeypatch)
    db,state,connections,admin,jobs,_=environment
    Administration(db).put_user(admin,'viewer','viewer',password='fixture-password')
    app=create_app(db,workbook=jobs.workbook,secure_cookies=False,log_root=tmp_path/'logs',run_roots=(jobs.run_root,))
    async def scenario():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as client:
            assert (await client.get('/api/v1/runs')).status_code==401
            await client.post('/api/v1/auth/login',json={'username':'viewer','password':'fixture-password'})
            assert (await client.get('/api/v1/runs')).status_code==403
            login=await client.post('/api/v1/auth/login',json={'username':'admin','password':'fixture-password'})
            headers={'X-CSRF-Token':login.json()['csrf_token']}
            page=await client.get('/api/v1/runs?limit=1')
            assert page.status_code==200 and page.json()['total']==1 and 'path' not in page.json()['items'][0]
            assert (await client.get('/api/v1/runs?limit=0')).status_code==422
            assert (await client.get('/api/v1/runs/missing')).status_code==404
            assert (await client.post(f'/api/v1/runs/{run_id}/replay')).status_code==403
            replayed=await client.post(f'/api/v1/runs/{run_id}/replay',headers=headers)
            assert replayed.status_code==200,replayed.text
            assert replayed.json()['processed']==1 and replayed.json()['run']['projection_state']=='complete'
            assert (await client.get(f'/api/v1/runs/{run_id}')).json()['availability']=='available'
    run_scenario(scenario)
    assert connections==['192.0.2.1']


def test_exclusive_worker_recovery_reconciles_incomplete_run_without_replay(environment):
    db,state,connections,admin,jobs,app=environment
    job=jobs.submit(admin,['192.0.2.1'],mac_options={'vlan':100})
    source=ResultSpool.create(jobs.run_root,'mac_table',1)
    registry=RunRegistry(db,(jobs.run_root,))
    with db.transaction() as connection:
        catalog_id=registry.register(connection,source.path,job)
        connection.exec_driver_sql("UPDATE inventory_jobs SET state='running',run_path=? WHERE job_id=?",(str(source.path),job))
    jobs.recover()
    info=registry.get(catalog_id)
    assert info['state']=='interrupted' and info['projection_state']=='incomplete'
    assert jobs.get(job)['unfinished']==1 and connections==[]
    with pytest.raises(RunConflict):registry.replay(admin,catalog_id)
    assert connections==[]


def test_replay_rechecks_admin_between_publications(environment,monkeypatch):
    registry,result,run_id=completed(environment)
    db,state,connections,admin,jobs,app=environment
    original=ProjectionService.publish
    calls=0
    def revoke_after_publish(self,capture):
        nonlocal calls
        calls+=1
        value=original(self,capture)
        with db.transaction() as connection:
            connection.exec_driver_sql("UPDATE users SET role='viewer' WHERE user_id=?",(admin,))
        return value
    monkeypatch.setattr(ProjectionService,'publish',revoke_after_publish)
    with pytest.raises(PermissionError):registry.replay(admin,run_id)
    assert calls==1 and registry.get(run_id)['state']=='replay_failed'
    assert connections==['192.0.2.1']


@pytest.mark.parametrize('corruption',['database','task','status'])
def test_corrupt_registered_source_is_unavailable_without_replaying(environment,corruption):
    import sqlite3
    registry,result,run_id=completed(environment)
    db,state,connections,admin,jobs,app=environment
    path=ResultSpool(result['run_path']).database_path
    original=path.read_bytes()
    try:
        if corruption=='database':
            path.write_bytes(b'broken source sqlite fixture')
        else:
            with sqlite3.connect(path) as source:
                manifest=json.loads(source.execute("SELECT value FROM metadata WHERE key='manifest'").fetchone()[0])
                if corruption=='task':manifest['task']='protected_configuration'
                else:manifest.pop('status')
                source.execute("UPDATE metadata SET value=? WHERE key='manifest'",(json.dumps(manifest),))
        assert registry.get(run_id)['availability']=='unavailable'
        with pytest.raises(RunUnavailable):registry.replay(admin,run_id)
        assert connections==['192.0.2.1']
    finally:path.write_bytes(original)


def test_0012_catalog_upgrade_preserves_provenance_and_history(environment):
    """Rebuild the prior retained-runs shape around a real persisted job/source."""
    from alembic import command
    from alembic.config import Config
    registry,result,run_id=completed(environment)
    db,_,_,admin,_,_=environment
    before=registry.get(run_id)
    with db.transaction() as c:
        for table in ['configuration_observation_events','configuration_observation_outcomes','configuration_observation_keys','configuration_observation_jobs','configuration_draft_versions','configuration_drafts','configuration_operation_events','configuration_operations','configuration_reviews','configuration_plans','job_cancellations','run_exports','run_cleanup_results','run_cleanup_operations','run_dependencies']:
            c.exec_driver_sql('DROP TABLE '+table)
        c.exec_driver_sql('CREATE TABLE old_runs (run_id TEXT PRIMARY KEY,source_job_id TEXT NOT NULL UNIQUE REFERENCES inventory_jobs(job_id),task TEXT NOT NULL,path TEXT NOT NULL UNIQUE,state TEXT NOT NULL,projection_state TEXT NOT NULL,created_at TEXT NOT NULL,updated_at TEXT NOT NULL)')
        c.exec_driver_sql('INSERT INTO old_runs SELECT run_id,source_job_id,task,path,state,projection_state,created_at,updated_at FROM retained_runs')
        c.exec_driver_sql('DROP TABLE retained_runs')
        c.exec_driver_sql('ALTER TABLE old_runs RENAME TO retained_runs')
        c.exec_driver_sql('CREATE INDEX retained_runs_history ON retained_runs(created_at,run_id)')
        for later in ('protected_artifacts','protected_artifact_roots','configuration_backup_attempts','legacy_approval_operations','legacy_configuration_plans','manual_operation_events','manual_operations','compliance_assessments','configuration_backups'):c.exec_driver_sql('DROP TABLE '+later)
        from test_unms_sync import remove_empty_unms_tables_for_historical_fixture
        remove_empty_unms_tables_for_historical_fixture(c)
        c.exec_driver_sql("UPDATE alembic_version SET version_num='0012_retained_runs'")
    db.initialize()
    assert registry.get(run_id)==before
    assert registry.replay(admin,run_id)['processed']==1
    assert registry.get(run_id)['source_job_id']==result['job_id']
