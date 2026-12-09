"""Offline adversarial checks; only explicit NONCONFIDENTIAL sentinels."""
from copy import deepcopy
from types import SimpleNamespace as NS
import pickle
import pytest
from test_secrets_bitwarden import SDK, ORG, PROJECT, ID, VALUE
from test_secrets_config import metadata
from orbitflow.secrets import SecretError, SecretSelector


@pytest.mark.parametrize('phase', ['login', 'list', 'get', 'token'])
def test_sdk_secret_bearing_exceptions_never_cross_public_boundary(phase, capsys):
    from orbitflow.secrets.bitwarden import BitwardenProvider
    sdk = SDK()
    def explode(*args, **kwargs): raise RuntimeError(VALUE)
    loader = lambda: 'synthetic-bootstrap'
    if phase == 'token': loader = explode
    elif phase == 'login': sdk.login_access_token = explode
    else: setattr(sdk, phase, explode)
    provider = BitwardenProvider(ORG, PROJECT, 'us', loader, client_factory=lambda region: sdk)
    selector = SecretSelector(name=' literal name ') if phase == 'list' else SecretSelector(secret_id=ID)
    with pytest.raises(SecretError) as caught: provider.get_secret(selector)
    assert VALUE not in str(caught.value) + repr(caught.value) + str(capsys.readouterr())
    assert caught.value.__suppress_context__


@pytest.mark.parametrize('change', ['no-data', 'failed-response', 'schema-drift', 'name-drift'])
def test_response_failure_and_schema_drift_fail_closed(change):
    from orbitflow.secrets.bitwarden import BitwardenProvider
    sdk = SDK()
    selector = SecretSelector(secret_id=ID)
    if change == 'no-data': sdk.row = None
    if change == 'failed-response': sdk.get = lambda id: NS(success=False, error_message=VALUE)
    if change == 'schema-drift': sdk.row = {'id': ID, 'organizationId': ORG, 'projectId': PROJECT, 'value': VALUE}
    if change == 'name-drift':
        selector = SecretSelector(name=' literal name ')
        sdk.row.key = 'changed'
    provider = BitwardenProvider(ORG, PROJECT, 'us', lambda: 'synthetic-bootstrap', client_factory=lambda region: sdk)
    with pytest.raises(SecretError) as caught: provider.get_secret(selector)
    assert VALUE not in str(caught.value)


def test_next_run_rereads_token_and_secret_without_global_sdk_state():
    from orbitflow.secrets.bitwarden import BitwardenProvider
    clients = []
    loads = []
    def client(region):
        sdk = SDK()
        sdk.row.value = 'NONCONFIDENTIAL-ROTATED-' + str(len(clients))
        clients.append(sdk)
        return sdk
    def loader(): loads.append(True); return 'synthetic-bootstrap'
    provider = BitwardenProvider(ORG, PROJECT, 'us', loader, client_factory=client)
    first = provider.get_secret(SecretSelector(secret_id=ID))
    second = provider.get_secret(SecretSelector(secret_id=ID))
    assert first.reveal() != second.reveal()
    assert len(clients) == len(loads) == 2
    with pytest.raises(TypeError): pickle.dumps(first)


@pytest.mark.parametrize('selector', ['literal name', ' LITERAL NAME ', ' literal name  '])
def test_name_matching_is_never_normalized(selector):
    from orbitflow.secrets.bitwarden import BitwardenProvider
    sdk = SDK()
    provider = BitwardenProvider(ORG, PROJECT, 'us', lambda: 'synthetic-bootstrap', client_factory=lambda region: sdk)
    with pytest.raises(SecretError, match='selector-missing'):
        provider.get_secret(SecretSelector(name=selector))
    assert not any(kind == 'get' for kind, value in sdk.calls)


@pytest.mark.parametrize('mutation', ['version', 'unknown', 'bad-backend', 'dual-selector', 'missing-connection', 'bad-region', 'zero-org'])
def test_metadata_strict_validation(mutation):
    from orbitflow.secrets.config import validate
    data = metadata()
    if mutation == 'version': data['version'] = True
    if mutation == 'unknown': data['bootstrap_token'] = VALUE
    if mutation == 'bad-backend': data['connections']['primary']['backend'] = 'plaintext'
    if mutation == 'dual-selector': data['bindings']['unms']['secret_id'] = ID
    if mutation == 'missing-connection': data['bindings']['unms']['connection'] = 'missing'
    if mutation == 'bad-region': data['connections']['primary']['region'] = 'https://evil.invalid'
    if mutation == 'zero-org': data['connections']['primary']['organization_id'] = '00000000-0000-0000-0000-000000000000'
    with pytest.raises(SecretError) as caught: validate(data)
    assert VALUE not in str(caught.value)


def test_binding_removal_does_not_touch_store_and_token_removal_refuses_other_reference(monkeypatch):
    from orbitflow.secrets import administration as admin
    monkeypatch.setattr(admin, 'load', lambda path: deepcopy(metadata()))
    monkeypatch.setattr(admin, 'save', lambda *args: None)
    monkeypatch.setattr(admin, 'make_store', lambda *args: pytest.fail('must not load or mutate bootstrap'))
    admin.remove_binding('synthetic')
    with pytest.raises(SecretError, match='reference-not-owned'):
        admin.remove_token('synthetic', 'primary', ORG)


def test_token_removal_requires_separate_explicit_confirmation(tmp_path, monkeypatch):
    from orbitflow.menu import Console
    from orbitflow.secrets.console import CredentialsConsole
    from orbitflow.secrets import administration as admin
    calls = []
    monkeypatch.setattr(admin, 'remove_token', lambda *args: calls.append(args))
    responses = iter(['primary', ID, 'n'])
    ui = Console(tmp_path / 'profile.toml', read=lambda prompt: next(responses), write=lambda text: None)
    CredentialsConsole(ui).remove_token()
    assert not calls


def test_installed_identifier_schema_is_metadata_only():
    from bitwarden_sdk.schemas import ResponseForSecretIdentifiersResponse
    response = ResponseForSecretIdentifiersResponse.from_dict({'success': True, 'data': {'data': [{
        'id': ID, 'key': ' literal name ', 'organizationId': ORG, 'projectIds': [PROJECT]}]}})
    identifier = response.data.data[0]
    assert not hasattr(identifier, 'value')
    assert str(identifier.project_ids[0]) == PROJECT
