"""Importable synthetic-only subprocess fixture; never a product CLI option.

Only provider/store and HTTP transport are substituted. Spawn supervision, real
Client parsing, path privacy, SQLite, stage integrity, promotion and queries run
unchanged. All sentinels are NONCONFIDENTIAL and endpoints are .invalid.
"""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).parent))
from test_unms_validation import inventory
from test_secrets_bitwarden import SDK
from orbitflow.secrets import bitwarden, bootstrap
from orbitflow.integrations.unms import collector
from orbitflow.integrations.unms.client import Client
import json


class Store:
    def load(self, reference): return 'synthetic-bootstrap'


class Response:
    status_code = 200
    headers = {'Content-Type': 'application/json'}
    def __init__(self, payload): self.content = json.dumps(payload).encode()
    def iter_content(self, chunk_size): yield self.content
    def close(self): pass


class Session:
    def get(self, url, **kwargs):
        assert url.startswith('https://synthetic.invalid/')
        data = inventory()
        payloads = {'nms/version': data['version'], 'sites': data['sites'], 'devices': data['devices'],
                    'data-links': data['links'], 'devices/d/interfaces': data['interfaces']['d']}
        return Response(payloads[url.split('/api/v2.1/', 1)[1]])
    def close(self): pass


OriginalProvider = bitwarden.BitwardenProvider


def provider(org, project, region, loader):
    sdk = SDK()
    sdk.row.key = ' exact name '
    sdk.identifiers[0].key = sdk.row.key
    sdk.row.value = ('UISP_BASE_URL=https://synthetic.invalid\nUISP_API_TOKEN=NONCONFIDENTIAL-API-SENTINEL\n'
                     'CF_ACCESS_CLIENT_ID=NONCONFIDENTIAL-ID\nCF_ACCESS_CLIENT_SECRET=NONCONFIDENTIAL-CF-SENTINEL')
    return OriginalProvider(org, project, region, loader, client_factory=lambda region: sdk)


bootstrap.make_store = lambda *args: Store()
bitwarden.BitwardenProvider = provider
collector.Client = lambda origin, secret, **kwargs: Client(origin, secret, session=Session(), rate=1000, **kwargs)

if __name__ == '__main__':
    from orbitflow.integrations.unms.cli import main
    raise SystemExit(main())
