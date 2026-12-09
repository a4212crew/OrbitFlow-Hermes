"""Offline SDK contracts: no authentication or vault endpoint is contacted."""
from types import SimpleNamespace as NS
from uuid import UUID
import pytest
from orbitflow.secrets import SecretSelector, SecretError

ORG = '11111111-1111-4111-8111-111111111111'
PROJECT = '22222222-2222-4222-8222-222222222222'
ID = '33333333-3333-4333-8333-333333333333'
VALUE = 'NONCONFIDENTIAL-SYNTHETIC-UNMS-SENTINEL'


class SDK:
    def __init__(self):
        self.calls = []
        self.row = NS(id=UUID(ID), organization_id=UUID(ORG), project_id=UUID(PROJECT),
                      key=' literal name ', value=VALUE)
        self.identifiers = [NS(id=UUID(ID), organization_id=UUID(ORG), key=self.row.key)]
    def auth(self): return self
    def secrets(self): return self
    def login_access_token(self, token, state_file=None):
        self.calls.append(('login', state_file))
        assert token == 'synthetic-bootstrap'
        return NS(success=True)
    def get(self, id):
        self.calls.append(('get', id))
        return NS(success=True, data=self.row)
    def list(self, org):
        self.calls.append(('list', org))
        return NS(success=True, data=NS(data=self.identifiers))


def test_exact_id_get_never_lists_and_uses_no_disk_session():
    from orbitflow.secrets.bitwarden import BitwardenProvider
    sdk = SDK()
    provider = BitwardenProvider(ORG, PROJECT, 'us', lambda: 'synthetic-bootstrap', client_factory=lambda region: sdk)
    result = provider.get_secret(SecretSelector(secret_id=ID))
    assert result.reveal() == VALUE
    assert sdk.calls == [('login', None), ('get', ID)]
    assert VALUE not in repr(result)


@pytest.mark.parametrize('field,value', [('id', UUID(ORG)), ('organization_id', UUID(ID)),
    ('project_id', UUID(ID)), ('project_id', None), ('value', ''), ('value', None)])
def test_reject_wrong_membership_or_empty_value(field, value):
    from orbitflow.secrets.bitwarden import BitwardenProvider
    sdk = SDK()
    setattr(sdk.row, field, value)
    provider = BitwardenProvider(ORG, PROJECT, 'us', lambda: 'synthetic-bootstrap', client_factory=lambda region: sdk)
    with pytest.raises(SecretError):
        provider.get_secret(SecretSelector(secret_id=ID))


def test_literal_identifier_only_lookup_and_ambiguity_rejection():
    from orbitflow.secrets.bitwarden import BitwardenProvider
    sdk = SDK()
    provider = BitwardenProvider(ORG, PROJECT, 'us', lambda: 'synthetic-bootstrap', client_factory=lambda region: sdk)
    assert provider.get_secret(SecretSelector(name=' literal name ')).reveal() == VALUE
    assert sdk.calls == [('login', None), ('list', ORG), ('get', ID)]
    sdk.identifiers *= 2
    sdk.calls.clear()
    with pytest.raises(SecretError, match='selector-ambiguous'):
        provider.get_secret(SecretSelector(name=' literal name '))
    assert not any(call[0] == 'get' for call in sdk.calls)


def test_installed_typed_wheel_mapping_without_network():
    from bitwarden_sdk.schemas import ResponseForSecretResponse
    from orbitflow.secrets.bitwarden import BitwardenProvider
    sdk = SDK()
    parsed = ResponseForSecretResponse.from_dict({'success': True, 'data': {
        'id': ID, 'organizationId': ORG, 'projectId': PROJECT, 'key': ' literal name ',
        'value': VALUE, 'note': '', 'creationDate': '2026-01-01T00:00:00Z',
        'revisionDate': '2026-01-01T00:00:00Z'}})
    sdk.row = parsed.data
    provider = BitwardenProvider(ORG, PROJECT, 'us', lambda: 'synthetic-bootstrap', client_factory=lambda region: sdk)
    assert provider.get_secret(SecretSelector(secret_id=ID)).reveal() == VALUE
