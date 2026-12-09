import pytest
from orbitflow.secrets import SecretValue
from test_secrets_config import metadata


def test_factory_uses_only_bound_selector_and_loads_each_retrieval(monkeypatch):
    from orbitflow.secrets import factory, bootstrap, bitwarden
    monkeypatch.setattr(factory, 'load', lambda path: metadata())
    loads = []
    class Store:
        def load(self, ref): loads.append(ref); return 'synthetic-bootstrap'
    class Provider:
        def __init__(self, org, project, region, loader): self.loader = loader
        def get_secret(self, selector):
            assert selector.name == ' exact name '
            return SecretValue(self.loader())
    monkeypatch.setattr(bootstrap, 'make_store', lambda *args: Store())
    monkeypatch.setattr(bitwarden, 'BitwardenProvider', Provider)
    registration = factory.registration_for('unms', 'synthetic')
    registration.retrieve()
    registration.retrieve()
    assert len(loads) == 2
    with pytest.raises(Exception): factory.registration_for('arbitrary', 'synthetic')


def test_probe_returns_only_fixed_status(monkeypatch):
    from orbitflow.secrets import factory
    from types import SimpleNamespace as NS
    calls = []
    monkeypatch.setattr(factory, 'registration_for', lambda *args: NS(retrieve=lambda: SecretValue('synthetic-secret')))
    factory.probe_worker(NS(send=calls.append), 'synthetic')
    assert calls == [('ready', None), ('result', {'ok': True, 'status': 'read-only-binding-test-passed'})]
