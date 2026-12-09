"""Optional, read-only Bitwarden SDK adapter; callers supervise its owning process."""
from . import SecretError, SecretValue


class ProviderError(SecretError):
    """Only fixed application codes cross the provider boundary."""
    CODES = frozenset({'dependency-missing', 'sdk-unavailable', 'access-failed', 'schema-invalid',
                       'selector-missing', 'selector-ambiguous', 'identity-mismatch', 'value-invalid'})
    def __init__(self, code):
        super().__init__(code if code in self.CODES else 'access-failed')


def sdk_client(region):
    try:
        from bitwarden_sdk import BitwardenClient
        from bitwarden_sdk.schemas import ClientSettings
    except ImportError:
        raise ProviderError('dependency-missing') from None
    suffix = {'us': 'com', 'eu': 'eu'}[region]
    try:
        return BitwardenClient(ClientSettings(api_url=f'https://api.bitwarden.{suffix}',
            identity_url=f'https://identity.bitwarden.{suffix}', user_agent='OrbitFlow'))
    except Exception:
        raise ProviderError('sdk-unavailable') from None


class BitwardenProvider:
    def __init__(self, organization_id, project_id, region, token_loader, *, client_factory=sdk_client):
        self.organization_id = organization_id
        self.project_id = project_id
        self.region = region
        self._token_loader = token_loader
        self._client_factory = client_factory

    def get_secret(self, selector):
        try:
            client = self._client_factory(self.region)
            login = client.auth().login_access_token(self._token_loader(), state_file=None)
            if login.success is not True:
                raise ProviderError('access-failed')
            secret_id = selector.secret_id
            if secret_id is None:
                listed = client.secrets().list(self.organization_id)
                if listed.success is not True:
                    raise ProviderError('access-failed')
                identifiers = listed.data.data
                if not isinstance(identifiers, list) or len(identifiers) > 100000:
                    raise ProviderError('schema-invalid')
                matches = [item for item in identifiers if item.key == selector.name]
                if not matches:
                    raise ProviderError('selector-missing')
                if len(matches) != 1:
                    raise ProviderError('selector-ambiguous')
                if str(matches[0].organization_id).lower() != self.organization_id.lower():
                    raise ProviderError('identity-mismatch')
                secret_id = str(matches[0].id)
                from . import SecretSelector
                SecretSelector(secret_id=secret_id)
            result = client.secrets().get(secret_id)
            if result.success is not True:
                raise ProviderError('access-failed')
            row = result.data
            if (str(row.id).lower() != secret_id.lower()
                    or str(row.organization_id).lower() != self.organization_id.lower()
                    or str(row.project_id).lower() != self.project_id.lower()
                    or (selector.name is not None and row.key != selector.name)):
                raise ProviderError('identity-mismatch')
            if not isinstance(row.value, str) or not row.value or len(row.value) > 1024*1024:
                raise ProviderError('value-invalid')
            return SecretValue(row.value)
        except ProviderError:
            raise
        except Exception:
            raise ProviderError('access-failed') from None
