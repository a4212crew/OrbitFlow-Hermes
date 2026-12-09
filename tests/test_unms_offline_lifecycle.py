"""Native private-path subprocess lifecycle; no ACL changes or privacy mocks."""
from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import pytest
from test_unms_validation import inventory
from test_secrets_config import metadata


def command(args, *, fixture=False):
    entry = [str(Path(__file__).with_name('unms_offline_runner.py'))] if fixture else ['-m', 'orbitflow.integrations.unms.cli']
    result = subprocess.run([sys.executable, '-B', *entry, *map(str, args)], capture_output=True, text=True, timeout=80)
    assert 'NONCONFIDENTIAL-API-SENTINEL' not in result.stdout + result.stderr
    assert 'NONCONFIDENTIAL-CF-SENTINEL' not in result.stdout + result.stderr
    assert result.returncode == 0, result.stdout + result.stderr
    return json.loads(result.stdout)


def test_real_spawn_collect_preview_promote_all_queries_cleanup(tmp_path):
    from orbitflow.integrations.unms.privacy import private_path, StageError
    from orbitflow.integrations.unms.validation import Coverage, keys
    from orbitflow.secrets.config import save
    from orbitflow.backend.database import ApplicationDatabase
    try:
        private_path(tmp_path)
    except StageError as error:
        pytest.skip('NOT VERIFIED: native private-path fixture unavailable; no ACL weakening: ' + str(error))
    bindings = tmp_path / 'secret-bindings.toml'
    save(metadata(), bindings)
    source = tmp_path / 'source.json'
    coverage = Coverage('https://synthetic.invalid', 'synthetic-1', 'v', 'synthetic-export', 'synthetic-review', ('unknown',), keys(inventory()))
    source.write_text(json.dumps(dict(version=2, source_id='s', origin='https://synthetic.invalid', visibility='v',
        bindings_path=str(bindings), binding='unms', coverage=asdict(coverage))), encoding='utf-8')
    if os.name == 'posix': source.chmod(0o600)
    private_path(source)
    root = tmp_path / 'stages'
    root.mkdir(mode=0o700)
    database_path = tmp_path / 'application.db'
    database = ApplicationDatabase(database_path, pooled=False)
    database.initialize()
    database.close()
    if os.name == 'posix': database_path.chmod(0o600)
    before = hashlib.sha256(database_path.read_bytes()).hexdigest()
    collected = command(['collect', '--config', source, '--stage-root', root, '--retain-stage'], fixture=True)
    assert hashlib.sha256(database_path.read_bytes()).hexdigest() == before
    stage = collected['stage_path']
    # All following operations use the real CLI WITHOUT fake backend loading.
    previewed = command(['preview', '--stage', stage])
    assert previewed['digest'] == collected['digest']
    receipt = command(['promote', '--config', source, '--stage', stage, '--database', database_path])
    assert not Path(stage).parent.exists()
    for kind in ('sites', 'devices', 'interfaces', 'links', 'run-summary'):
        command(['query', '--database', database_path, '--source', 's', '--kind', kind])
    assert 'NONCONFIDENTIAL-API-SENTINEL'.encode() not in database_path.read_bytes()
    assert receipt


def test_query_preview_missing_paths_never_create_database(tmp_path):
    for args in (['query', '--database', tmp_path / 'missing.db', '--source', 's', '--kind', 'devices'],
                 ['preview', '--stage', tmp_path / 'missing-stage.db']):
        result = subprocess.run([sys.executable, '-B', '-m', 'orbitflow.integrations.unms.cli', *map(str,args)],
                                capture_output=True, text=True, timeout=20)
        assert result.returncode == 1
        assert not list(tmp_path.iterdir())
