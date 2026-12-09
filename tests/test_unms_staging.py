"""Disposable synthetic stages only; mocks qualify policy, not live storage."""
from dataclasses import asdict
from pathlib import Path
import sqlite3
import pytest
from test_unms_validation import inventory


def test_sealed_stage_roundtrip_tamper_and_cleanup(tmp_path, monkeypatch):
    from orbitflow.integrations.unms import staging
    from orbitflow.integrations.unms.validation import Coverage, keys
    monkeypatch.setattr(staging, 'private_path', lambda path: None)  # synthetic filesystem only
    data = inventory()
    coverage = Coverage('https://synthetic.invalid', 'synthetic-1', 'v', 'export', 'review', ('unknown',), keys(data))
    with staging.Stage.create(tmp_path, source_id='synthetic', origin=coverage.origin,
                              visibility='v', expected_head=None) as stage:
        stage.seal(data, coverage, stable=True)
        frozen = stage.read()
        assert frozen['validation']['eligible']
        assert frozen['data'] == data
        assert frozen['coverage'] == asdict(coverage) | {'interface_families': ['unknown']}
        path = stage.path
        c = sqlite3.connect(path)
        try:
            with c:
                c.execute("UPDATE staged_records SET payload='{}'")
        finally:
            c.close()
        with pytest.raises(staging.StageError, match='digest'):
            stage.read()
    assert not path.exists()
    assert not path.parent.exists()


def test_stage_link_and_unqualified_privacy_fail_before_write(tmp_path, monkeypatch):
    from orbitflow.integrations.unms import staging
    def reject(path):
        raise staging.StageError('private storage unqualified')
    monkeypatch.setattr(staging, 'private_path', reject)
    with pytest.raises(staging.StageError, match='unqualified'):
        staging.Stage.create(tmp_path, source_id='s', origin='https://synthetic.invalid', visibility='v', expected_head=None)
    assert not list(tmp_path.iterdir())


def test_stage_budgets_reparse_and_cleanup_fail_closed(tmp_path, monkeypatch):
    from orbitflow.integrations.unms import staging, privacy
    from types import SimpleNamespace
    monkeypatch.setattr(staging, 'private_path', lambda path: None)
    monkeypatch.setattr(staging, 'MAX_DATA_BYTES', 10)
    with staging.Stage.create(tmp_path, source_id='s', origin='https://synthetic.invalid', visibility='v', expected_head=None) as stage:
        with pytest.raises(staging.StageError, match='budget'):
            stage.seal(inventory(), None, stable=True)
    original = Path.lstat
    def reparse(path):
        info = original(path)
        return SimpleNamespace(st_mode=info.st_mode, st_file_attributes=0x400)
    monkeypatch.setattr(Path, 'lstat', reparse)
    with pytest.raises(staging.StageError, match='reparse'):
        privacy.link_free(tmp_path)


def test_unknown_cleanup_file_not_deleted(tmp_path, monkeypatch):
    from orbitflow.integrations.unms import staging
    monkeypatch.setattr(staging, 'private_path', lambda path: None)
    stage = staging.Stage.create(tmp_path, source_id='s', origin='https://synthetic.invalid', visibility='v', expected_head=None)
    unknown = stage.path.parent / 'unrelated'
    unknown.write_bytes(b'synthetic')
    with pytest.raises(staging.StageError, match='unknown'):
        stage.close()
    assert unknown.read_bytes() == b'synthetic'
    assert stage.path.exists()
    unknown.unlink()
    stage.close()


def test_expired_inactive_stage_cleanup_and_active_lease_refusal(tmp_path, monkeypatch):
    from orbitflow.integrations.unms import staging
    from datetime import datetime, timezone, timedelta
    monkeypatch.setattr(staging, 'private_path', lambda path: None)
    past = (datetime.now(timezone.utc) - timedelta(hours=25)).isoformat()
    monkeypatch.setattr(staging, 'now', lambda: past)
    stage = staging.Stage.create(tmp_path, source_id='s', origin='https://synthetic.invalid', visibility='v', expected_head=None)
    stage.seal(inventory(), None, stable=True)
    with pytest.raises(staging.StageError, match='active'):
        stage.cleanup_expired()
    monkeypatch.setattr(staging, 'process_active', lambda pid: False)  # synthetic expired lease only
    path = stage.path
    assert stage.cleanup_expired()
    assert not path.parent.exists()


def test_aggregate_staging_quota_blocks_new_run(tmp_path, monkeypatch):
    from orbitflow.integrations.unms import staging
    monkeypatch.setattr(staging, 'private_path', lambda path: None)
    with staging.Stage.create(tmp_path, source_id='s', origin='https://synthetic.invalid', visibility='v', expected_head=None) as stage:
        stage.seal(inventory(), None, stable=True)
        monkeypatch.setattr(staging, 'MAX_STAGE_BYTES', stage.path.stat().st_size + 1)
        with pytest.raises(staging.StageError, match='aggregate'):
            staging.Stage.create(tmp_path, source_id='s', origin='https://synthetic.invalid', visibility='v', expected_head=None)


def test_unqualified_stage_preview_is_not_eligible(tmp_path, monkeypatch):
    from orbitflow.integrations.unms import staging
    monkeypatch.setattr(staging, 'private_path', lambda path: None)
    with staging.Stage.create(tmp_path, source_id='s', origin='https://synthetic.invalid', visibility='v', expected_head=None) as stage:
        stage.seal(inventory(), None, stable=True)
        assert not stage.read()['validation']['eligible']
