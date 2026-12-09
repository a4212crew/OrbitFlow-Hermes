"""Synthetic-only secret provider contracts; never invoke enrolled vault."""
import json
import pickle
import os

import pytest


def test_exact_registered_selector_rotation_and_redaction():
    from orbitflow.secrets import Registration, SecretSelector, SecretValue

    class FakeProvider:
        def __init__(self):
            self.calls = []
        def get_secret(self, selector):
            self.calls.append(selector)
            return SecretValue('synthetic-value-' + str(len(self.calls)))

    provider = FakeProvider()
    selector = SecretSelector(name='unms-main')
    registration = Registration('unms', selector, provider)
    first, second = registration.retrieve(), registration.retrieve()
    assert first.reveal() == 'synthetic-value-1'
    assert second.reveal() == 'synthetic-value-2'
    assert provider.calls == [selector, selector]
    assert 'synthetic-value' not in str(first) + repr(first)
    with pytest.raises(TypeError):
        json.dumps(first)
    with pytest.raises(TypeError):
        pickle.dumps(first)


@pytest.mark.parametrize('kwargs', [{}, {'name': 'x', 'secret_id': 'x'}, {'name': ''},
    {'name': 'bad\nname'}, {'secret_id': 'no'}, {'secret_id': '00000000-0000-0000-0000-000000000000'}])
def test_invalid_selector(kwargs):
    from orbitflow.secrets import SecretError, SecretSelector
    with pytest.raises(SecretError, match='selector'):
        SecretSelector(**kwargs)


def test_registration_sanitizes_provider_failure():
    from orbitflow.secrets import Registration, SecretError, SecretSelector
    class Broken:
        def get_secret(self, selector):
            raise RuntimeError('synthetic-sensitive-value')
    with pytest.raises(SecretError) as caught:
        Registration('unms', SecretSelector(name='unms-main'), Broken()).retrieve()
    assert 'synthetic-sensitive-value' not in str(caught.value)
    assert caught.value.__suppress_context__


@pytest.mark.skipif(os.name != 'nt', reason='Legacy Windows-only helper byte-integrity fixture; distinct Linux fail-closed coverage below')
def test_windows_adapter_trusted_bytes_missing_hash_and_rotation(tmp_path):
    import hashlib
    from orbitflow.secrets import SecretError, SecretSelector
    from orbitflow.secrets.windows import WindowsBotVaultProvider
    path = tmp_path / 'helper.py'
    source = "PROJECT_ID = 'project'\ndef get_secret(*, name=None, secret_id=None):\n    return 'synthetic:' + str(name or secret_id)\n"
    path.write_bytes(source.encode('utf-8'))
    provider = WindowsBotVaultProvider(path, hashlib.sha256(source.encode()).hexdigest(), 'project')
    assert provider.get_secret(SecretSelector(name='unms-main')).reveal() == 'synthetic:unms-main'
    path.write_text(source + '# changed', encoding='utf-8')
    with pytest.raises(SecretError, match='unavailable'):
        provider.get_secret(SecretSelector(name='unms-main'))
    path.unlink()
    with pytest.raises(SecretError, match='unavailable'):
        provider.get_secret(SecretSelector(name='unms-main'))


def test_windows_adapter_rejects_relative_path():
    from orbitflow.secrets import SecretError
    from orbitflow.secrets.windows import WindowsBotVaultProvider
    with pytest.raises(SecretError):
        WindowsBotVaultProvider('bot_secrets.py', '0' * 64, 'project')


def test_selector_does_not_normalize_names_or_uuid():
    from orbitflow.secrets import SecretSelector
    assert SecretSelector(name=' unms-main ').name == ' unms-main '
    original = 'ABCDEF12-ABCD-1234-ABCD-123456789012'
    assert SecretSelector(secret_id=original).secret_id == original


@pytest.mark.skipif(os.name != 'posix', reason='Native Linux/POSIX legacy helper rejection; Windows success tested separately')
def test_legacy_helper_rejected_on_linux_without_reading_bytes(tmp_path):
    from orbitflow.secrets import SecretError, SecretSelector
    from orbitflow.secrets.windows import WindowsBotVaultProvider
    path = tmp_path / 'never-created-helper.py'
    provider = WindowsBotVaultProvider(path, '0' * 64, 'synthetic-project')
    with pytest.raises(SecretError, match='unavailable'):
        provider.get_secret(SecretSelector(name='literal'))
    assert not path.exists()
