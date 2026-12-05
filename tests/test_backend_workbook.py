"""Offline workbook administration, first use and deletion safety."""
import asyncio

import httpx
import pytest
from openpyxl import load_workbook

from orbitflow.backend.api import create_app
from orbitflow.backend.database import ApplicationDatabase
from orbitflow.backend.security import bootstrap
from orbitflow.backend.workbook import WorkbookTargets, PublicationUnknown
from orbitflow.targets import load_targets


@pytest.fixture
def targets(tmp_path):
    db = ApplicationDatabase(tmp_path / 'app.db')
    db.initialize()
    yield WorkbookTargets(db, tmp_path / 'input' / 'devices.xlsx')
    db.close()


def test_empty_bootstrap_delete_last_target_and_preserve_other_sheets(targets):
    assert targets.addresses() == [] and not targets.path.exists()
    targets.delete('admin', '192.0.2.1')
    assert not targets.path.exists()
    targets.put('admin', '192.0.2.1', 'fixture-user', 'fixture-password')
    book = load_workbook(targets.path)
    book.create_sheet('notes').append(['preserved'])
    book.save(targets.path)
    book.close()
    targets.delete('admin', '192.0.2.1')
    assert targets.addresses() == []
    assert load_targets(targets.path, allow_empty=True) == []
    with pytest.raises(ValueError, match='no device rows'):
        load_targets(targets.path)
    book = load_workbook(targets.path)
    assert book['notes']['A1'].value == 'preserved'
    book.close()
    targets.put('admin', '192.0.2.2', 'fixture-user', 'fixture-password')
    assert targets.addresses() == ['192.0.2.2']


def test_save_update_delete_flush_valid_workbooks_before_publication(targets, monkeypatch):
    from orbitflow.backend import workbook
    import os
    import stat
    original = workbook.os.fsync
    flushed = []

    def flush(descriptor):
        if stat.S_ISREG(os.fstat(descriptor).st_mode):
            original(descriptor)  # Exercise the real platform flush, not a mock success.
            flushed.append(os.fstat(descriptor).st_size)
        else:
            original(descriptor)

    monkeypatch.setattr(workbook.os, 'fsync', flush)
    targets.put('admin', '192.0.2.1', 'fixture-user', 'fixture-password')
    targets.put('admin', '192.0.2.1', 'updated-user', 'updated-password')
    assert load_targets(targets.path)[0]['username'] == 'updated-user'
    targets.delete('admin', '192.0.2.1')
    assert targets.addresses() == []
    assert len(flushed) == 3 and all(size > 0 for size in flushed)
    with targets.database.engine.connect() as connection:
        assert connection.exec_driver_sql("SELECT count(*) FROM workbook_operations WHERE state='completed'").scalar_one() == 3


def test_flush_failure_preserves_bytes_without_intent_or_replacement(targets, monkeypatch):
    from orbitflow.backend import workbook
    targets.put('admin', '192.0.2.1', 'fixture-user', 'fixture-password')
    before = targets.path.read_bytes()
    with targets.database.engine.connect() as connection:
        operations = connection.exec_driver_sql('SELECT count(*) FROM workbook_operations').scalar_one()
        events = connection.exec_driver_sql('SELECT count(*) FROM audit_events').scalar_one()
    calls = []

    def fail(descriptor):
        calls.append(descriptor)
        raise OSError('synthetic flush failure')

    def replace(*args):
        pytest.fail('Replacement must not follow a failed flush')

    monkeypatch.setattr(workbook.os, 'fsync', fail)
    monkeypatch.setattr(workbook.os, 'replace', replace)
    with pytest.raises(OSError, match='synthetic flush failure'):
        targets.delete('admin', '192.0.2.1')
    assert len(calls) == 1 and targets.path.read_bytes() == before
    assert not list(targets.path.parent.glob('.targets-*.xlsx'))
    with targets.database.engine.connect() as connection:
        assert connection.exec_driver_sql('SELECT count(*) FROM workbook_operations').scalar_one() == operations
        assert connection.exec_driver_sql('SELECT count(*) FROM audit_events').scalar_one() == events


def test_delete_audit_failure_preserves_workbook_and_membership(targets):
    targets.put('admin', '192.0.2.1', 'fixture-user', 'fixture-password')
    before = targets.path.read_bytes()
    with targets.database.transaction() as connection:
        connection.exec_driver_sql("CREATE TRIGGER reject_delete BEFORE INSERT ON audit_events WHEN NEW.action='target_delete' BEGIN SELECT RAISE(ABORT, 'audit unavailable'); END")
    with pytest.raises(Exception):
        targets.delete('admin', '192.0.2.1')
    assert targets.path.read_bytes() == before
    assert targets.addresses() == ['192.0.2.1']
    with targets.database.engine.connect() as connection:
        assert connection.exec_driver_sql("SELECT count(*) FROM workbook_operations WHERE state='prepared'").scalar_one() == 0


def test_first_publication_unknown_recovers_without_resubmitting_secrets(targets, monkeypatch):
    from orbitflow.backend import workbook
    original = workbook.audit
    def fail(connection, actor, action, resource, result='success'):
        if action == 'target_workbook_published':
            raise OSError('private')
        return original(connection, actor, action, resource, result)
    monkeypatch.setattr(workbook, 'audit', fail)
    with pytest.raises(PublicationUnknown):
        targets.put('admin', '192.0.2.1', 'fixture-user', 'fixture-password')
    assert targets.addresses() == ['192.0.2.1']
    with targets.database.engine.connect() as connection:
        assert connection.exec_driver_sql('SELECT state FROM workbook_operations').scalar_one() == 'completed'


def test_external_editor_conflict_fails_closed_without_overwriting(targets, monkeypatch):
    from orbitflow.backend import workbook
    targets.put('admin', '192.0.2.1', 'fixture-user', 'fixture-password')
    original = workbook.audit
    def edit(connection, actor, action, resource, result='success'):
        if action == 'target_workbook_prepared':
            book = load_workbook(targets.path)
            book.create_sheet('external').append(['retained'])
            book.save(targets.path)
            book.close()
        return original(connection, actor, action, resource, result)
    monkeypatch.setattr(workbook, 'audit', edit)
    with pytest.raises(ValueError, match='outside administration lock'):
        targets.delete('admin', '192.0.2.1')
    assert load_targets(targets.path)[0]['management_ip'] == '192.0.2.1'
    with pytest.raises(PublicationUnknown):
        targets.addresses()
    with pytest.raises(PublicationUnknown):
        targets.put('admin', '192.0.2.2', 'fixture-user', 'fixture-password')


def test_http_delete_requires_admin_csrf_and_returns_empty_membership(targets, tmp_path):
    bootstrap(targets.database, 'admin', 'fixture-password')
    targets.put('admin', '192.0.2.1', 'fixture-user', 'fixture-password')
    app = create_app(targets.database, workbook=targets.path, secure_cookies=False, log_root=tmp_path / 'logs')
    async def scenario():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as client:
            url = '/api/v1/targets/192.0.2.1'
            assert (await client.delete(url)).status_code == 401
            login = await client.post('/api/v1/auth/login', json={'username': 'admin', 'password': 'fixture-password'})
            assert (await client.delete(url)).status_code == 403
            headers = {'X-CSRF-Token': login.json()['csrf_token']}
            assert (await client.delete(url, headers=headers)).status_code == 204
            assert (await client.get('/api/v1/targets')).json() == {'items': []}
            assert (await client.delete(url, headers=headers)).status_code == 204
            assert (await client.delete('/api/v1/targets/not-an-ip', headers=headers)).status_code == 422
    from test_backend_events import run_scenario
    run_scenario(scenario)
