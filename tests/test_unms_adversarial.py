"""Adversarial, credential-free policy, resource, schema and collection tests."""
import json
import os
from pathlib import Path
import sqlite3
import pytest
import requests

from test_unms_client import Response, Transport, SECRET
from orbitflow.secrets import SecretValue


@pytest.mark.parametrize('sddl,accepted', [
    ('O:S-1-5-21-1D:P(A;OICI;FA;;;SY)(A;OICI;FA;;;BA)(A;OICI;FA;;;S-1-5-21-1)', True),
    ('O:S-1-5-21-1D:(A;OICI;FR;;;WD)', False),
    ('D:NO_ACCESS_CONTROL', False), ('O:SY', False), ('D:(XA;;FA;;;SY)', False)])
def test_windows_acl_policy_synthetic_not_live_qualification(sddl, accepted):
    from orbitflow.integrations.unms.privacy import check_sddl, StageError
    if accepted:
        check_sddl(sddl, 'S-1-5-21-1')
    else:
        with pytest.raises(StageError):
            check_sddl(sddl, 'S-1-5-21-1')


@pytest.mark.skipif(os.name != 'nt', reason='Native Windows ACL inspection requires WinAPI; POSIX permissions tested separately')
def test_actual_current_synthetic_root_not_misrepresented_as_private(tmp_path):
    from orbitflow.integrations.unms.privacy import _windows_descriptor, check_sddl, private_path, StageError
    # Inspect, never alter ACLs. WinAPI inspection errors must fail this test.
    # The actual host may have either a qualified or an unqualified scratch ACL;
    # neither outcome implies permission to store real data in this fixture.
    descriptor, sid = _windows_descriptor(tmp_path)
    try:
        check_sddl(descriptor, sid)
    except StageError:
        with pytest.raises(StageError, match='private storage unqualified'):
            private_path(tmp_path)
    else:
        assert private_path(tmp_path) == tmp_path


@pytest.mark.skipif(os.name != 'posix', reason='Native POSIX owner/mode checks; Windows ACL inspection tested separately')
def test_posix_new_owned_0700_directory_is_private(tmp_path):
    import stat
    from orbitflow.integrations.unms.privacy import private_path
    directory = tmp_path / 'owned-private'
    directory.mkdir(mode=0o700)
    assert directory.stat().st_uid == os.geteuid()
    assert stat.S_IMODE(directory.stat().st_mode) == 0o700
    assert private_path(directory) == directory


@pytest.mark.skipif(os.name != 'posix', reason='Native POSIX permission rejection; Windows ACL policy tested separately')
@pytest.mark.parametrize('mode', [0o750, 0o705, 0o777])
def test_posix_new_owned_broad_permissions_are_not_private(tmp_path, mode):
    from orbitflow.integrations.unms.privacy import private_path, StageError
    directory = tmp_path / 'owned-broad'
    directory.mkdir(mode=0o700)
    assert directory.stat().st_uid == os.geteuid()
    try:
        # Change only this newly owned synthetic directory, never host ACLs or
        # existing paths. Explicit chmod makes the case independent of umask.
        directory.chmod(mode)
        with pytest.raises(StageError, match='private storage unqualified'):
            private_path(directory)
    finally:
        directory.chmod(0o700)


def test_http_rejects_wire_debug_and_does_not_accept_cookies(monkeypatch):
    import http.client
    from orbitflow.integrations.unms.client import Client, UnmsError
    monkeypatch.setattr(http.client.HTTPConnection, 'debuglevel', 1)
    with pytest.raises(UnmsError, match='debug'):
        Client('https://synthetic.invalid', SecretValue(SECRET), session=Transport())
    monkeypatch.setattr(http.client.HTTPConnection, 'debuglevel', 0)
    session = requests.Session()
    with Client('https://synthetic.invalid', SecretValue(SECRET), session=session):
        assert not session.cookies.get_policy().set_ok(None, None)


def test_no_untrusted_helper_import_shadowing(tmp_path):
    import hashlib
    from orbitflow.secrets import SecretSelector, SecretError
    from orbitflow.secrets.windows import WindowsBotVaultProvider
    helper = tmp_path / 'helper.py'
    source = b"PROJECT_ID='p'\nimport untrusted_neighbor\ndef get_secret(**kwargs): return 'fake'\n"
    helper.write_bytes(source)
    (tmp_path / 'untrusted_neighbor.py').write_text("raise AssertionError('must not import')")
    with pytest.raises(SecretError):
        WindowsBotVaultProvider(helper, hashlib.sha256(source).hexdigest(), 'p').get_secret(SecretSelector(name='unms-main'))


@pytest.mark.parametrize('error', [requests.exceptions.SSLError('synthetic-sensitive'),
    requests.exceptions.ConnectTimeout('synthetic-sensitive'), requests.exceptions.ReadTimeout('synthetic-sensitive')])
def test_http_transport_failures_bounded_and_sanitized(error):
    from orbitflow.integrations.unms.client import Client, UnmsError
    transport = Transport(error, error, error)
    with Client('https://synthetic.invalid', SecretValue(SECRET), session=transport, rate=1000) as client:
        with pytest.raises(UnmsError) as caught:
            client.sites()
    assert 'synthetic-sensitive' not in str(caught.value)
    assert len(transport.calls) == (1 if isinstance(error, requests.exceptions.SSLError) else 3)


@pytest.mark.parametrize('body', [b'{"version":"a","version":"b"}', b'NaN', b'{'])
def test_bad_json_schema_is_not_accepted(body):
    from orbitflow.integrations.unms.client import Client, UnmsError
    response = Response({})
    response.body = body
    with Client('https://synthetic.invalid', SecretValue(SECRET), session=Transport(response)) as client:
        with pytest.raises(UnmsError):
            client.version()
    assert response.closed


def test_source_key_tuple_does_not_collide_with_slashes():
    from orbitflow.integrations.unms.validation import keys
    from test_unms_validation import inventory
    data = inventory()
    data['interfaces'] = {'a/b': [{'identification': {'name': 'c'}}], 'a': [{'identification': {'name': 'b/c'}}]}
    assert len(set(keys(data)['interfaces'])) == 2


def test_schema_invalid_supplied_endpoint_and_missing_side_are_not_unknown():
    from orbitflow.integrations.unms.validation import validate
    from test_unms_validation import inventory
    data = inventory()
    data['links'] = [{'id': 'l', 'from': {}, 'to': None}]
    assert not validate(data, None, 'https://synthetic.invalid', 'v')['references_closed']
    data['links'] = [{'id': 'l', 'to': None}]
    assert not validate(data, None, 'https://synthetic.invalid', 'v')['references_closed']


def test_cli_promote_cannot_migrate_before_source_head_validation(tmp_path, synthetic_stage, monkeypatch):
    from orbitflow.integrations.unms import cli
    from test_unms_sync import inventory
    from orbitflow.backend.database import ApplicationDatabase
    from alembic import command
    from alembic.config import Config
    path = tmp_path / 'old.db'
    database = ApplicationDatabase(path, pooled=False)
    try:
        with database.transaction() as c:
            config = Config()
            config.set_main_option('script_location', str(Path(__file__).parents[1] / 'src/orbitflow/backend/migrations'))
            config.attributes['connection'] = c
            command.upgrade(config, '0025_protected_artifacts')
    finally:
        database.close()
    before = path.read_bytes()
    with synthetic_stage(expected='stale') as stage:
        frozen = stage.read()
        monkeypatch.setattr(cli, '_config', lambda path: {'source_id': 's', 'origin': frozen['origin'], 'visibility': 'v', 'coverage': frozen['coverage']})
        monkeypatch.setattr(cli, 'private_path', lambda path: None)
        assert cli.main(['promote', '--config', 'synthetic', '--stage', str(stage.path), '--database', str(path)]) == 1
    assert path.read_bytes() == before


from test_unms_sync import synthetic_stage
