"""Offline persistence/security integration; no network or host credentials."""
import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime, timezone

import pytest
import asyncio
import httpx

from orbitflow.backend.database import ApplicationDatabase
from orbitflow.backend.security import bootstrap
from orbitflow.backend.api import create_app
from orbitflow.inventory.sqlite_store import SqliteInventoryStore
from orbitflow.models import DeviceContext


@pytest.fixture
def database(tmp_path):
    db = ApplicationDatabase(tmp_path / 'application.db')
    db.initialize()
    yield db
    db.close()


def context(serial='serial-1', ip='192.0.2.1'):
    now = datetime.now(timezone.utc)
    return DeviceContext(device_id='', management_ip=ip, observed_management_ips=(), capability_profile='', capability_flags=(), hostname='edge', vendor='Cisco',
                         platform='cisco_ios', device_family='C3750X', hardware_model='test',
                         serial_number=serial, software_version='test', uptime='test',
                         last_successful_collection=now, last_collection_attempt=now,
                         collection_status='success')


def test_empty_identity_replacement_and_failures(database):
    store = SqliteInventoryStore(database)
    assert store.contexts() == ()
    first, _ = store.reconcile(context())
    moved, events = store.reconcile(context(ip='192.0.2.2'))
    assert moved.device_id == first.device_id
    assert events == ('management_ip_changed',)
    replacement, events = store.reconcile(context('serial-2'))
    assert replacement.device_id != first.device_id
    assert 'likely_replacement_or_ip_reassignment' in events
    a, _ = store.reconcile(context(''))
    b, _ = store.reconcile(context(''))
    assert a.device_id != b.device_id
    store.record_failure('192.0.2.2', datetime.now(timezone.utc), 'password=private')
    saved = next(item for item in store.contexts() if item.device_id == first.device_id)
    assert saved.serial_number == 'serial-1'
    assert saved.collection_error == 'COLLECTION_FAILED'
    assert 'private' not in database.path.read_bytes().decode(errors='ignore')


def test_concurrent_inventory_writes(database):
    def reconcile(i):
        return SqliteInventoryStore(database).reconcile(context(str(i), f'192.0.2.{i}'))
    with ThreadPoolExecutor(max_workers=5) as executor:
        list(executor.map(reconcile, range(1, 21)))
    assert len(SqliteInventoryStore(database).contexts()) == 20
    database.initialize()
    assert len(SqliteInventoryStore(database).contexts()) == 20


def test_transaction_rollback_and_schema_rejection(database):
    with pytest.raises(RuntimeError):
        with database.transaction() as connection:
            connection.exec_driver_sql('INSERT INTO schema_version VALUES (99)')
            raise RuntimeError('not persisted')
    database.initialize()
    with database.transaction() as connection:
        connection.exec_driver_sql('UPDATE schema_version SET version=99')
    with pytest.raises(ValueError, match='Unsupported'):
        database.initialize()


def test_auth_csrf_revoke_logging(database, tmp_path):
    asyncio.run(_auth_flow(database, tmp_path))


async def _auth_flow(database, tmp_path):
    bootstrap(database, 'admin', 'test-password-only')
    with pytest.raises(ValueError, match='already'):
        bootstrap(database, 'admin2', 'test-password-only')
    client = httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(database, log_root=tmp_path / 'logs', secure_cookies=False)), base_url='http://test')
    responses = [await client.get('/api/v1/devices'), await client.get('/unknown/private-query?password=private'),
                 await client.post('/api/v1/auth/login', json={'username':'admin','password':'wrong'}),
                 await client.post('/api/v1/auth/login', json={'username':'admin','password':{'secret':'private'}})]
    assert [r.status_code for r in responses] == [401, 404, 401, 422]
    login = await client.post('/api/v1/auth/login', json={'username':'admin','password':'test-password-only'})
    assert login.status_code == 200
    csrf = login.json()['csrf_token']
    assert (await client.get('/api/v1/auth/me')).json()['role'] == 'admin'
    assert (await client.get('/api/v1/devices')).json() == {'items': []}
    assert (await client.post('/api/v1/auth/logout')).status_code == 403
    assert (await client.post('/api/v1/auth/logout', headers={'X-CSRF-Token':csrf})).status_code == 204
    assert (await client.get('/api/v1/auth/me')).status_code == 401
    await client.aclose()
    logs = list((tmp_path / 'logs').rglob('access.log'))
    records = [json.loads(line) for line in logs[0].read_text().splitlines()]
    assert len(records) == 10
    assert records[1]['route'] == '[unmatched]'
    assert records[0]['request_id'] == responses[0].headers['X-Request-ID']
    assert 'private' not in logs[0].read_text()
    assert 'test-password-only' not in logs[0].read_text()


def test_audit_failure_rolls_back_bootstrap(database):
    with database.transaction() as connection:
        connection.exec_driver_sql("CREATE TRIGGER reject_audit BEFORE INSERT ON audit_events BEGIN SELECT RAISE(ABORT, 'audit unavailable'); END")
    with pytest.raises(Exception):
        bootstrap(database, 'admin', 'test-password-only')
    with database.engine.connect() as connection:
        assert connection.exec_driver_sql('SELECT count(*) FROM users').scalar_one() == 0


def test_scoped_projection_preserves_newer_data_and_empty(database):
    from orbitflow.backend.projection import Capture, ProjectionService
    from orbitflow.models import InterfaceRecord
    from datetime import timedelta
    device, _ = SqliteInventoryStore(database).reconcile(context())
    service = ProjectionService(database)
    now = datetime.now(timezone.utc)
    def record(name, description='old'):
        return InterfaceRecord('edge', '192.0.2.1', 'cisco_ios', name, description, 'up', 'up', now)
    def publish(run, offset, records=(), scope=None, **kwargs):
        return service.publish(Capture(run, device.device_id, 'interfaces', now + timedelta(seconds=offset),
                                       records, scope, **kwargs))
    assert publish('full1', 0, (record('Gi1'), record('Gi2'))) == 'published'
    assert publish('scope2', 2, (record('Gi1', 'new'),), 'Gi1') == 'published'
    assert publish('full0', -1, ()) == 'superseded'
    assert publish('full-middle', 1, (record('Gi2'),)) == 'published'
    items = service.saved(device.device_id, 'interfaces')['items']
    assert len(items) == 2
    assert items[0]['port_description'] == 'new'
    assert publish('failed3', 3, (), success=False) == 'failed'
    assert len(service.saved(device.device_id, 'interfaces')['items']) == 2
    assert publish('empty4', 4, (), 'Gi1') == 'published'
    assert [r['port_name'] for r in service.saved(device.device_id, 'interfaces')['items']] == ['Gi2']
    assert publish('empty4', 4, (), 'Gi1') == 'published'
    assert publish('incomplete5', 5, (), complete_for_scope=False) == 'incomplete'
    assert publish('empty6', 6, ()) == 'published'
    assert service.saved(device.device_id, 'interfaces')['items'] == []
    assert service.saved(device.device_id, 'interfaces')['data_available'] is True


def test_projection_validation_and_domain_identity(database):
    from orbitflow.backend.projection import Capture, ProjectionService
    from orbitflow.models import VlanObject
    device, _ = SqliteInventoryStore(database).reconcile(context())
    service = ProjectionService(database)
    capture = Capture('run1', device.device_id, 'vlan_objects', datetime.now(timezone.utc),
                      (VlanObject('bridge_domain', 'group/named', domain_id='named'),))
    service.publish(capture)
    item = service.saved(device.device_id, 'vlan_objects')['items'][0]
    assert item['bridge_domain_id'] == 'named'
    assert 'domain_id' not in item
    with pytest.raises(ValueError, match='Unverified'):
        service.publish(replace(capture, device_id='unknown'))
    with pytest.raises(ValueError, match='out-of-scope'):
        service.publish(replace(capture, scope='incorrect'))
    with pytest.raises(ValueError, match='timezone'):
        service.publish(replace(capture, observed_at=datetime.now()))


def test_login_throttle_and_cookie_defaults(database, tmp_path):
    from orbitflow.backend.security import Accounts
    bootstrap(database, 'admin', 'test-password-only')
    accounts = Accounts(database)
    for _ in range(5):
        assert accounts.login('admin', 'wrong') is None
    assert accounts.login('admin', 'test-password-only') is None
    with database.transaction() as connection:
        connection.exec_driver_sql('UPDATE login_attempts SET window_start=0')
    assert accounts.login('admin', 'test-password-only') is not None


def test_forbidden_unexpected_error_and_openapi(database, tmp_path, monkeypatch):
    async def scenario():
        user_id = bootstrap(database, 'admin', 'test-password-only')
        app = create_app(database, log_root=tmp_path / 'logs', secure_cookies=False)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as client:
            await client.post('/api/v1/auth/login', json={'username':'admin','password':'test-password-only'})
            with database.transaction() as connection:
                connection.exec_driver_sql("UPDATE users SET role='viewer' WHERE user_id=?", (user_id,))
            assert (await client.get('/api/v1/devices')).status_code == 403
            with database.transaction() as connection:
                connection.exec_driver_sql("UPDATE users SET role='admin' WHERE user_id=?", (user_id,))
            def failed(_):
                raise RuntimeError('secret-exception-value')
            monkeypatch.setattr(SqliteInventoryStore, 'contexts', failed)
            response = await client.get('/api/v1/devices')
            assert response.status_code == 500
            assert response.json()['error']['request_id'] == response.headers['X-Request-ID']
            assert 'secret-exception-value' not in response.text
        for path in (tmp_path / 'logs').rglob('*.log'):
            assert 'secret-exception-value' not in path.read_text()
        assert '/api/v1/auth/login' in app.openapi()['paths']
    asyncio.run(scenario())


def test_resolver_uses_sqlite_without_legacy_import(database):
    from orbitflow.inventory.resolver import DeviceInventoryResolver
    class Runner:
        prompt = 'edge#'
        def run_command(self, command, timeout=10):
            return {'show version': 'Cisco IOS Software, Version 15.2\nedge uptime is 4 days\nWS-C3750X',
                    'show inventory': 'NAME: chassis\nPID: WS-C3750X-48T-S, VID: V02\nSN: TESTSERIAL'}[command]
        def close(self):
            pass
    resolver = DeviceInventoryResolver(SqliteInventoryStore(database), runner_factory=lambda _: Runner())
    result = resolver.resolve(object(), management_ip='192.0.2.1')
    assert result.serial_number == 'TESTSERIAL'
    assert resolver.store.contexts() == (result,)


def test_audit_failure_prevents_session_issue(database):
    from orbitflow.backend.security import Accounts
    bootstrap(database, 'admin', 'test-password-only')
    accounts = Accounts(database)
    with database.transaction() as connection:
        connection.exec_driver_sql("CREATE TRIGGER reject_audit BEFORE INSERT ON audit_events BEGIN SELECT RAISE(ABORT, 'audit unavailable'); END")
    with pytest.raises(Exception):
        accounts.login('admin', 'test-password-only')
    with database.engine.connect() as connection:
        assert connection.exec_driver_sql('SELECT count(*) FROM sessions').scalar_one() == 0


def test_openapi_snapshot(database):
    from pathlib import Path
    snapshot = Path(__file__).parents[1] / 'docs/operations/api/openapi-foundation.json'
    assert create_app(database).openapi() == json.loads(snapshot.read_text())


def test_database_path_special_characters(tmp_path):
    db = ApplicationDatabase(tmp_path / 'space # percent%.db')
    try:
        db.initialize()
        with db.engine.connect() as connection:
            assert connection.exec_driver_sql('SELECT version FROM schema_version').scalar_one() == 1
    finally:
        db.close()


def test_logging_failure_returns_sanitized_unavailable(database, monkeypatch):
    from contextlib import contextmanager
    import orbitflow.backend.api as api
    @contextmanager
    def broken(*args, **kwargs):
        raise OSError('secret-error-value')
        yield
    async def scenario():
        app = create_app(database, secure_cookies=False)
        monkeypatch.setattr(api, 'module_logger', broken)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as client:
            response = await client.get('/api/v1/devices')
            assert response.status_code == 503
            assert response.json()['error']['code'] == 'LOGGING_UNAVAILABLE'
            assert response.headers['X-Request-ID'] == response.json()['error']['request_id']
            assert 'secret-error-value' not in response.text
    asyncio.run(scenario())


def test_projection_receipt_failure_rolls_back_facts(database):
    from orbitflow.backend.projection import Capture, ProjectionService
    from orbitflow.models import VlanObject
    device, _ = SqliteInventoryStore(database).reconcile(context())
    service = ProjectionService(database)
    with database.transaction() as connection:
        connection.exec_driver_sql("CREATE TRIGGER reject_receipt BEFORE INSERT ON projection_checkpoints BEGIN SELECT RAISE(ABORT, 'receipt unavailable'); END")
    with pytest.raises(Exception):
        service.publish(Capture('run1', device.device_id, 'vlan_objects', datetime.now(timezone.utc),
                                (VlanObject('vlan', '100'),)))
    saved = service.saved(device.device_id, 'vlan_objects')
    assert not saved['data_available']
    assert saved['attempts'] == []


def test_unresolved_identity_cannot_publish(database):
    from orbitflow.backend.projection import Capture, ProjectionService
    device, _ = SqliteInventoryStore(database).reconcile(context(''))
    with pytest.raises(ValueError, match='Unverified'):
        ProjectionService(database).publish(Capture('run1', device.device_id, 'interfaces', datetime.now(timezone.utc)))
    with pytest.raises(ValueError, match='successful'):
        SqliteInventoryStore(database).reconcile(replace(context(), collection_status='failed'))
