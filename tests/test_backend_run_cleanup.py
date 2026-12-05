"""Audited selected retention cleanup, fail-closed boundaries and recovery."""
from pathlib import Path
from unittest.mock import Mock

import httpx
import pytest

from orbitflow.backend.api import create_app
from orbitflow.backend.run_cleanup import CleanupService
from orbitflow.backend.runs import RunConflict
from orbitflow.backend.authorization import Administration
from orbitflow.result_spool import ResultSpool
from test_backend_mac_jobs import environment
from test_backend_mac_projection import pipeline
from test_backend_runs import completed
from test_backend_events import run_scenario


def test_selected_cleanup_preserves_history_and_other_artifacts(environment,tmp_path):
    registry,result,run_id=completed(environment)
    db,_,_,admin,_,_=environment
    unrelated=Path(result['run_path']).parent/'unrelated.txt'
    unrelated.write_text('keep')
    service=CleanupService(registry)
    preview=service.preview(admin,[run_id])
    assert preview['items'][0]['eligible']
    done=service.confirm(admin,preview['operation_id'],preview['confirmation_digest'])
    assert done['items']==[{'run_id':run_id,'status':'deleted','reason':'deleted'}]
    assert service.confirm(admin,preview['operation_id'],preview['confirmation_digest'])==done
    assert not Path(result['run_path']).exists() and unrelated.read_text()=='keep'
    assert registry.get(run_id)['availability']=='deleted'
    with db.engine.connect() as c:
        assert c.exec_driver_sql('SELECT state FROM inventory_jobs WHERE job_id=?',(result['job_id'],)).scalar_one()=='completed'
        assert c.exec_driver_sql("SELECT count(*) FROM audit_events WHERE action='run_cleanup_completed'").scalar_one()==1


@pytest.mark.parametrize('change',['unknown','protected','dependency','lease','source','symlink'])
def test_cleanup_rechecks_selection_and_never_removes_unrelated(environment,change):
    registry,result,run_id=completed(environment)
    db,_,_,admin,_,_=environment
    service=CleanupService(registry)
    preview=service.preview(admin,[run_id])
    path=Path(result['run_path'])
    spool=ResultSpool(path)
    if change=='unknown':(path/'unrelated.txt').write_text('keep')
    if change=='source':spool._state('consumed')
    if change in {'protected','dependency'}:
        with db.transaction() as c:
            if change=='protected':c.exec_driver_sql('UPDATE retained_runs SET protected=1 WHERE run_id=?',(run_id,))
            else:c.exec_driver_sql('INSERT INTO run_dependencies VALUES (?,?)',(run_id,'approved-plan'))
    moved=path.with_name(path.name+'-moved')
    if change=='symlink':
        path.rename(moved)
        try:
            path.symlink_to(moved,target_is_directory=True)
        except OSError as error:
            moved.rename(path)
            if getattr(error, 'winerror', None) == 1314:
                pytest.skip('Directory symlink construction unavailable: WinError 1314')
            raise
    try:
        if change=='lease':
            with spool.lease():
                done=service.confirm(admin,preview['operation_id'],preview['confirmation_digest'])
        else:done=service.confirm(admin,preview['operation_id'],preview['confirmation_digest'])
        assert done['items'][0]['status']=='denied'
        assert path.exists() and registry.get(run_id)['deleted_at'] is None
    finally:
        if change=='symlink':path.unlink();moved.rename(path)


def test_cleanup_audit_before_mutation_and_lost_completion_reconciles(environment,monkeypatch):
    import orbitflow.backend.run_cleanup as cleanup
    registry,result,run_id=completed(environment)
    db,_,_,admin,_,_=environment
    service=CleanupService(registry)
    preview=service.preview(admin,[run_id])
    original=cleanup.audit
    def broken(c,actor,action,*args):
        if action=='run_cleanup_confirmed':raise RuntimeError('audit unavailable')
        return original(c,actor,action,*args)
    monkeypatch.setattr(cleanup,'audit',broken)
    with pytest.raises(RuntimeError):service.confirm(admin,preview['operation_id'],preview['confirmation_digest'])
    assert Path(result['run_path']).exists()
    def lost(c,actor,action,*args):
        if action=='run_cleanup_completed':raise RuntimeError('audit unavailable')
        return original(c,actor,action,*args)
    monkeypatch.setattr(cleanup,'audit',lost)
    with pytest.raises(RuntimeError):service.confirm(admin,preview['operation_id'],preview['confirmation_digest'])
    assert not Path(result['run_path']).exists() and registry.get(run_id)['deleted_at'] is None
    monkeypatch.setattr(cleanup,'audit',original)
    assert service.confirm(admin,preview['operation_id'],preview['confirmation_digest'])['items'][0]['reason']=='absence_reconciled'


def test_partial_cleanup_resumes_only_same_confirmed_operation(environment,monkeypatch):
    registry,result,run_id=completed(environment)
    db,_,_,admin,_,_=environment
    service=CleanupService(registry)
    preview=service.preview(admin,[run_id])
    original=Path.unlink
    def fail(self,*args,**kwargs):
        if self.name=='.lock':raise PermissionError('private path not exposed')
        return original(self,*args,**kwargs)
    monkeypatch.setattr(Path,'unlink',fail)
    first=service.confirm(admin,preview['operation_id'],preview['confirmation_digest'])
    assert first['items'][0]['status']=='denied'
    assert (Path(result['run_path'])/'manifest.json').exists()
    monkeypatch.setattr(Path,'unlink',original)
    done=service.confirm(admin,preview['operation_id'],preview['confirmation_digest'])
    assert done['items'][0]['status']=='deleted'


def test_cleanup_expiry_digest_admin_and_registered_deletion_guard(environment,monkeypatch):
    import orbitflow.backend.run_cleanup as cleanup
    registry,result,run_id=completed(environment)
    db,_,_,admin,_,_=environment
    service=CleanupService(registry)
    with pytest.raises(ValueError):ResultSpool(result['run_path']).remove(before=cleanup.datetime.max.replace(tzinfo=cleanup.timezone.utc))
    preview=service.preview(admin,[run_id])
    with pytest.raises(RunConflict):service.confirm(admin,preview['operation_id'],'0'*64)
    monkeypatch.setattr(cleanup.time,'time',lambda:preview['expires_at']+1)
    with pytest.raises(RunConflict):service.confirm(admin,preview['operation_id'],preview['confirmation_digest'])
    user=Administration(db).put_user(admin,'viewer','viewer',password='fixture-password')['user_id']
    with pytest.raises(PermissionError):service.preview(user,[run_id])
    with pytest.raises(PermissionError):service.confirm(user,preview['operation_id'],preview['confirmation_digest'])


def test_cleanup_http_auth_csrf_and_no_paths(environment,tmp_path):
    registry,result,run_id=completed(environment)
    db,_,_,admin,jobs,_=environment
    app=create_app(db,secure_cookies=False,log_root=tmp_path/'logs',run_roots=(jobs.run_root,))
    async def scenario():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as c:
            url='/api/v1/runs/cleanup/preview'
            assert (await c.post(url,json={'run_ids':[run_id]})).status_code==401
            login=await c.post('/api/v1/auth/login',json={'username':'admin','password':'fixture-password'})
            headers={'X-CSRF-Token':login.json()['csrf_token']}
            assert (await c.post(url,json={'run_ids':[run_id]})).status_code==403
            assert (await c.post(url,json={'run_ids':[run_id],'path':result['run_path']},headers=headers)).status_code==422
            preview=await c.post(url,json={'run_ids':[run_id]},headers=headers)
            assert preview.status_code==200,preview.text
            body=preview.json()
            assert result['run_path'] not in preview.text
            confirm=await c.post('/api/v1/runs/cleanup/'+body['operation_id']+'/confirm',json={'confirmation_digest':body['confirmation_digest']},headers=headers)
            assert confirm.status_code==200,confirm.text
            assert confirm.json()['items'][0]['status']=='deleted'
    run_scenario(scenario)


def test_pre_mutation_denial_allows_fresh_preview_but_not_changed_old_selection(environment):
    registry,result,run_id=completed(environment)
    db,_,_,admin,_,_=environment
    service=CleanupService(registry)
    preview=service.preview(admin,[run_id])
    ResultSpool(result['run_path'])._state('consumed')
    assert service.confirm(admin,preview['operation_id'],preview['confirmation_digest'])['items'][0]['reason']=='source_changed'
    assert service.confirm(admin,preview['operation_id'],preview['confirmation_digest'])['items'][0]['status']=='denied'
    fresh=service.preview(admin,[run_id])
    assert fresh['items'][0]['eligible']
    assert service.confirm(admin,fresh['operation_id'],fresh['confirmation_digest'])['items'][0]['status']=='deleted'


def test_pre0013_registered_manifest_cannot_bypass_selected_cleanup(environment):
    from datetime import datetime,timezone
    from orbitflow.result_spool import cleanup_stale_runs
    from orbitflow.run_catalog import catalog_scope
    registry,result,run_id=completed(environment)
    db,_,_,admin,jobs,_=environment
    spool=ResultSpool(result['run_path'])
    spool.manifest.pop('cataloged')
    spool.manifest.pop('retain')
    spool._state('collected')
    with catalog_scope(db):
        assert cleanup_stale_runs(jobs.run_root,before=datetime.max.replace(tzinfo=timezone.utc))==[]
        with pytest.raises(ValueError):spool.remove(before=datetime.max.replace(tzinfo=timezone.utc))
    service=CleanupService(registry)
    preview=service.preview(admin,[run_id])
    assert service.confirm(admin,preview['operation_id'],preview['confirmation_digest'])['items'][0]['status']=='deleted'
