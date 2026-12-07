import json
import pytest

from orbitflow.secrets import SecretValue

SECRET = 'UISP_BASE_URL=https://synthetic.invalid\nUISP_API_TOKEN=fake-token\nCF_ACCESS_CLIENT_ID=fake-id\nCF_ACCESS_CLIENT_SECRET=fake-secret\nUISP_VERIFY_SSL=true'


class Response:
    def __init__(self, value, status=200, headers=None):
        self.status_code = status
        self.headers = {'Content-Type': 'application/json', **(headers or {})}
        self.body = json.dumps(value).encode()
        self.closed = False
    def iter_content(self, chunk_size):
        yield self.body
    def close(self):
        self.closed = True


class Transport:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls = []
        self.trust_env = True
    def get(self, url, **kwargs):
        self.calls.append((url, {**kwargs, 'headers': dict(kwargs['headers'])}))
        result = self.responses.pop(0)
        if isinstance(result, Exception):
            raise result
        return result
    def close(self):
        pass


def test_http_auth_origin_no_redirect_proxy_and_encoded_interface():
    from orbitflow.integrations.unms.client import Client
    response = Response([])
    transport = Transport(response)
    with Client('https://synthetic.invalid', SecretValue(SECRET), session=transport, rate=1000) as client:
        assert client.interfaces('a/b') == []
    url, kwargs = transport.calls[0]
    assert url == 'https://synthetic.invalid/nms/api/v2.1/devices/a%2Fb/interfaces'
    assert kwargs['verify'] is True
    assert kwargs['allow_redirects'] is False
    assert kwargs['headers']['x-auth-token'] == 'fake-token'
    assert kwargs['headers']['CF-Access-Client-Id'] == 'fake-id'
    assert kwargs['headers']['CF-Access-Client-Secret'] == 'fake-secret'
    assert kwargs['proxies'] == {}
    assert not transport.trust_env
    assert response.closed


@pytest.mark.parametrize('change', ['UISP_VERIFY_SSL=false', 'UISP_BASE_URL=https://evil.invalid',
    'UISP_BASE_URL=http://synthetic.invalid', 'UISP_BASE_URL=https://x@synthetic.invalid',
    'UISP_BASE_URL=https://synthetic.invalid?a=b', 'UISP_API_TOKEN=duplicate'])
def test_secret_config_rejects_unsafe_or_duplicate(change):
    from orbitflow.integrations.unms.client import Client, UnmsError
    values = [line for line in SECRET.splitlines() if not line.startswith(change.split('=')[0] + '=')]
    if change.startswith('UISP_API_TOKEN='):
        values = SECRET.splitlines()
    with pytest.raises(UnmsError):
        Client('https://synthetic.invalid', SecretValue('\n'.join([*values, change])), session=Transport())


@pytest.mark.parametrize('status', [301, 302, 401, 403, 404])
def test_no_retry_for_redirect_or_permanent_failure(status):
    from orbitflow.integrations.unms.client import Client, UnmsError
    response = Response({'sensitive': 'fake-secret'}, status)
    transport = Transport(response)
    with Client('https://synthetic.invalid', SecretValue(SECRET), session=transport) as client:
        with pytest.raises(UnmsError) as caught:
            client.sites()
    assert len(transport.calls) == 1
    assert response.closed
    assert 'fake-secret' not in str(caught.value)


def test_bounded_retry_size_schema_and_close():
    from orbitflow.integrations.unms.client import Client, UnmsError
    responses = [Response([], 503), Response([])]
    with Client('https://synthetic.invalid', SecretValue(SECRET), session=Transport(*responses), rate=1000) as client:
        assert client.devices() == []
    assert all(r.closed for r in responses)
    response = Response([{'identification': {'id': 'a'}}, {'identification': {'id': 'a'}}])
    with Client('https://synthetic.invalid', SecretValue(SECRET), session=Transport(response)) as client:
        with pytest.raises(UnmsError, match='schema'):
            client.devices()
    assert response.closed
    response = Response(['oversized'])
    with Client('https://synthetic.invalid', SecretValue(SECRET), session=Transport(response), max_response_bytes=2) as client:
        with pytest.raises(UnmsError, match='budget'):
            client.sites()
    assert response.closed
