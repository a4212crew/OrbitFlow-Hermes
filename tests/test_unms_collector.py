"""Synthetic collection exercises no enrolled helper or real HTTP transport."""
from copy import deepcopy
import time
import pytest
from test_unms_validation import inventory


class FakeClient:
    def __init__(self, drift=False):
        self.data = inventory()
        self.ports = []
        self.passes = 0
        self.drift = drift
    def version(self): return self.data['version']
    def sites(self): return deepcopy(self.data['sites'])
    def devices(self):
        self.passes += 1
        rows = deepcopy(self.data['devices'])
        if self.drift:
            rows[0]['identification']['displayName'] += str(self.passes)
        rows[0]['configuration'] = {'password': 'synthetic-unrelated-do-not-store'}
        return rows
    def interfaces(self, device):
        self.ports.append(device)
        return deepcopy(self.data['interfaces'][device])
    def data_links(self): return deepcopy(self.data['links'])


def test_collect_two_full_passes_including_offline_and_unused_interfaces(tmp_path, monkeypatch):
    from orbitflow.integrations.unms import collector, staging
    from orbitflow.integrations.unms.validation import Coverage, keys
    monkeypatch.setattr(staging, 'private_path', lambda path: None)
    coverage = Coverage('https://synthetic.invalid', 'synthetic-1', 'v', 'export', 'review', ('unknown',), keys(inventory()))
    client = FakeClient()
    with staging.Stage.create(tmp_path, source_id='s', origin=coverage.origin, visibility='v', expected_head=None) as stage:
        result = collector.collect_into(client, stage, coverage)
        assert client.ports == ['d', 'd']
        assert result['validation']['eligible']
        assert 'configuration' not in result['data']['devices'][0]
        assert result['data']['sites'][0]['identification']['id'] == 'empty'


def test_rework1_seals_unmodified_second_pass_observations(tmp_path, monkeypatch):
    from orbitflow.integrations.unms import collector, staging
    from orbitflow.integrations.unms.validation import Coverage, keys
    from test_unms_validation import rework1_inventory
    class ObservingClient(FakeClient):
        def __init__(self):
            super().__init__()
            self.data = rework1_inventory()
        def sites(self):
            rows = super().sites()
            rows[1]['identification']['updated'] = 'refresh-' + str(self.passes + 1)
            return rows
        def devices(self):
            rows = super().devices()
            rows[0]['overview']['status'] = 'health-' + str(self.passes)
            return rows
        def interfaces(self, device):
            rows = super().interfaces(device)
            rows[0]['status'] = {'rxBytes': self.passes, 'operational': 'health-' + str(self.passes)}
            return rows
        def data_links(self):
            rows = super().data_links()
            rows[0]['state'] = 'health-' + str(self.passes)
            rows[0]['from']['site']['identification']['updated'] = 'refresh-' + str(self.passes)
            rows[0]['from']['device']['overview']['status'] = 'health-' + str(self.passes)
            rows[0]['from']['interface']['status'] = {'rxBytes': self.passes}
            return rows
    monkeypatch.setattr(staging, 'private_path', lambda path: None)  # synthetic storage only
    client = ObservingClient()
    original = deepcopy(client.data)
    coverage = Coverage('https://synthetic.invalid', 'synthetic-1', 'v', 'synthetic-export', 'synthetic-review', ('unknown',), keys(client.data))
    with staging.Stage.create(tmp_path, source_id='s', origin=coverage.origin, visibility='v', expected_head=None) as stage:
        result = collector.collect_into(client, stage, coverage)
        assert result['validation']['eligible']
        assert client.passes == 2 and client.ports == ['d', 'd']
        stored = stage.read()['data']
        assert stored == result['data']
        assert stored['devices'][0]['overview']['status'] == 'health-2'
        assert stored['interfaces']['d'][0]['status'] == {'rxBytes': 2, 'operational': 'health-2'}
        assert stored['sites'][1]['identification']['updated'] == 'refresh-2'
        assert stored['links'][0]['state'] == 'health-2'
        assert stored['links'][0]['from']['site']['identification']['updated'] == 'refresh-2'
        assert stored['links'][0]['from']['device']['overview']['status'] == 'health-2'
        assert stored['links'][0]['from']['interface']['status'] == {'rxBytes': 2}
        assert client.data == original


def test_persistent_structural_drift_is_ineligible(tmp_path, monkeypatch):
    from orbitflow.integrations.unms import collector, staging
    monkeypatch.setattr(staging, 'private_path', lambda path: None)
    with staging.Stage.create(tmp_path, source_id='s', origin='https://synthetic.invalid', visibility='v', expected_head=None) as stage:
        result = collector.collect_into(FakeClient(drift=True), stage, None)
        assert not result['validation']['eligible']
        assert not result['validation']['stable']


def _hanging_fixture(connection):
    connection.send(('request-start', None))
    time.sleep(30)


def _safe_fixture(connection):
    connection.send(('result', {'ok': True}))


def _allocation_fixture(connection):
    value = bytearray(256 * 1024 * 1024)
    connection.send(('result', {'allocated': len(value)}))


def test_supervised_child_has_real_committed_memory_limit():
    from orbitflow.integrations.unms.collector import supervise, CollectionError
    with pytest.raises(CollectionError):
        supervise(_allocation_fixture, (), request_seconds=5, run_seconds=10, memory_bytes=64*1024*1024)


def test_supervisor_kills_hung_child_and_reaps_it():
    from orbitflow.integrations.unms.collector import supervise, CollectionError
    with pytest.raises(CollectionError, match='deadline'):
        supervise(_hanging_fixture, (), request_seconds=0.2, run_seconds=5)
    assert supervise(_safe_fixture, (), request_seconds=2, run_seconds=5) == {'ok': True}
