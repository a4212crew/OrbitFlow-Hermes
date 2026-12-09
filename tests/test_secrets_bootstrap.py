"""Secure store tests never inspect enrolled credentials."""
import os
from types import SimpleNamespace as NS
import pytest
from test_secrets_bitwarden import ID, ORG


def test_explicit_platform_selection_has_no_fallback(monkeypatch):
    from orbitflow.secrets import bootstrap
    monkeypatch.setattr(bootstrap.sys, 'platform', 'linux')
    with pytest.raises(Exception, match='platform'):
        bootstrap.make_store('windows-credential-manager', ID)
    monkeypatch.setattr(bootstrap.sys, 'platform', 'win32')
    with pytest.raises(Exception, match='platform'):
        bootstrap.make_store('linux-secret-service', ID)


def test_windows_store_exact_namespace_and_machine_persistence():
    from orbitflow.secrets.bootstrap import WindowsStore
    records = {}
    class Native:
        CRED_TYPE_GENERIC = 1
        CRED_PERSIST_LOCAL_MACHINE = 2
        def CredWrite(self, record, flags): records[record['TargetName']] = record
        def CredRead(self, TargetName, Type): return records[TargetName]
        def CredDelete(self, TargetName, Type): del records[TargetName]
    store = WindowsStore(ID, native=Native())
    store.put(ORG, 'NONCONFIDENTIAL-SYNTHETIC-BOOTSTRAP')
    assert store.load(ORG) == 'NONCONFIDENTIAL-SYNTHETIC-BOOTSTRAP'
    assert len(records) == 1
    assert next(iter(records.values()))['Persist'] == 2
    assert next(iter(records)).startswith('OrbitFlow/')
    store.remove(ORG)
    assert not records


def test_locked_linux_store_never_unlocks_or_creates():
    from orbitflow.secrets.bootstrap import LinuxStore
    class Collection:
        def is_locked(self): return True
        def unlock(self): pytest.fail('must not prompt/unlock')
        def create_item(self, *args): pytest.fail('must not create')
    store = LinuxStore(ID, collection=Collection())
    with pytest.raises(Exception, match='locked'): store.load(ORG)
    with pytest.raises(Exception, match='locked'): store.put(ORG, 'synthetic')


def test_linux_rejects_forged_session_references(monkeypatch):
    from orbitflow.secrets.bootstrap import session_environment
    monkeypatch.setenv('DBUS_SESSION_BUS_ADDRESS', 'tcp:host=live.invalid,port=99')
    with pytest.raises(Exception, match='session'): session_environment()


def test_native_store_new_owned_nonconfidential_sentinel_only():
    import sys
    from uuid import uuid4
    from orbitflow.secrets.bootstrap import make_store, StoreError
    backend = {'win32': 'windows-credential-manager', 'linux': 'linux-secret-service'}.get(sys.platform)
    if backend is None:
        pytest.skip('NOT VERIFIED: unsupported native secure store platform')
    installation, first, second = (str(uuid4()) for _ in range(3))
    try:
        store = make_store(backend, installation)
        # Dedicated TEST namespace, still the real native operations. No runtime
        # fake/skip-security option is added to product code.
        if sys.platform == 'win32':
            store._target = lambda reference: 'OrbitFlowTEST/' + installation + '/v1/' + reference
        else:
            store._attributes = lambda reference: {'application': 'OrbitFlowTEST', 'installation': installation,
                                                   'kind': 'synthetic-sentinel', 'reference': reference}
    except StoreError as error:
        pytest.skip('NOT VERIFIED: native backend unavailable: ' + str(error))
    owned = []
    try:
        for reference, value in ((first, 'OrbitFlowTEST-NONCONFIDENTIAL-SENTINEL-1'),
                                 (second, 'OrbitFlowTEST-NONCONFIDENTIAL-SENTINEL-2')):
            owned.append(reference)
            store.put(reference, value)
            assert store.load(reference) == value
        # Replacement is a new version, not mutation of the old credential.
        assert store.load(first) == 'OrbitFlowTEST-NONCONFIDENTIAL-SENTINEL-1'
    finally:
        for reference in owned:
            store.remove(reference)
    for reference in owned:
        with pytest.raises(StoreError): store.load(reference)
