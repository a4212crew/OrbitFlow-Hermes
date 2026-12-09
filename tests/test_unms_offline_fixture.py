"""Exercise the importable fake SDK/transport without claiming native path acceptance."""
from pathlib import Path
import subprocess
import sys


def test_importable_offline_fixture_provider_and_real_client_two_passes():
    # Separate interpreter: fixture's explicit SDK/store/transport replacements
    # cannot leak into another test or into real product execution.
    code = '''
import runpy
from orbitflow.secrets import SecretSelector
fixture = runpy.run_path(FIXTURE)
provider = fixture['provider'](fixture['SDK']().row.organization_id.__str__(),
    fixture['SDK']().row.project_id.__str__(), 'us', lambda: 'synthetic-bootstrap')
secret = provider.get_secret(SecretSelector(name=' exact name '))
from orbitflow.integrations.unms.collector import Client, collect_into
class MemoryStage:
    def seal(self, data, coverage, stable):
        assert stable
        assert len(data['sites']) == 2
        assert len(data['devices']) == 1
        assert data['devices'][0]['overview']['status'] == 'disconnected'
        assert data['interfaces']['d'][0]['identification']['description'] == 'unused'
        return {'ok': True}
with Client('https://synthetic.invalid', secret) as client:
    assert collect_into(client, MemoryStage(), None) == {'ok': True}
print('OFFLINE-FAKE-SEAMS-EXERCISED; native storage lifecycle remains separately gated')
'''.replace('FIXTURE', repr(str(Path(__file__).with_name('unms_offline_runner.py'))))
    result = subprocess.run([sys.executable, '-B', '-c', code], capture_output=True, text=True, timeout=20)
    assert result.returncode == 0, result.stderr
    assert 'OFFLINE-FAKE-SEAMS-EXERCISED' in result.stdout
    assert 'NONCONFIDENTIAL-API-SENTINEL' not in result.stdout + result.stderr
