"""Producer ownership is immutable; only audited current admins obtain captures."""
import pytest
from orbitflow.backend.protected_artifacts import ProtectedArtifacts,register_root
from orbitflow.backend.runs import RunRegistry,RunConflict,RunUnavailable
from orbitflow.backend.authorization import Administration
from orbitflow.result_spool import ResultSpool
from test_backend_mac_jobs import environment
from test_backend_mac_projection import pipeline


@pytest.mark.parametrize('case', ['portable', 'symlink'])
def test_artifact_ownership_scope_reconcile_tamper_and_cleanup(environment,tmp_path,case):
    from orbitflow.backend.run_cleanup import CleanupService
    db,_,_,admin,_,_=environment
    spool=ResultSpool.create(tmp_path/'runs','configuration_execution',0)
    root=spool.path/'backups';root.mkdir();(root/'capture.txt').write_text('hostname synthetic')
    registry=RunRegistry(db,(tmp_path/'runs',))
    with db.engine.connect() as c:identity=c.exec_driver_sql('SELECT run_id FROM retained_runs WHERE path=?',(str(spool.path),)).scalar_one()
    register_root(db,spool,'backups',root)
    with spool.collection():pass
    service=ProtectedArtifacts(registry)
    viewer=Administration(db).put_user(admin,'viewer','viewer',password='fixture-password')['user_id']
    with pytest.raises(PermissionError):service.reconcile(viewer,identity)
    page=service.reconcile(admin,identity)
    artifact=page['items'][0]['artifact_id']
    with pytest.raises(PermissionError):service.download(viewer,artifact)
    file,size=service.download(admin,artifact)
    try:assert file.read()==b'hostname synthetic' and size>0
    finally:file.close()
    (root/'capture.txt').write_text('changed')
    with pytest.raises(RunUnavailable):service.download(admin,artifact)
    service.reconcile(admin,identity)
    assert CleanupService(registry).preview(admin,[identity])['items'][0]['reason']=='protected'
    other=ResultSpool.create(tmp_path/'runs','configuration_execution',0)
    with pytest.raises(RunConflict):register_root(db,other,'backups',root)
    if case == 'symlink':
        try:
            (root/'linked.txt').symlink_to(root/'capture.txt')
        except OSError as error:
            if getattr(error, 'winerror', None) == 1314:
                pytest.skip('Symlink construction unavailable: WinError 1314')
            raise
        with pytest.raises(RunUnavailable):service.reconcile(admin,identity)


def test_artifact_http_cross_account_and_csrf_enforcement(environment,tmp_path):
    import httpx
    from orbitflow.backend.api import create_app
    from test_backend_events import run_scenario
    db,_,_,admin,_,_=environment
    spool=ResultSpool.create(tmp_path/'runs','configuration_execution',0)
    root=spool.path/'backups';root.mkdir();(root/'capture.txt').write_text('hostname protected')
    with spool.collection():pass
    register_root(db,spool,'backups',root)
    with db.engine.connect() as c:identity=c.exec_driver_sql('SELECT run_id FROM retained_runs WHERE path=?',(str(spool.path),)).scalar_one()
    registry=RunRegistry(db,(tmp_path/'runs',))
    service=ProtectedArtifacts(registry);artifact=service.reconcile(admin,identity)['items'][0]['artifact_id']
    Administration(db).put_user(admin,'other-account','operator',password='fixture-password')
    app=create_app(db,run_roots=(tmp_path/'runs',),secure_cookies=False,log_root=tmp_path/'logs')
    async def scenario():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as c:
            await c.post('/api/v1/auth/login',json=dict(username='other-account',password='fixture-password'))
            assert (await c.get(f'/api/v1/runs/{identity}/artifacts')).status_code==403
            assert (await c.get(f'/api/v1/protected-artifacts/{artifact}/download')).status_code==403
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as c:
            await c.post('/api/v1/auth/login',json=dict(username='admin',password='fixture-password'))
            assert (await c.post(f'/api/v1/runs/{identity}/artifacts/reconcile')).status_code==403
            response=await c.get(f'/api/v1/protected-artifacts/{artifact}/download')
            assert response.status_code==200 and response.content==b'hostname protected'
    run_scenario(scenario)
