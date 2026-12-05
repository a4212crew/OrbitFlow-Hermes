"""Offline exports preserve duplicates, provenance, scoped authorization and journals."""
from pathlib import Path
import httpx
import pytest
from openpyxl import load_workbook

from orbitflow.backend.run_exports import ExportService
from orbitflow.backend.api import create_app
from orbitflow.backend.runs import RunConflict,RunUnavailable
from orbitflow.backend.authorization import Administration
from orbitflow.inventory import SqliteInventoryStore
from test_backend_mac_jobs import environment
from test_backend_mac_projection import pipeline
from test_backend_runs import completed
from test_backend_events import run_scenario
from test_inventory_refresh import CONFIG,seed


@pytest.fixture
def exports(environment,monkeypatch,tmp_path):
    from orbitflow.excel_output import write_tables
    import orbitflow.mac_lookup as mac
    monkeypatch.setattr(mac,'write_tables',write_tables)
    registry,result,run_id=completed(environment)
    return ExportService(registry,tmp_path/'exports'),result,run_id


def test_export_download_retains_source_and_legitimate_duplicates(environment,exports):
    service,result,run_id=exports
    db,_,connections,admin,_,_=environment
    exported=service.create(admin,run_id)
    assert exported['state']=='ready' and len(exported['digest'])==64
    assert 'path' not in exported and 'actor_id' not in exported
    with service.download(admin,exported['export_id']) as file:
        book=load_workbook(file,read_only=True)
        rows=list(book['MAC Addresses'].values)
        book.close()
    assert len(rows)==3 and rows[1]==rows[2]
    assert Path(result['run_path']).exists() and connections==['192.0.2.1']
    assert service.list(admin,run_id)['total']==1
    assert service.list(admin,run_id,1,1)['items']==[]
    with db.engine.connect() as c:
        assert c.exec_driver_sql('SELECT count(*) FROM run_dependencies').scalar_one()==0
        assert c.exec_driver_sql("SELECT count(*) FROM audit_events WHERE action='run_export_downloaded'").scalar_one()==1


@pytest.mark.parametrize('case', ['portable', 'symlink'])
def test_export_integrity_and_path_guards(environment,exports,case):
    service,result,run_id=exports
    db,_,_,admin,_,_=environment
    exported=service.create(admin,run_id)
    path=service.root/(exported['export_id']+'.xlsx')
    original=path.read_bytes()
    path.write_bytes(b'changed')
    with pytest.raises(RunUnavailable):service.download(admin,exported['export_id'])
    path.write_bytes(original)
    if case == 'symlink':
        moved=path.with_suffix('.moved');path.rename(moved)
        try:
            path.symlink_to(moved)
        except OSError as error:
            if getattr(error, 'winerror', None) == 1314:
                pytest.skip('Symlink construction unavailable: WinError 1314')
            raise
        with pytest.raises(RunUnavailable):service.download(admin,exported['export_id'])
        assert moved.read_bytes()==original
        return
    with db.transaction() as c:c.exec_driver_sql('UPDATE run_exports SET path=? WHERE export_id=?',(str(path.parent.parent/'unrelated.xlsx'),exported['export_id']))
    with pytest.raises(RunUnavailable):service.download(admin,exported['export_id'])


def test_export_scope_ownership_protected_and_revoked_grants(environment,exports):
    service,result,run_id=exports
    db,_,_,admin,jobs,_=environment
    administration=Administration(db)
    operator=administration.put_user(admin,'operator','operator',password='fixture-password')['user_id']
    viewer=administration.put_user(admin,'viewer','viewer',password='fixture-password')['user_id']
    with pytest.raises(PermissionError):service.create(operator,run_id)
    with pytest.raises(PermissionError):service.create(viewer,run_id)
    device=SqliteInventoryStore(db).contexts()[0]
    administration.put_group(admin,'edge',[operator],[device.device_id])
    jobs.submit(operator,['192.0.2.1'],mac_options={'vlan':100})
    owned=jobs.run_next(CONFIG,authorize_actor=True)
    owned_id=Path(owned['run_path']).name
    exported=service.create(operator,owned_id)
    administration.put_group(admin,'edge',[],[])
    with pytest.raises(PermissionError):service.download(operator,exported['export_id'])
    with pytest.raises(PermissionError):service.get(operator,exported['export_id'])
    with db.transaction() as c:c.exec_driver_sql('UPDATE retained_runs SET protected=1 WHERE run_id=?',(run_id,))
    with pytest.raises(RunConflict):service.create(admin,run_id)


def test_export_rechecks_permission_before_publication(environment,exports,monkeypatch):
    service,result,run_id=exports
    db,_,_,admin,_,_=environment
    original=service._render
    def revoked(*args):
        original(*args)
        with db.transaction() as c:c.exec_driver_sql("UPDATE users SET role='viewer' WHERE user_id=?",(admin,))
    monkeypatch.setattr(service,'_render',revoked)
    with pytest.raises(PermissionError):service.create(admin,run_id)
    assert not list(service.root.glob('[!.]*.xlsx')) or all(p.name.endswith('.pending.xlsx') for p in service.root.glob('*.xlsx'))
    with db.engine.connect() as c:assert c.exec_driver_sql('SELECT state FROM run_exports').scalar_one()=='started'


def test_lost_export_completion_recovers_without_rerender(environment,exports,monkeypatch):
    import orbitflow.backend.run_exports as module
    service,result,run_id=exports
    db,_,connections,admin,_,_=environment
    original=module.audit
    def lost(c,actor,action,*args):
        if action=='run_export_completed':raise RuntimeError('audit lost')
        return original(c,actor,action,*args)
    monkeypatch.setattr(module,'audit',lost)
    with pytest.raises(RuntimeError):service.create(admin,run_id)
    row=service.list(admin,run_id)['items'][0]
    assert row['state']=='prepared'
    with pytest.raises(RunConflict):service.download(admin,row['export_id'])
    monkeypatch.setattr(module,'audit',original)
    monkeypatch.setattr(service,'_render',lambda *args:pytest.fail('must not rerender'))
    assert service.recover(admin,row['export_id'])['state']=='ready'
    assert service.recover(admin,row['export_id'])['state']=='ready'
    assert connections==['192.0.2.1']


def test_failed_generation_recovery_releases_cleanup_dependency(environment,exports,monkeypatch):
    service,result,run_id=exports
    db,_,_,admin,_,_=environment
    monkeypatch.setattr(service,'_render',lambda *args: (_ for _ in ()).throw(OSError('private path')))
    with pytest.raises(OSError):service.create(admin,run_id)
    row=service.list(admin,run_id)['items'][0]
    assert row['state']=='started'
    assert service.recover(admin,row['export_id'])['state']=='failed'
    with db.engine.connect() as c:assert c.exec_driver_sql('SELECT count(*) FROM run_dependencies').scalar_one()==0


def test_export_http_csrf_download_and_no_client_path(environment,exports,tmp_path):
    service,result,run_id=exports
    db,_,_,admin,jobs,_=environment
    app=create_app(db,secure_cookies=False,log_root=tmp_path/'logs',run_roots=(jobs.run_root,))
    async def scenario():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as c:
            url=f'/api/v1/runs/{run_id}/exports'
            assert (await c.post(url)).status_code==401
            login=await c.post('/api/v1/auth/login',json={'username':'admin','password':'fixture-password'})
            headers={'X-CSRF-Token':login.json()['csrf_token']}
            assert (await c.post(url)).status_code==403
            exported=await c.post(url,headers=headers)
            assert exported.status_code==200,exported.text
            export_id=exported.json()['export_id']
            assert (await c.get(url)).json()['total']==1
            response=await c.get('/api/v1/run-exports/'+export_id+'/download')
            assert response.status_code==200 and response.content.startswith(b'PK')
            assert response.headers['cache-control']=='no-store'
            assert (await c.post('/api/v1/run-exports/'+export_id+'/recover',headers=headers)).json()['state']=='ready'
    run_scenario(scenario)


def test_owned_history_filters_before_pagination_and_protection(environment,exports):
    service,result,run_id=exports
    db,_,_,admin,jobs,_=environment
    registry=service.registry
    administration=Administration(db)
    operator=administration.put_user(admin,'operator','operator',password='fixture-password')['user_id']
    device=SqliteInventoryStore(db).contexts()[0]
    administration.put_group(admin,'edge',[operator],[device.device_id])
    assert registry.list_for(operator)['total']==0
    jobs.submit(operator,['192.0.2.1'],mac_options={'vlan':100})
    owned=jobs.run_next(CONFIG,authorize_actor=True)
    owned_id=Path(owned['run_path']).name
    assert registry.get_for(operator,run_id) is None
    assert registry.list_for(operator,1)['items'][0]['run_id']==owned_id
    assert registry.get_for(operator,owned_id)['source_job_id']==owned['job_id']
    administration.put_group(admin,'edge',[],[])
    assert registry.list_for(operator)['total']==0
    assert registry.get_for(operator,owned_id) is None
    assert registry.protect(admin,owned_id)['protected']
    assert registry.list_for(admin)['total']==2
    with pytest.raises(RunConflict):service.create(admin,owned_id)


def test_inventory_source_exports_with_original_snapshot(environment,exports,monkeypatch):
    from orbitflow import inventory_refresh
    service,_,_=exports
    db,_,connections,admin,jobs,_=environment
    # The existing job worker uses its transport adapter. Offline export itself
    # must never reconnect, including inventory's coherent saved snapshot.
    from orbitflow.mac_lookup import connect_device
    monkeypatch.setattr(inventory_refresh,'connect_device',connect_device)
    jobs.submit(admin,['192.0.2.1'])
    result=jobs.run_next(CONFIG,authorize_actor=True)
    assert result['state']=='completed'
    count=len(connections)
    monkeypatch.setattr(inventory_refresh,'connect_device',lambda *a,**k:pytest.fail('offline export reconnected'))
    exported=service.create(admin,Path(result['run_path']).name)
    with service.download(admin,exported['export_id']) as file:
        book=load_workbook(file,read_only=True)
        assert 'Inventory' in book.sheetnames and 'Run_Attempts' in book.sheetnames
        assert len(list(book['Inventory'].values))==2
        book.close()
    assert len(connections)==count


def test_export_registration_audit_failure_prevents_render(environment,exports,monkeypatch):
    import orbitflow.backend.run_exports as module
    service,_,run_id=exports
    db,_,_,admin,_,_=environment
    monkeypatch.setattr(module,'audit',lambda *a: (_ for _ in ()).throw(OSError('private diagnostic')))
    monkeypatch.setattr(service,'_render',lambda *a:pytest.fail('render before mandatory audit'))
    with pytest.raises(OSError):service.create(admin,run_id)
    assert service.list(admin,run_id)['total']==0
    assert not list(service.root.glob('*.xlsx'))
