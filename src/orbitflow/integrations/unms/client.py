"""GET-only UNMS transport. Run inside the supervised collection process."""
import http.client
from http.cookiejar import DefaultCookiePolicy
import json
import math
import random
import time
from urllib.parse import quote, urlsplit

import requests


class UnmsError(Exception):
    """Sanitized fixed error code, without HTTP/provider exception contents."""


def origin(value):
    try:
        parsed = urlsplit(value)
        if (not isinstance(value, str) or any(ord(c) <= 32 or ord(c) == 127 for c in value)
                or parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password
                or parsed.path not in {'', '/'} or parsed.query or parsed.fragment or '\\' in value
                or parsed.port not in {None, 443}):
            raise ValueError()
        result = 'https://' + parsed.hostname.lower()
        if value not in {result, result + '/'}:
            raise ValueError()
        return result
    except Exception:
        raise UnmsError('invalid trusted origin') from None


def configuration(secret, authorized_origin):
    try:
        values = {}
        for line in secret.reveal().splitlines():
            if not line:
                continue
            key, value = line.split('=', 1)
            if key in values or not key or not value or any(ord(c) < 32 or ord(c) == 127 for c in value):
                raise ValueError()
            values[key] = value
        required = {'UISP_BASE_URL', 'UISP_API_TOKEN', 'CF_ACCESS_CLIENT_ID', 'CF_ACCESS_CLIENT_SECRET'}
        if not required <= values.keys() or values.keys() - required - {'UISP_TIMEOUT', 'UISP_VERIFY_SSL'}:
            raise ValueError()
        if origin(values['UISP_BASE_URL']) != origin(authorized_origin):
            raise ValueError()
        if values.get('UISP_VERIFY_SSL', 'true').lower() != 'true':
            raise ValueError()
        timeout = float(values.get('UISP_TIMEOUT', '30'))
        if not math.isfinite(timeout) or not 1 <= timeout <= 45:
            raise ValueError()
        return {'x-auth-token': values['UISP_API_TOKEN'],
                'CF-Access-Client-Id': values['CF_ACCESS_CLIENT_ID'],
                'CF-Access-Client-Secret': values['CF_ACCESS_CLIENT_SECRET'],
                'Accept': 'application/json'}, timeout
    except Exception:
        raise UnmsError('invalid credential configuration') from None


class _NoCookies(DefaultCookiePolicy):
    def set_ok(self, cookie, request):
        return False

    def return_ok(self, cookie, request):
        return False


class Client:
    def __init__(self, authorized_origin, secret, *, session=None, rate=2,
                 max_response_bytes=30*1024*1024, max_total_bytes=512*1024*1024,
                 max_attempts=12800, run_seconds=5400, heartbeat=None):
        if http.client.HTTPConnection.debuglevel or http.client.HTTPSConnection.debuglevel:
            raise UnmsError('unsafe HTTP wire debug enabled')
        self._origin = origin(authorized_origin)
        self._headers, self._read_timeout = configuration(secret, self._origin)
        self._session = requests.Session() if session is None else session
        if hasattr(self._session, 'cookies'):
            self._session.cookies.clear()
            self._session.cookies.set_policy(_NoCookies())
        self._session.trust_env = False
        self._session.auth = None
        self._session.proxies = {}
        self._rate = rate
        if not 0 < rate <= 1000 or min(max_response_bytes, max_total_bytes, max_attempts, run_seconds) <= 0:
            raise UnmsError('invalid budget')
        self._max_response = max_response_bytes
        self._remaining_bytes = max_total_bytes
        self._remaining_attempts = max_attempts
        self._deadline = time.monotonic() + run_seconds
        self._next_request = 0.0
        self._heartbeat = heartbeat or (lambda event: None)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self._headers.clear()
        self._session.close()

    def _get(self, path, *, family, limit=None):
        cap = min(self._max_response, limit or self._max_response)
        for attempt in range(3):
            if self._remaining_attempts <= 0 or time.monotonic() >= self._deadline:
                raise UnmsError('request budget exhausted')
            wait = max(0, self._next_request - time.monotonic())
            if time.monotonic() + wait >= self._deadline:
                raise UnmsError('run deadline exceeded')
            time.sleep(wait)
            self._next_request = time.monotonic() + 1 / self._rate
            self._remaining_attempts -= 1
            started = time.monotonic()
            self._heartbeat('request-start')
            response = None
            retry = False
            retry_wait = 0.0
            try:
                response = self._session.get(self._origin + '/nms/api/v2.1/' + path,
                    headers=self._headers, timeout=(10, self._read_timeout), verify=True,
                    allow_redirects=False, stream=True, proxies={})
                if response.status_code in {429, 502, 503, 504}:
                    if attempt == 2:
                        raise UnmsError('transient retry limit')
                    retry = True
                    try:
                        retry_wait = float(response.headers.get('Retry-After', '0'))
                        if not math.isfinite(retry_wait) or not 0 <= retry_wait <= 5:
                            raise ValueError()
                    except ValueError:
                        raise UnmsError('retry-after outside budget') from None
                elif response.status_code != 200:
                    raise UnmsError('HTTP request rejected')
                else:
                    if response.headers.get('Content-Type', '').split(';')[0].lower() != 'application/json':
                        raise UnmsError('invalid content schema')
                    body = bytearray()
                    for chunk in response.iter_content(chunk_size=65536):
                        self._remaining_bytes -= len(chunk)
                        if (len(body) + len(chunk) > cap or self._remaining_bytes < 0
                                or time.monotonic() - started >= 60 or time.monotonic() >= self._deadline):
                            raise UnmsError('response budget exhausted')
                        body.extend(chunk)
                    def unique_object(pairs):
                        obj = {}
                        for key, item in pairs:
                            if key in obj:
                                raise ValueError('duplicate JSON key')
                            obj[key] = item
                        return obj
                    value = json.loads(body, object_pairs_hook=unique_object,
                                       parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))
                    self._validate(value, family)
                    return value
            except requests.exceptions.SSLError:
                raise UnmsError('TLS validation failed') from None
            except (requests.exceptions.ConnectionError, requests.exceptions.Timeout):
                if attempt == 2:
                    raise UnmsError('transport retry limit') from None
                retry = True
            except UnmsError:
                raise
            except Exception:
                raise UnmsError('invalid response schema') from None
            finally:
                if response is not None:
                    response.close()
                self._heartbeat('request-finish')
            if retry:
                delay = max(retry_wait, min(2, 0.1 * 2**attempt + random.uniform(0, 0.1)))
                if time.monotonic() + delay >= self._deadline:
                    raise UnmsError('run deadline exceeded')
                time.sleep(delay)
        raise UnmsError('retry budget exhausted')

    @staticmethod
    def _validate(value, family):
        if family == 'version':
            if not isinstance(value, dict) or not isinstance(value.get('version'), str) or not value['version']:
                raise UnmsError('invalid version schema')
            return
        if not isinstance(value, list) or len(value) > 100000:
            raise UnmsError('invalid collection schema')
        seen = set()
        for row in value:
            if not isinstance(row, dict):
                raise UnmsError('invalid record schema')
            key = row.get('id') if family == 'links' else (row.get('identification') or {}).get('name' if family == 'interfaces' else 'id')
            if not isinstance(key, str) or not key or key in seen:
                raise UnmsError('invalid identity schema')
            seen.add(key)
        if family == 'devices' and len(value) > 10000:
            raise UnmsError('device budget exhausted')

    def version(self):
        return self._get('nms/version', family='version')

    def sites(self):
        return self._get('sites', family='sites')

    def devices(self):
        return self._get('devices', family='devices')

    def data_links(self):
        return self._get('data-links', family='links')

    def interfaces(self, device_id):
        if not isinstance(device_id, str) or not device_id or any(ord(c) < 32 for c in device_id):
            raise UnmsError('invalid device selector')
        return self._get('devices/' + quote(device_id, safe='') + '/interfaces', family='interfaces', limit=5*1024*1024)
