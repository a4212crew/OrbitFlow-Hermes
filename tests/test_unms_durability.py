"""Synthetic durability, snapshot, failure, backup and source identity evidence."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
import multiprocessing
import os
import sqlite3
import threading

import pytest
from test_unms_sync import app, synthetic_stage
from test_unms_validation import inventory


def test_physical_data_unchanged_and_backup_restores_new_path(app, synthetic_stage, tmp_path):
    from orbitflow.inventory.sqlite_store import SqliteInventoryStore
    from test_backend_foundation import context
    from orbitflow.backend.maintenance import backup, restore, MaintenanceError
    from orbitflow.backend.database import ApplicationDatabase
    from orbitflow.integrations.unms.sync import promote
    store = SqliteInventoryStore(app)
    physical, _ = store.reconcile(context())
    before = store.contexts()
    with synthetic_stage() as stage:
        receipt = promote(app, stage)
    assert store.contexts() == before
    with app.transaction() as c:
        c.exec_driver_sql('INSERT INTO unms_manual VALUES(?,?,?,?,?)', ('s', 'devices', '["d"]', 'manual preserved', physical.device_id))
    folder = backup(app, tmp_path / 'synthetic-backup')
    target = tmp_path / 'new-restored.db'
    restore(folder, target)
    restored = ApplicationDatabase(target, pooled=False)
    try:
        with restored.engine.connect() as c:
            assert c.exec_driver_sql('SELECT run_id FROM unms_heads').scalar() == receipt['run_id']
            assert c.exec_driver_sql('SELECT note FROM unms_manual').scalar() == 'manual preserved'
            assert c.exec_driver_sql('PRAGMA integrity_check').scalar() == 'ok'
            assert not c.exec_driver_sql('PRAGMA foreign_key_check').all()
        assert SqliteInventoryStore(restored).contexts() == before
        with pytest.raises(MaintenanceError):
            restore(folder, target)
    finally:
        restored.close()


def test_competing_runs_exactly_one_wins(app, synthetic_stage):
    from orbitflow.integrations.unms.sync import promote, PromotionError
    with synthetic_stage() as a, synthetic_stage() as b:
        def run(stage):
            try:
                return promote(app, stage)['run_id']
            except PromotionError:
                return 'stale'
        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(run, (a, b)))
    assert results.count('stale') == 1
    with app.engine.connect() as c:
        assert c.exec_driver_sql('SELECT COUNT(*) FROM unms_runs').scalar() == 1


def test_readers_cannot_see_uncommitted_mixed_generation(app, synthetic_stage, monkeypatch):
    from orbitflow.integrations.unms import queries
    from orbitflow.integrations.unms.sync import promote
    monkeypatch.setattr(queries, 'private_path', lambda path: None)
    with synthetic_stage() as first:
        old = promote(app, first)
    changed = inventory()
    changed['devices'][0]['identification']['displayName'] = 'BCS-NEW'
    reached, release = threading.Event(), threading.Event()
    def hold(phase):
        if phase == 'head':
            reached.set()
            assert release.wait(10)
    with synthetic_stage(changed, old['run_id']) as second:
        with ThreadPoolExecutor(max_workers=1) as executor:
            future = executor.submit(promote, app, second, fault=hold)
            try:
                assert reached.wait(10)
                snapshot = queries.query(app.path, 's', 'devices')
                assert snapshot['source_head'] == old['run_id']
                assert snapshot['rows'][0]['payload']['identification']['displayName'] == 'BCS-D'
            finally:
                release.set()
            new = future.result()
    snapshot = queries.query(app.path, 's', 'devices')
    assert snapshot['source_head'] == new['run_id']
    assert snapshot['rows'][0]['payload']['identification']['displayName'] == 'BCS-NEW'


def _crash_child(database_path, stage_path, after_commit):
    from orbitflow.backend.database import ApplicationDatabase
    from orbitflow.integrations.unms import staging
    from orbitflow.integrations.unms.sync import promote
    staging.private_path = lambda path: None  # only synthetic fixture paths from this test
    database = ApplicationDatabase(database_path, pooled=False)
    def crash(phase):
        if phase == 'head' and not after_commit:
            os._exit(23)
    promote(database, staging.Stage(stage_path), fault=crash)
    os._exit(24)


@pytest.mark.parametrize('after_commit', [False, True])
def test_process_crash_truth_and_receipt_replay(app, synthetic_stage, after_commit):
    from orbitflow.integrations.unms.collector import _child_environment
    from orbitflow.integrations.unms.sync import promote
    with synthetic_stage() as stage:
        child = multiprocessing.get_context('spawn').Process(target=_crash_child, args=(str(app.path), str(stage.path), after_commit))
        try:
            with _child_environment():
                child.start()
            child.join(15)
            assert not child.is_alive()
            assert child.exitcode == (24 if after_commit else 23)
            with app.engine.connect() as c:
                assert c.exec_driver_sql('SELECT COUNT(*) FROM unms_runs').scalar() == int(after_commit)
            receipt = promote(app, stage)
            assert receipt['run_id'] == stage.read()['run_id']
            with app.engine.connect() as c:
                assert c.exec_driver_sql('SELECT COUNT(*) FROM unms_runs').scalar() == 1
        finally:
            if child.is_alive():
                child.terminate()
                child.join(5)
            child.close()


def test_real_sqlite_full_and_audit_trigger_failure_no_partial_state(app, synthetic_stage):
    from sqlalchemy import event
    from sqlalchemy.exc import DBAPIError
    from orbitflow.integrations.unms.sync import promote
    with app.transaction() as c:
        c.exec_driver_sql("CREATE TRIGGER synthetic_audit_failure BEFORE INSERT ON unms_history BEGIN SELECT RAISE(ABORT,'synthetic audit unavailable'); END")
    with synthetic_stage() as stage:
        with pytest.raises(DBAPIError):
            promote(app, stage)
    with app.transaction() as c:
        assert c.exec_driver_sql('SELECT COUNT(*) FROM unms_sources').scalar() == 0
        c.exec_driver_sql('DROP TRIGGER synthetic_audit_failure')
    def restrict(connection, _):
        pages = connection.execute('PRAGMA page_count').fetchone()[0]
        connection.execute('PRAGMA max_page_count=' + str(pages))
    event.listen(app.engine, 'connect', restrict)
    data = inventory()
    data['devices'][0]['identification']['displayName'] = 'BCS-' + 'X' * 1000000
    with synthetic_stage(data) as stage:
        with pytest.raises(DBAPIError, match='full'):
            promote(app, stage)
    event.remove(app.engine, 'connect', restrict)
    with app.engine.connect() as c:
        assert c.exec_driver_sql('SELECT COUNT(*) FROM unms_runs').scalar() == 0
        assert c.exec_driver_sql('SELECT COUNT(*) FROM unms_heads').scalar() == 0


def test_shared_application_audit_failure_rolls_back_generation(app, synthetic_stage, monkeypatch):
    from orbitflow.integrations.unms.sync import promote
    from orbitflow.backend import security
    def unavailable(*args, **kwargs):
        raise OSError('synthetic application audit failure')
    monkeypatch.setattr(security, 'audit', unavailable)
    with synthetic_stage() as stage:
        with pytest.raises(OSError, match='audit'):
            promote(app, stage)
    with app.engine.connect() as c:
        assert c.exec_driver_sql('SELECT COUNT(*) FROM unms_runs').scalar() == 0
        assert c.exec_driver_sql('SELECT COUNT(*) FROM unms_heads').scalar() == 0


def test_real_writer_lock_is_bounded_without_partial_state(app, synthetic_stage):
    from sqlalchemy import event
    from sqlalchemy.exc import DBAPIError
    from orbitflow.integrations.unms.sync import promote
    def bound(connection, _):
        connection.execute('PRAGMA busy_timeout=50')
    event.listen(app.engine, 'connect', bound)
    with closing(sqlite3.connect(app.path)) as lock:
        lock.execute('BEGIN IMMEDIATE')
        with synthetic_stage() as stage:
            with pytest.raises(DBAPIError, match='locked'):
                promote(app, stage)
        lock.rollback()
    event.remove(app.engine, 'connect', bound)
    with app.engine.connect() as c:
        assert c.exec_driver_sql('SELECT COUNT(*) FROM unms_runs').scalar() == 0
