"""Real spawned startup regression, synthetic metadata/configuration only."""
import json
import multiprocessing
import time
import pytest


def error_fixture(channel):
    from orbitflow.secrets import SecretError
    raise SecretError('bootstrap-locked: NONCONFIDENTIAL-SYNTHETIC-ERROR-SENTINEL')


def test_supervisor_preserves_only_allowlisted_actionable_error_code():
    from orbitflow.integrations.unms.collector import supervise, CollectionError
    with pytest.raises(CollectionError, match='^bootstrap-locked$'):
        supervise(error_fixture, (), startup_seconds=5, run_seconds=10)


def never_ready(channel):
    time.sleep(30)


def ready_then_result(channel):
    channel.send(('ready', None))
    channel.send(('result', {'ok': True}))


def native_sdk_startup(channel):
    from orbitflow.secrets.bitwarden import sdk_client
    client = sdk_client('us')
    channel.send(('ready', None))
    channel.send(('result', {'native_loaded': client is not None}))


def test_native_sdk_starts_inside_real_memory_containment():
    from orbitflow.integrations.unms.collector import supervise
    assert supervise(native_sdk_startup, (), startup_seconds=10, run_seconds=15) == {'native_loaded': True}


def test_startup_deadline_kills_and_reaps_real_spawn():
    from orbitflow.integrations.unms.collector import supervise, CollectionError
    before = {p.pid for p in multiprocessing.active_children()}
    started = time.monotonic()
    with pytest.raises(CollectionError, match='startup'):
        supervise(never_ready, (), startup_seconds=0.3, run_seconds=10)
    assert time.monotonic() - started < 8
    assert {p.pid for p in multiprocessing.active_children()} == before
    assert supervise(ready_then_result, (), startup_seconds=5, run_seconds=10) == {'ok': True}


@pytest.mark.parametrize('budget', [0, -1, 61, float('nan'), float('inf')])
def test_startup_budget_cannot_disable_or_exceed_sixty_seconds(budget):
    from orbitflow.integrations.unms.collector import supervise, CollectionError
    with pytest.raises(CollectionError, match='budget'):
        supervise(ready_then_result, (), startup_seconds=budget)


def test_new_source_configuration_no_backend_load_and_legacy_migration(tmp_path, monkeypatch):
    from orbitflow.integrations.unms import cli
    monkeypatch.setattr(cli, 'private_path', lambda path: path)
    path = tmp_path / 'source.json'
    data = dict(version=2, source_id='s', origin='https://synthetic.invalid', visibility='v',
                bindings_path=str(tmp_path / 'secret-bindings.toml'), binding='unms')
    path.write_text(json.dumps(data))
    assert cli._config(path) == data
    legacy = {k:v for k,v in data.items() if k in {'source_id','origin','visibility'}}
    legacy.update(helper_path='DO-NOT-READ', helper_sha256='0'*64, project_id='project')
    path.write_text(json.dumps(legacy))
    with pytest.raises(Exception, match='migration-required'):
        cli._config(path)
    # Credential-free promotion must still be able to validate old source identity.
    assert cli._config(path, collecting=False) == legacy


def test_linux_child_environment_keeps_only_validated_session_references(monkeypatch):
    from orbitflow.integrations.unms import collector
    from orbitflow.secrets import bootstrap
    monkeypatch.setattr(collector.sys, 'platform', 'linux')
    expected = {'HOME': '/synthetic/home', 'XDG_RUNTIME_DIR': '/run/user/123',
                'DBUS_SESSION_BUS_ADDRESS': 'unix:path=/run/user/123/bus'}
    monkeypatch.setattr(bootstrap, 'session_environment', lambda: expected)
    monkeypatch.setenv('BWS_ACCESS_TOKEN', 'synthetic-inherited-token')
    monkeypatch.setenv('HTTPS_PROXY', 'http://synthetic.invalid')
    monkeypatch.setenv('RUST_LOG', 'debug')
    import os
    with collector._child_environment():
        assert all(os.environ.get(k) == v for k,v in expected.items())
        assert not {'BWS_ACCESS_TOKEN', 'HTTPS_PROXY', 'RUST_LOG'} & os.environ.keys()
    assert os.environ['BWS_ACCESS_TOKEN'] == 'synthetic-inherited-token'
