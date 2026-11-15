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
    from test_backend_events import run_scenario
    run_scenario(lambda:_auth_flow(database,tmp_path))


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
    assert (await client.get('/api/v1/devices')).json() == {'items': [], 'total': 0, 'offset': 0, 'limit': 100}
    assert (await client.post('/api/v1/auth/logout')).status_code == 403
    assert (await client.post('/api/v1/auth/logout', headers={'X-CSRF-Token':csrf})).status_code == 204
    assert (await client.get('/api/v1/auth/me')).status_code == 401
    await client.aclose()
    logs = list((tmp_path / 'logs').rglob('access.log'))
    records = [json.loads(line) for line in logs[0].read_text().splitlines()]
    assert len(records) == 20
    records = [record for record in records if record['event'] == 'request_completed']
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
            assert (await client.get('/api/v1/users')).status_code == 403
            with database.transaction() as connection:
                connection.exec_driver_sql("UPDATE users SET role='admin' WHERE user_id=?", (user_id,))
            def failed(*args,**kwargs):
                raise RuntimeError('secret-exception-value')
            from orbitflow.backend.authorization import Administration
            monkeypatch.setattr(Administration, 'page', failed)
            response = await client.get('/api/v1/users')
            assert response.status_code == 500
            assert response.json()['error']['request_id'] == response.headers['X-Request-ID']
            assert 'secret-exception-value' not in response.text
        for path in (tmp_path / 'logs').rglob('*.log'):
            assert 'secret-exception-value' not in path.read_text()
        assert '/api/v1/auth/login' in app.openapi()['paths']
    from test_backend_events import run_scenario
    run_scenario(scenario)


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
    from test_backend_events import run_scenario
    run_scenario(scenario)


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


def test_serial_discovery_preserves_identity_and_rejects_ambiguous_history(database):
    store = SqliteInventoryStore(database)
    unresolved, _ = store.reconcile(context(''))
    verified, events = store.reconcile(context())
    assert verified.device_id == unresolved.device_id
    assert events == ('serial_number_discovered',)
    assert len(store.contexts()) == 1
    # Repeated unresolved observations are intentionally distinct. Discovery at
    # their shared historical address must not guess which identity to enrich.
    a, _ = store.reconcile(context('', '192.0.2.2'))
    b, _ = store.reconcile(context('', '192.0.2.2'))
    c, events = store.reconcile(context('new-serial', '192.0.2.2'))
    assert len({a.device_id, b.device_id, c.device_id}) == 3
    assert 'serial_number_discovered' not in events


def test_failure_belongs_only_to_current_address_owner(database):
    from datetime import timedelta
    store = SqliteInventoryStore(database)
    old, _ = store.reconcile(context())
    replacement, _ = store.reconcile(context('replacement'))
    later = replacement.last_collection_attempt + timedelta(seconds=1)
    store.record_failure(old.management_ip, later, 'password=never-persist')
    saved = {item.device_id: item for item in store.contexts()}
    assert saved[old.device_id] == old
    assert saved[replacement.device_id].collection_status == 'failed'
    assert saved[replacement.device_id].last_successful_collection == replacement.last_successful_collection
    # A late failure from before the reassignment has no proven device owner.
    store.record_failure(old.management_ip, old.last_collection_attempt, 'private')
    store.record_failure('192.0.2.99', later, 'private')
    with database.engine.connect() as connection:
        attempts = connection.exec_driver_sql(
            "SELECT device_id, error_code FROM inventory_attempts WHERE status='failed' ORDER BY attempt_id").all()
    assert attempts == [(replacement.device_id, 'COLLECTION_FAILED'),
                        (None, 'COLLECTION_FAILED'), (None, 'COLLECTION_FAILED')]
    assert 'never-persist' not in database.path.read_bytes().decode(errors='ignore')


def test_stale_capture_cannot_reclaim_address_ownership(database):
    from datetime import timedelta
    store = SqliteInventoryStore(database)
    recent = context('replacement')
    replacement, _ = store.reconcile(recent)
    stale = replace(context('old'), last_successful_collection=recent.last_successful_collection - timedelta(days=1))
    old, _ = store.reconcile(stale)
    store.record_failure(recent.management_ip, recent.last_collection_attempt + timedelta(seconds=1), 'ignored')
    saved = {item.device_id: item for item in store.contexts()}
    assert saved[old.device_id].collection_status == 'success'
    assert saved[replacement.device_id].collection_status == 'failed'


def test_identity_address_and_attempt_commit_atomically(database):
    with database.transaction() as connection:
        connection.exec_driver_sql("CREATE TRIGGER deny_attempt BEFORE INSERT ON inventory_attempts BEGIN SELECT RAISE(ABORT, 'denied'); END")
    store = SqliteInventoryStore(database)
    with pytest.raises(Exception):
        store.reconcile(context())
    assert store.contexts() == ()
    with database.engine.connect() as connection:
        assert connection.exec_driver_sql('SELECT count(*) FROM device_addresses').scalar_one() == 0
        assert connection.exec_driver_sql('SELECT count(*) FROM identity_events').scalar_one() == 0


def test_post_commit_log_failure_preserves_login_and_logout(database, monkeypatch, tmp_path):
    from contextlib import contextmanager
    import orbitflow.backend.api as api
    bootstrap(database, 'admin', 'a-test-password-123')
    original = api.module_logger
    @contextmanager
    def intermittent(module, operation, **kwargs):
        with original(module, operation, **kwargs) as (logger, path):
            class Proxy:
                def info(self, message, **extra):
                    if message != 'request_started':
                        raise OSError('private-failure')
                    logger.info(message, **extra)
            yield Proxy(), path
    monkeypatch.setattr(api, 'module_logger', intermittent)
    async def scenario():
        app = create_app(database, secure_cookies=False, log_root=tmp_path / 'logs')
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as client:
            response = await client.post('/api/v1/auth/login', json={'username': 'admin', 'password': 'a-test-password-123'})
            assert response.status_code == 200
            assert response.headers['X-Logging-Status'] == 'degraded'
            assert 'orbitflow' in client.cookies
            csrf = response.json()['csrf_token']
            assert (await client.get('/api/v1/auth/me')).status_code == 200
            response = await client.post('/api/v1/auth/logout', headers={'X-CSRF-Token': csrf})
            assert response.status_code == 204
            assert response.headers['X-Logging-Status'] == 'degraded'
            assert (await client.get('/api/v1/auth/me')).status_code == 401
        with database.engine.connect() as connection:
            actions = connection.exec_driver_sql('SELECT action FROM audit_events').scalars().all()
            assert 'login' in actions and 'logout' in actions
            assert 'access_log_unavailable' in actions and 'authentication_log_unavailable' in actions
            assert connection.exec_driver_sql('SELECT count(*) FROM sessions').scalar_one() == 0
    from test_backend_events import run_scenario
    run_scenario(scenario)


def test_saved_resource_http_is_offline_and_preserves_scope_provenance(database, tmp_path, monkeypatch):
    from datetime import timedelta
    from orbitflow.backend.projection import Capture, ProjectionService
    from orbitflow.models import InterfaceRecord, InterfaceVlanObservation, VlanObject
    import orbitflow.transport as transport
    def forbidden(*args, **kwargs):
        pytest.fail('Saved GET attempted transport')
    monkeypatch.setattr(transport, 'connect_device', forbidden)
    bootstrap(database, 'admin', 'test-password-only')
    device, _ = SqliteInventoryStore(database).reconcile(context())
    now = device.last_successful_collection
    projection = ProjectionService(database)
    interface = InterfaceRecord('edge', '192.0.2.1', 'cisco_ios', 'Gi1', 'uplink', 'up', 'up', now)
    projection.publish(Capture('run-1', device.device_id, 'interfaces', now, (interface,)))
    projection.publish(Capture('run-1', device.device_id, 'forwarding', now,
                               (InterfaceVlanObservation('Gi1', tagged_vlans='ALL', bridge_domains=('named-domain',)),)))
    projection.publish(Capture('run-1', device.device_id, 'vlan_objects', now,
                               (VlanObject('bridge_domain', 'named-domain'),)))
    # Failed collection retains prior successful facts with a separate attempt.
    projection.publish(Capture('run-2', device.device_id, 'interfaces', now + timedelta(seconds=1), success=False))
    async def scenario():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(database, secure_cookies=False, log_root=tmp_path / 'logs')), base_url='http://test') as client:
            prefix = f'/api/v1/devices/{device.device_id}'
            assert (await client.get(prefix + '/interfaces')).status_code == 401
            await client.post('/api/v1/auth/login', json={'username': 'admin', 'password': 'test-password-only'})
            assert (await client.get(prefix)).json()['device_id'] == device.device_id
            response = await client.get(prefix + '/interfaces')
            assert response.status_code == 200
            assert response.json()['items'][0]['port_name'] == 'Gi1'
            assert response.json()['items'][0]['source_run_id'] == 'run-1'
            assert response.json()['attempts'][0]['status'] == 'failed'
            result = (await client.get(prefix + '/forwarding')).json()
            assert result['items'][0]['tagged_vlans'] == 'ALL'
            assert result['items'][0]['bridge_domains'] == ['named-domain']
            result = (await client.get(prefix + '/vlan-objects')).json()
            assert result['items'][0]['bridge_domain_id'] == 'named-domain'
            assert 'domain_id' not in result['items'][0]
            # Authoritative empty is distinct from never collected.
            other, _ = SqliteInventoryStore(database).reconcile(context('other', '192.0.2.2'))
            empty_prefix = f'/api/v1/devices/{other.device_id}'
            result = (await client.get(empty_prefix + '/interfaces')).json()
            assert result == {'data_available': False, 'items': [], 'scopes': [], 'attempts': []}
            projection.publish(Capture('empty-run', other.device_id, 'interfaces', now))
            result = (await client.get(empty_prefix + '/interfaces')).json()
            assert result['data_available'] is True and result['items'] == []
            assert result['scopes'][0]['complete_for_scope'] is True
            response = await client.get('/api/v1/devices/missing/interfaces')
            assert response.status_code == 404 and response.json()['error']['code'] == 'DEVICE_NOT_FOUND'
    from test_backend_events import run_scenario
    run_scenario(scenario)


def test_serial_discovery_requires_current_ownership(database):
    store = SqliteInventoryStore(database)
    historical, _ = store.reconcile(context(''))
    # Historical snapshots may exist without proven current ownership (including
    # pre-migration data). Their IP lists cannot authorize serial enrichment.
    with database.transaction() as connection:
        connection.exec_driver_sql('DELETE FROM device_addresses')
    verified, events = store.reconcile(context())
    assert verified.device_id != historical.device_id
    assert 'serial_number_discovered' not in events
    assert next(item for item in store.contexts() if item.device_id == historical.device_id) == historical


def test_serial_discovery_rejects_reassigned_ambiguous_and_vendor_paths(database):
    from datetime import timedelta
    store = SqliteInventoryStore(database)
    now = datetime.now(timezone.utc)
    def capture(serial, offset, **changes):
        return replace(context(serial), last_successful_collection=now + timedelta(seconds=offset),
                       last_collection_attempt=now + timedelta(seconds=offset), **changes)
    historical, _ = store.reconcile(capture('', 0))
    store.reconcile(capture('replacement', 0, management_ip='192.0.2.99'))
    replacement, _ = store.reconcile(capture('replacement', 2))
    late, events = store.reconcile(capture('late-serial', 1))
    assert len({historical.device_id, replacement.device_id, late.device_id}) == 3
    assert 'serial_number_discovered' not in events
    # Even a later serial cannot pick the old unresolved identity after reuse.
    latest, events = store.reconcile(capture('third-serial', 3))
    assert latest.device_id not in {historical.device_id, replacement.device_id, late.device_id}
    assert 'serial_number_discovered' not in events
    unresolved, _ = store.reconcile(context('', '192.0.2.2'))
    other_vendor, events = store.reconcile(replace(context('other', '192.0.2.2'), vendor='Huawei'))
    assert other_vendor.device_id != unresolved.device_id
    assert 'serial_number_discovered' not in events


@pytest.mark.parametrize('offset', [-1, 0])
def test_stale_or_equal_serial_discovery_does_not_enrich(database, offset):
    from datetime import timedelta
    store = SqliteInventoryStore(database)
    unresolved = context('')
    original, _ = store.reconcile(unresolved)
    late = replace(unresolved, serial_number='discovered',
                   last_successful_collection=unresolved.last_successful_collection + timedelta(seconds=offset))
    verified, events = store.reconcile(late)
    assert verified.device_id != original.device_id
    assert 'serial_number_discovered' not in events
    assert next(item for item in store.contexts() if item.device_id == original.device_id) == original


def test_out_of_order_identity_facts_do_not_regress(database):
    from datetime import timedelta
    store = SqliteInventoryStore(database)
    recent = context()
    latest, _ = store.reconcile(recent)
    stale = replace(recent, management_ip='192.0.2.2', hostname='obsolete', software_version='obsolete',
                    last_successful_collection=recent.last_successful_collection - timedelta(days=1),
                    last_collection_attempt=recent.last_collection_attempt - timedelta(days=1))
    result, _ = store.reconcile(stale)
    assert result.device_id == latest.device_id
    saved = store.contexts()[0]
    assert saved.hostname == latest.hostname
    assert saved.software_version == latest.software_version
    assert saved.management_ip == latest.management_ip
    assert saved.last_successful_collection == latest.last_successful_collection
    assert saved.observed_management_ips == ('192.0.2.1', '192.0.2.2')
    # Equal capture generations also cannot replace already committed facts.
    store.reconcile(replace(recent, hostname='equal-but-different'))
    assert store.contexts()[0].hostname == latest.hostname


def test_newer_device_facts_publish_even_when_address_assignment_is_newer(database):
    from datetime import timedelta
    store = SqliteInventoryStore(database)
    original = context()
    first, _ = store.reconcile(original)
    replacement_time = original.last_successful_collection + timedelta(seconds=3)
    replacement, _ = store.reconcile(replace(context('replacement'),
                                            last_successful_collection=replacement_time,
                                            last_collection_attempt=replacement_time))
    # A delayed capture of the original physical device is newer than its own
    # facts, yet predates the current address owner. Update only that device.
    middle = original.last_successful_collection + timedelta(seconds=1)
    refreshed, _ = store.reconcile(replace(original, hostname='updated',
                                           last_successful_collection=middle,
                                           last_collection_attempt=middle))
    assert refreshed.device_id == first.device_id
    saved = {item.device_id: item for item in store.contexts()}
    assert saved[first.device_id].hostname == 'updated'
    with database.engine.connect() as connection:
        assert connection.exec_driver_sql('SELECT device_id FROM device_addresses').scalar_one() == replacement.device_id
    store.record_failure(original.management_ip, replacement_time + timedelta(seconds=1), 'private')
    assert next(item for item in store.contexts() if item.device_id == first.device_id).collection_status == 'success'


def test_delayed_success_preserves_newer_failure_attempt(database):
    from datetime import timedelta
    store = SqliteInventoryStore(database)
    original = context()
    first, _ = store.reconcile(original)
    failure_time = original.last_collection_attempt + timedelta(seconds=3)
    store.record_failure(original.management_ip, failure_time, 'private')
    middle = original.last_successful_collection + timedelta(seconds=1)
    returned, _ = store.reconcile(replace(original, hostname='updated', last_successful_collection=middle,
                                         last_collection_attempt=middle))
    saved = store.contexts()[0]
    assert returned == saved
    assert saved.device_id == first.device_id
    assert saved.hostname == 'updated'
    assert saved.last_successful_collection == middle
    assert saved.last_collection_attempt == failure_time
    assert saved.collection_status == 'failed'
    assert saved.collection_error == 'COLLECTION_FAILED'


@pytest.mark.parametrize('offset', [-1, 0])
def test_reconcile_returns_committed_facts_for_superseded_capture(database, offset):
    from datetime import timedelta
    store = SqliteInventoryStore(database)
    current = context()
    latest, _ = store.reconcile(current)
    stale = replace(current, hostname='obsolete', platform='cisco_xr',
                    management_ip='192.0.2.99',
                    last_successful_collection=current.last_successful_collection + timedelta(seconds=offset),
                    last_collection_attempt=current.last_collection_attempt + timedelta(seconds=offset))
    returned, _ = store.reconcile(stale)
    assert returned == store.contexts()[0]
    assert returned.hostname == latest.hostname
    assert returned.platform == latest.platform
    assert returned.management_ip == latest.management_ip
    assert returned.last_successful_collection == latest.last_successful_collection


@pytest.mark.parametrize('kind', ['older', 'equal', 'newer_failure'])
def test_resolver_rejects_superseded_context_before_capability_use(database, kind):
    from datetime import timedelta
    from orbitflow.inventory.resolver import DeviceInventoryResolver, SupersededInventoryError

    class Runner:
        prompt = 'edge#'
        closed = False
        def run_command(self, command, timeout=10):
            return {'show version': 'Cisco IOS Software, Version 15.2\nedge uptime is 4 days\nWS-C3750X',
                    'show inventory': 'NAME: chassis\nPID: WS-C3750X-48T-S, VID: V02\nSN: TESTSERIAL'}[command]
        def close(self):
            self.closed = True

    store = SqliteInventoryStore(database)
    now = context().last_successful_collection
    runner = Runner()
    resolver = DeviceInventoryResolver(store, clock=lambda: now, runner_factory=lambda _: runner)
    first = resolver.resolve(object(), management_ip='192.0.2.1')
    if kind == 'newer_failure':
        store.record_failure(first.management_ip, now + timedelta(seconds=2), 'private')
        capture_time = now + timedelta(seconds=1)
    else:
        later = now + timedelta(seconds=2)
        store.reconcile(replace(first, hostname='current', platform='cisco_xr',
                                management_ip='192.0.2.2', last_successful_collection=later,
                                last_collection_attempt=later))
        capture_time = later if kind == 'equal' else now + timedelta(seconds=1)
    resolver._clock = lambda: capture_time
    runner.closed = False
    with pytest.raises(SupersededInventoryError, match='recollection required'):
        resolver.resolve(object(), management_ip='192.0.2.1')
    assert runner.closed
    saved = store.contexts()[0]
    if kind == 'newer_failure':
        assert saved.last_collection_attempt == now + timedelta(seconds=2)
        assert saved.collection_status == 'failed'
    else:
        assert saved.hostname == 'current'
        assert saved.platform == 'cisco_xr'
        assert saved.management_ip == '192.0.2.2'
        assert saved.collection_status == 'success'
    with database.engine.connect() as connection:
        # Supersession is not a failed device collection and adds no failure attempt.
        failures = connection.exec_driver_sql(
            "SELECT count(*) FROM inventory_attempts WHERE status='failed'").scalar_one()
        assert failures == (1 if kind == 'newer_failure' else 0)


def test_job_outcome_migration_preserves_existing_queue(tmp_path):
    from pathlib import Path
    from alembic import command
    from alembic.config import Config
    from orbitflow.backend import database as module
    from orbitflow.backend.jobs import InventoryJobs
    db = ApplicationDatabase(tmp_path / 'upgrade.db')
    try:
        with db.transaction() as connection:
            config = Config()
            config.set_main_option('script_location', str(Path(module.__file__).parent / 'migrations'))
            config.attributes['connection'] = connection
            command.upgrade(config, '0004_workbook')
            connection.exec_driver_sql('INSERT INTO inventory_jobs VALUES (?, ?, ?, ?, ?, ?)',
                ('historical', 'admin', '["192.0.2.1"]', 'interrupted', '/retained/run', '2026-11-14'))
        db.initialize()
        result = InventoryJobs(db, tmp_path / 'absent.xlsx').get('historical')
        assert result['state'] == 'interrupted'
        assert result['run_path'] == '/retained/run'
        assert result['outcomes'] == [] and result['error_category'] is None
        db.initialize()
        assert InventoryJobs(db, tmp_path / 'absent.xlsx').get('historical') == result
    finally:
        db.close()


def test_openapi_authentication_contract_and_factory_limits(database):
    schema=create_app(database).openapi()
    assert schema['components']['securitySchemes']['SessionCookie']['name']=='__Host-orbitflow'
    assert schema['paths']['/api/v1/auth/login']['post']['security']==[]
    assert schema['paths']['/api/v1/targets/{management_ip}']['put']['security']==[{'SessionCookie':[],'CSRFToken':[]}]
    with pytest.raises(ValueError):create_app(database,max_active_requests=0)
    with pytest.raises(ValueError):create_app(database,body_read_timeout=float('nan'))
