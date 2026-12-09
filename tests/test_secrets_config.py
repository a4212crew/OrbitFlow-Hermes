"""Only nonconfidential synthetic metadata/store fixtures are used here."""
from copy import deepcopy
import pytest
from test_secrets_bitwarden import ORG, PROJECT, ID


def metadata():
    return {'version': 1, 'installation_id': ID, 'connections': {'primary': {
        'provider': 'bitwarden-sdk', 'region': 'us', 'organization_id': ORG,
        'project_id': PROJECT, 'backend': 'windows-credential-manager',
        'reference': ID}}, 'bindings': {'unms': {'connection': 'primary', 'name': ' exact name '}}}


def test_metadata_round_trip_preserves_literal_name_and_rejects_secret_fields(tmp_path, monkeypatch):
    from orbitflow.secrets import config
    monkeypatch.setattr(config, 'private_path', lambda path: path)
    path = tmp_path / 'secret-bindings.toml'
    config.save(metadata(), path)
    assert config.load(path) == metadata()
    old = path.read_bytes()
    bad = metadata()
    bad['connections']['primary']['token'] = 'synthetic-never-write'
    with pytest.raises(Exception): config.save(bad, path)
    assert path.read_bytes() == old


def test_failed_atomic_replace_preserves_metadata(tmp_path, monkeypatch):
    from orbitflow.secrets import config
    monkeypatch.setattr(config, 'private_path', lambda path: path)
    path = tmp_path / 'secret-bindings.toml'
    config.save(metadata(), path)
    old = path.read_bytes()
    monkeypatch.setattr(config.os, 'replace', lambda *args: (_ for _ in ()).throw(OSError('synthetic')))
    changed = metadata()
    changed['bindings']['unms']['name'] = 'different'
    with pytest.raises(Exception): config.save(changed, path)
    assert path.read_bytes() == old
    assert list(tmp_path.iterdir()) == [path]


def test_oversized_metadata_cannot_replace_a_loadable_binding(tmp_path, monkeypatch):
    from orbitflow.secrets import config
    monkeypatch.setattr(config, 'private_path', lambda path: path)
    path = tmp_path / 'secret-bindings.toml'
    config.save(metadata(), path)
    previous = path.read_bytes()
    oversized = metadata()
    oversized['bindings']['unms']['name'] = 'x' * (1024 * 1024)
    with pytest.raises(Exception): config.save(oversized, path)
    assert path.read_bytes() == previous
