"""Canonical collection defaults and explicit historical JSON compatibility."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
import json

import pytest

from orbitflow.inventory import open_inventory_store, JsonInventoryStore, SqliteInventoryStore
from orbitflow.backend.api import create_app
from orbitflow.backend.database import ApplicationDatabase
from orbitflow.backend.security import bootstrap
from test_inventory_refresh import (NOW, BEFORE, CONFIG, seed, setup_network,
                                    input_file, target, sheets)


def canonical_path(tmp_path):
    return tmp_path / 'data/application/orbitflow.db'


def test_initialization_is_empty_then_live_success_reuses_only_verified_id(tmp_path):
    legacy = JsonInventoryStore(tmp_path / 'data/inventory/inventory.json', id_factory=lambda: 'historic-device')
    old = seed(legacy, '192.0.2.1', 'serial')
    snapshot = legacy.path.read_bytes()
    store = open_inventory_store(canonical_path(tmp_path))
    assert isinstance(store, SqliteInventoryStore)
    assert store.contexts() == ()
    store.record_failure('192.0.2.1', NOW, 'sensitive')
    assert store.contexts() == ()  # Failure is never a historical backfill.
    fresh = replace(old, device_id='', hostname='fresh-name', management_ip='192.0.2.2',
                    last_collection_attempt=NOW, last_successful_collection=NOW)
    saved, events = store.reconcile(fresh)
    assert saved.device_id == old.device_id
    assert saved.hostname == 'fresh-name'
    assert saved.observed_management_ips == ('192.0.2.2',)
    assert events == ('historical_identity_reused',)
    assert legacy.path.read_bytes() == snapshot
    assert open_inventory_store(canonical_path(tmp_path), writable=False).contexts() == (saved,)


def test_no_hostname_or_ip_based_historical_adoption(tmp_path):
    legacy = JsonInventoryStore(tmp_path / 'data/inventory/inventory.json')
    old = seed(legacy, '192.0.2.1', 'serial')
    for observed in (replace(old, serial_number=''), replace(old, serial_number='replacement'),
                     replace(old, vendor='Huawei')):
        store = open_inventory_store(tmp_path / (observed.serial_number + observed.vendor + '.db'))
        store.legacy_identity_path = legacy.path
        saved, _ = store.reconcile(replace(observed, last_successful_collection=NOW, last_collection_attempt=NOW))
        assert saved.device_id != old.device_id


def test_ambiguous_legacy_serial_and_conflicting_id_fail_closed(tmp_path):
    legacy = JsonInventoryStore(tmp_path / 'data/inventory/inventory.json')
    old = seed(legacy, '192.0.2.1', 'serial')
    raw = json.loads(legacy.path.read_text())
    duplicate = dict(raw['devices'][old.device_id], device_id='duplicate')
    raw['devices']['duplicate'] = duplicate
    legacy.path.write_text(json.dumps(raw))
    store = open_inventory_store(canonical_path(tmp_path))
    with pytest.raises(ValueError, match='Ambiguous historical'):
        store.reconcile(old)
    assert store.contexts() == ()
    del raw['devices']['duplicate']
    legacy.path.write_text(json.dumps(raw))
    store._id_factory = lambda: old.device_id
    store.reconcile(replace(old, vendor='Other', serial_number='other'))
    with pytest.raises(ValueError, match='Conflicting historical'):
        store.reconcile(old)
    assert len(store.contexts()) == 1


def test_explicit_json_paths_preserve_original_format_and_ids(tmp_path):
    path = tmp_path / 'custom/historical.json'
    store = open_inventory_store(path)
    assert isinstance(store, JsonInventoryStore)
    old = seed(store, '192.0.2.1', 'serial')
    fresh, _ = open_inventory_store(path).reconcile(replace(old, last_successful_collection=NOW))
    assert fresh.device_id == old.device_id
    assert json.loads(path.read_text())['schema_version'] == 1
    assert not canonical_path(tmp_path).exists()


def test_offline_read_never_creates_database_or_migrates(tmp_path):
    path = canonical_path(tmp_path)
    with pytest.raises(FileNotFoundError):
        open_inventory_store(path, writable=False)
    assert not path.parent.exists()
    store = open_inventory_store(path)
    before = path.read_bytes()
    assert open_inventory_store(path, writable=False).contexts() == ()
    assert path.read_bytes() == before
    assert store.database.engine.pool.__class__.__name__ == 'NullPool'


def test_concurrent_canonical_writes_keep_one_serial_identity(tmp_path):
    path = canonical_path(tmp_path)
    store = open_inventory_store(path)
    legacy = JsonInventoryStore(tmp_path / 'legacy.json')
    old = seed(legacy, '192.0.2.1', 'serial')
    def collect(position):
        return store.reconcile(replace(old, management_ip=f'192.0.2.{position}',
            last_collection_attempt=NOW+timedelta(seconds=position),
            last_successful_collection=NOW+timedelta(seconds=position)))[0].device_id
    with ThreadPoolExecutor(max_workers=6) as pool:
        ids = list(pool.map(collect, range(1, 20)))
    assert len(set(ids)) == 1
    assert len(store.contexts()) == 1
    assert store.contexts()[0].last_successful_collection == NOW+timedelta(seconds=19)


def test_real_refresh_cli_default_publishes_new_facts_to_saved_http(tmp_path, monkeypatch):
    import asyncio
    import httpx
    from scripts import device_inventory_refresh as command
    from test_inventory_refresh import COMMAND_ARGS
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(command, 'TransportConfig', lambda **kw: CONFIG)
    legacy = JsonInventoryStore('data/inventory/inventory.json')
    old = seed(legacy, '192.0.2.1', 'SERIAL1')
    omitted = seed(legacy, '192.0.2.9', 'SERIAL9')
    snapshot = legacy.path.read_bytes()
    setup_network(monkeypatch, {'192.0.2.2': ('SERIAL1', 'new-router'), '192.0.2.3': 'connect-failure'})
    source = input_file(tmp_path, [target('192.0.2.2'), target('192.0.2.3')])
    output = command.main([str(source), *COMMAND_ARGS])
    rows = sheets(output)
    assert len(rows['Inventory']) == 1
    assert rows['Inventory'][0]['device_id'] == old.device_id
    assert rows['Inventory'][0]['hostname'] == 'new-router'
    assert omitted.device_id not in [item['device_id'] for item in rows['Inventory']]
    assert legacy.path.read_bytes() == snapshot
    database = ApplicationDatabase('data/application/orbitflow.db')
    try:
        bootstrap(database, 'admin', 'fixture-password')
        app = create_app(database, secure_cookies=False, log_root=tmp_path/'logs')
        async def check():
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as client:
                assert (await client.post('/api/v1/auth/login', json={'username':'admin','password':'fixture-password'})).status_code == 200
                response = await client.get('/api/v1/devices/'+old.device_id)
                assert response.status_code == 200
                assert response.json()['hostname'] == 'new-router'
        from test_backend_events import run_scenario
        run_scenario(check)
    finally:
        database.close()


def test_reporting_uses_real_resolver_and_canonical_store(tmp_path, monkeypatch):
    from io import StringIO
    from unittest.mock import Mock
    from orbitflow import reporting
    from orbitflow.transport import DeviceSession
    from test_cli_lifecycle import Channel
    monkeypatch.chdir(tmp_path)
    channel = Channel('router#', {'': '', 'terminal length 0': '',
        'show version': 'Cisco IOS Software, Version 15.2\nrouter uptime is 4 days\nWS-C3750X',
        'show inventory': 'NAME: chassis\nPID: WS-C3750X, VID: V02\nSN: SERIAL1'})
    session = DeviceSession(Mock(invoke_shell=Mock(return_value=channel)), lambda: None)
    monkeypatch.setattr(reporting, 'connect_device', lambda *a, **kw: session)
    monkeypatch.setattr(reporting, 'InterfaceService', lambda: Mock(collect=lambda *a, **kw: []))
    monkeypatch.setattr(reporting, 'VlanService', lambda: Mock(collect=lambda *a, **kw: None))
    monkeypatch.setattr(reporting, 'AggregationService', lambda: Mock(collect=lambda *a, **kw: None))
    output = reporting.run_report([{'management_ip':'192.0.2.1', 'username':'fixture-user', 'password':'fixture-password'}],
        CONFIG, reports_dir=tmp_path/'reports', spool_root=tmp_path/'runs', log_root=tmp_path/'logs', output=StringIO())
    assert output.is_file()
    saved = open_inventory_store(writable=False).contexts()
    assert len(saved) == 1 and saved[0].serial_number == 'SERIAL1'
    assert saved[0].hostname == 'router'
    assert not Path('data/inventory/inventory.json').exists()
