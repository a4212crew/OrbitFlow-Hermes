"""Durable HTTP submission retry receipts, entirely offline."""
import asyncio
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest

from orbitflow.backend.api import create_app
from orbitflow.backend.database import ApplicationDatabase
from orbitflow.backend.jobs import InventoryJobs, SubmissionConflict
from orbitflow.backend.security import bootstrap
from orbitflow.backend.workbook import WorkbookTargets


@pytest.fixture
def queue(tmp_path):
    db = ApplicationDatabase(tmp_path / 'app.db')
    db.initialize()
    workbook = tmp_path / 'devices.xlsx'
    targets = WorkbookTargets(db, workbook)
    for ip in ('192.0.2.1', '192.0.2.2'):
        targets.put('fixture', ip, 'fixture-user', 'fixture-password')
    yield InventoryJobs(db, workbook), targets
    db.close()


def test_concurrent_retries_restart_and_deleted_membership(queue):
    jobs, targets = queue
    def submit(_):
        return jobs.submit('actor', ['192.0.2.1'], idempotency_key='retry-key')
    with ThreadPoolExecutor(max_workers=8) as pool:
        ids = list(pool.map(submit, range(16)))
    assert len(set(ids)) == 1
    targets.delete('fixture', '192.0.2.1')
    jobs.database.initialize()
    restarted = InventoryJobs(jobs.database, jobs.workbook)
    assert restarted.submit('actor', ['192.0.2.1'], idempotency_key='retry-key') == ids[0]
    assert len(jobs.events(ids[0])) == 1
    with jobs.database.engine.connect() as connection:
        assert connection.exec_driver_sql("SELECT count(*) FROM audit_events WHERE action='inventory_refresh_queued'").scalar_one() == 1
        assert connection.exec_driver_sql('SELECT count(*) FROM inventory_jobs').scalar_one() == 1
        assert connection.exec_driver_sql('SELECT key_digest FROM inventory_submission_keys').scalar_one() != 'retry-key'


def test_order_conflict_actor_isolation_and_unkeyed_behavior(queue):
    jobs, _ = queue
    ips = ['192.0.2.1', '192.0.2.2']
    original = jobs.submit('one', ips, idempotency_key='key')
    with pytest.raises(SubmissionConflict):
        jobs.submit('one', ips[::-1], idempotency_key='key')
    assert jobs.submit('two', ips, idempotency_key='key') != original
    assert jobs.submit('one', ips) != jobs.submit('one', ips)


@pytest.mark.parametrize('key', ['', 'a' * 129, 'contains space', 'nonascii-ø', 'line\nbreak'])
def test_invalid_keys_do_not_queue(queue, key):
    jobs, _ = queue
    with pytest.raises(ValueError, match='idempotency'):
        jobs.submit('one', ['192.0.2.1'], idempotency_key=key)
    with jobs.database.engine.connect() as connection:
        assert connection.exec_driver_sql('SELECT count(*) FROM inventory_jobs').scalar_one() == 0


def test_audit_failure_rolls_back_receipt_and_job(queue):
    jobs, _ = queue
    with jobs.database.transaction() as connection:
        connection.exec_driver_sql("CREATE TRIGGER deny_queue BEFORE INSERT ON audit_events WHEN NEW.action='inventory_refresh_queued' BEGIN SELECT RAISE(ABORT, 'unavailable'); END")
    with pytest.raises(Exception):
        jobs.submit('one', ['192.0.2.1'], idempotency_key='key')
    with jobs.database.engine.connect() as connection:
        for table in ('inventory_jobs', 'inventory_submission_keys', 'inventory_job_events'):
            assert connection.exec_driver_sql(f'SELECT count(*) FROM {table}').scalar_one() == 0


def test_http_retry_requires_auth_csrf_and_has_typed_conflict(queue, tmp_path):
    jobs, _ = queue
    bootstrap(jobs.database, 'admin', 'fixture-password')
    app = create_app(jobs.database, workbook=jobs.workbook, secure_cookies=False, log_root=tmp_path / 'logs')
    async def scenario():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as client:
            url = '/api/v1/inventory-refresh-jobs'
            body = {'management_ips': ['192.0.2.1']}
            assert (await client.post(url, json=body)).status_code == 401
            login = await client.post('/api/v1/auth/login', json={'username': 'admin', 'password': 'fixture-password'})
            assert (await client.post(url, json=body, headers={'Idempotency-Key': 'key'})).status_code == 403
            headers = {'X-CSRF-Token': login.json()['csrf_token'], 'Idempotency-Key': 'key'}
            first = await client.post(url, json=body, headers=headers)
            second = await client.post(url, json=body, headers=headers)
            assert first.status_code == second.status_code == 202
            assert first.json()['job_id'] == second.json()['job_id']
            conflict = await client.post(url, json={'management_ips': ['192.0.2.2']}, headers=headers)
            assert conflict.status_code == 409
            assert 'IDEMPOTENCY_CONFLICT' in conflict.text
    from test_backend_events import run_scenario
    run_scenario(scenario)


def test_receipt_survives_terminal_state_and_full_queue(queue):
    jobs, _ = queue
    original = jobs.submit('one', ['192.0.2.1'], idempotency_key='key')
    with jobs.database.transaction() as connection:
        connection.exec_driver_sql("UPDATE inventory_jobs SET state='interrupted' WHERE job_id=?", (original,))
        for position in range(100):
            connection.exec_driver_sql("INSERT INTO inventory_jobs(job_id,actor_id,targets,state,created_at) VALUES (?, 'one', '[\"192.0.2.1\"]', 'queued', 'fixture')", (f'full-{position}',))
    assert jobs.submit('one', ['192.0.2.1'], idempotency_key='key') == original
    assert jobs.get(original)['state'] == 'interrupted'
    from orbitflow.backend.jobs import QueueFull
    with pytest.raises(QueueFull):
        jobs.submit('one', ['192.0.2.1'], idempotency_key='new-key')


def test_upgrade_from_event_schema_preserves_queued_job(tmp_path):
    from alembic import command
    from alembic.config import Config
    from pathlib import Path
    import orbitflow.backend.database as module
    db = ApplicationDatabase(tmp_path / 'old.db')
    try:
        with db.transaction() as connection:
            config = Config()
            config.set_main_option('script_location', str(Path(module.__file__).parent / 'migrations'))
            config.attributes['connection'] = connection
            command.upgrade(config, '0006_job_events')
            connection.exec_driver_sql("INSERT INTO inventory_jobs(job_id,actor_id,targets,state,created_at) VALUES ('old','actor','[\"192.0.2.1\"]','queued','fixture')")
        db.initialize()
        jobs = InventoryJobs(db, tmp_path / 'missing.xlsx')
        assert jobs.get('old')['state'] == 'queued'
        assert len(jobs.events('old')) == 1
        with db.engine.connect() as connection:
            assert connection.exec_driver_sql('SELECT count(*) FROM inventory_submission_keys').scalar_one() == 0
    finally:
        db.close()
