"""Offline account/group isolation, revocation and mandatory-audit gates."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

import httpx
import pytest

from orbitflow.backend.api import create_app
from orbitflow.backend.authorization import AccessPolicy, Administration, AdministrationConflict
from orbitflow.backend.database import ApplicationDatabase
from orbitflow.backend.security import bootstrap, Accounts
from orbitflow.backend.jobs import InventoryJobs
from orbitflow.inventory import SqliteInventoryStore
from test_inventory_refresh import seed, NOW, CONFIG, setup_network, input_file, target


@pytest.fixture
def state(tmp_path):
    db = ApplicationDatabase(tmp_path/'app.db')
    db.initialize()
    admin = bootstrap(db, 'admin', 'fixture-password')
    service = Administration(db)
    operator = service.put_user(admin, 'operator', 'operator', password='fixture-password')['user_id']
    viewer = service.put_user(admin, 'viewer', 'viewer', password='fixture-password')['user_id']
    store = SqliteInventoryStore(db)
    first = seed(store, '192.0.2.1', 'SERIAL1')
    second = seed(store, '192.0.2.2', 'SERIAL2')
    yield db, service, admin, operator, viewer, first, second
    db.close()


def test_groups_use_current_address_owner_and_live_revocation(state):
    db, service, admin, operator, viewer, first, second = state
    service.put_group(admin, 'edge', [operator,viewer], [first.device_id])
    policy = AccessPolicy(db)
    assert policy.allows(operator, management_ip='192.0.2.1', refresh=True)
    assert policy.allows(viewer, device_id=first.device_id)
    assert not policy.allows(viewer, management_ip='192.0.2.1', refresh=True)
    assert not policy.allows(operator, device_id=second.device_id)
    SqliteInventoryStore(db).reconcile(replace(second, management_ip='192.0.2.1', last_successful_collection=NOW,last_collection_attempt=NOW))
    assert not policy.allows(operator, management_ip='192.0.2.1', refresh=True)
    assert policy.allows(operator, device_id=first.device_id)  # Saved physical-device permission remains.
    service.put_group(admin, 'edge', [], [])
    assert not policy.allows(operator, device_id=first.device_id)


def test_account_changes_revoke_sessions_and_preserve_last_admin(state):
    db, service, admin, operator, viewer, first, second = state
    accounts = Accounts(db)
    token,_ = accounts.login('operator','fixture-password')
    service.put_user(admin, 'operator', 'operator', password='replacement-password')
    assert accounts.resolve(token) is None
    assert accounts.login('operator','fixture-password') is None
    assert accounts.login('operator','replacement-password') is not None
    with pytest.raises(AdministrationConflict):
        service.put_user(admin, 'admin', 'viewer')
    with pytest.raises(AdministrationConflict):
        service.put_user(admin, 'admin', 'admin', disabled=True)
    assert all('password' not in field for user in service.users() for field in user)
    with pytest.raises(PermissionError):
        service.put_group(operator,'forbidden',[operator],[first.device_id])


def test_concurrent_admin_demotion_and_audit_rollback(state):
    db, service, admin, operator, viewer, first, second = state
    other = service.put_user(admin,'second_admin','admin',password='fixture-password')['user_id']
    def demote(pair):
        actor, username = pair
        try:
            service.put_user(actor, username, 'viewer')
            return True
        except (AdministrationConflict, PermissionError):
            return False
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sum(pool.map(demote, [(admin,'admin'),(other,'second_admin')])) == 1
    remaining = next(user['user_id'] for user in service.users() if user['role']=='admin')
    with db.transaction() as connection:
        connection.exec_driver_sql("CREATE TRIGGER reject_admin BEFORE INSERT ON audit_events WHEN NEW.action IN ('account_updated','device_group_updated') BEGIN SELECT RAISE(ABORT,'unavailable'); END")
    with pytest.raises(Exception):
        service.put_user(remaining,'never_created','viewer',password='fixture-password')
    assert not any(user['username']=='never_created' for user in service.users())
    with pytest.raises(Exception):
        service.put_group(remaining,'never_created',[operator],[first.device_id])
    assert service.groups() == []


def test_http_scopes_admin_csrf_pagination_jobs_and_revocation(state, tmp_path):
    db, service, admin, operator, viewer, first, second = state
    workbook = input_file(tmp_path,[target('192.0.2.1'),target('192.0.2.2')])
    service.put_group(admin,'edge',[operator,viewer],[first.device_id])
    app = create_app(db,workbook=workbook,secure_cookies=False,log_root=tmp_path/'logs')
    async def scenario():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as client:
            login = await client.post('/api/v1/auth/login',json={'username':'operator','password':'fixture-password'})
            headers = {'X-CSRF-Token':login.json()['csrf_token']}
            page = await client.get('/api/v1/devices?limit=1&offset=0')
            assert page.status_code == 200 and page.json()['total']==1
            assert page.json()['items'][0]['device_id']==first.device_id
            assert (await client.get('/api/v1/devices?limit=0')).status_code==422
            assert (await client.get('/api/v1/devices?offset=1')).json()['items']==[]
            assert (await client.get('/api/v1/devices/'+first.device_id)).status_code==200
            assert (await client.get('/api/v1/devices/'+second.device_id)).status_code==403
            for suffix in ('interfaces','forwarding','vlan-objects'):
                assert (await client.get(f'/api/v1/devices/{first.device_id}/{suffix}')).status_code==200
                assert (await client.get(f'/api/v1/devices/{second.device_id}/{suffix}')).status_code==403
            assert (await client.get('/api/v1/users')).status_code==403
            assert (await client.get('/api/v1/targets')).status_code==403
            assert (await client.put('/api/v1/device-groups/escalate',headers=headers,json={'user_ids':[operator],'device_ids':[second.device_id]})).status_code==403
            submit = '/api/v1/inventory-refresh-jobs'
            assert (await client.post(submit,headers=headers,json={'management_ips':['192.0.2.1','192.0.2.2']})).status_code==403
            queued = await client.post(submit,headers=headers,json={'management_ips':['192.0.2.1']})
            assert queued.status_code==202
            url = submit+'/'+queued.json()['job_id']
            assert (await client.get(url)).status_code==200
            service.put_group(admin,'edge',[],[])
            assert (await client.get(url)).status_code==403
            assert (await client.get(url+'/events')).status_code==403
            assert (await client.get('/api/v1/devices')).json()['total']==0
            assert (await client.get('/api/v1/devices/'+first.device_id)).status_code==403
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as client:
            login = await client.post('/api/v1/auth/login',json={'username':'admin','password':'fixture-password'})
            headers = {'X-CSRF-Token':login.json()['csrf_token']}
            assert (await client.put('/api/v1/users/new',json={'role':'viewer','password':'fixture-password'})).status_code==403
            created = await client.put('/api/v1/users/new',headers=headers,json={'role':'viewer','password':'fixture-password'})
            assert created.status_code==200 and 'fixture-password' not in created.text
            assert (await client.put('/api/v1/users/admin',headers=headers,json={'role':'viewer'})).status_code==409
            group = await client.put('/api/v1/device-groups/edge',headers=headers,json={'user_ids':[operator],'device_ids':[first.device_id]})
            assert group.status_code==200
            assert (await client.get('/api/v1/device-groups')).json()['items'][0]['device_ids']==[first.device_id]
    from test_backend_events import run_scenario
    run_scenario(scenario)


def test_worker_rechecks_scope_before_each_connection(state, tmp_path, monkeypatch):
    db, service, admin, operator, viewer, first, second = state
    service.put_group(admin,'edge',[operator],[first.device_id])
    workbook = input_file(tmp_path,[target('192.0.2.1')])
    connected,_,_ = setup_network(monkeypatch,{'192.0.2.1':('SERIAL1','router')})
    jobs = InventoryJobs(db,workbook,run_root=tmp_path/'runs',log_root=tmp_path/'logs')
    job_id = jobs.submit(operator,['192.0.2.1'])
    import orbitflow.backend.jobs as module
    original = module.refresh_inventory_from_excel
    def revoke_before_dispatch(*args,**kwargs):
        service.put_group(admin,'edge',[],[])
        return original(*args,**kwargs)
    monkeypatch.setattr(module,'refresh_inventory_from_excel',revoke_before_dispatch)
    result = jobs.run_next(CONFIG,authorize_actor=True)
    assert result['job_id']==job_id and result['state']=='failed'
    assert result['outcomes'][0]['stage']=='authorization'
    assert result['outcomes'][0]['error_category']=='permission_denied'
    assert next(item for item in SqliteInventoryStore(db).contexts() if item.device_id==first.device_id).collection_status=='success'
    assert connected==[]
