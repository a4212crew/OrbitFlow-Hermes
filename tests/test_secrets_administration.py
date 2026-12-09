"""Local administration never uses real enrollment or service endpoints."""
from copy import deepcopy
import warnings
import getpass
import pytest
from test_secrets_config import metadata
from test_secrets_bitwarden import ID


class Store:
    def __init__(self): self.items = {ID: 'old-synthetic'}
    def put(self, ref, token): self.items[ref] = token
    def load(self, ref): return self.items[ref]
    def remove(self, ref): del self.items[ref]


def test_replacement_versions_reference_and_retains_previous_item(monkeypatch):
    from orbitflow.secrets import administration as admin
    data = metadata()
    store = Store()
    saved = []
    monkeypatch.setattr(admin, 'load', lambda path: deepcopy(data))
    monkeypatch.setattr(admin, 'save', lambda data, path: saved.append(deepcopy(data)))
    monkeypatch.setattr(admin, 'make_store', lambda *args: store)
    admin.enroll('synthetic', 'primary', 'new-synthetic')
    connection = saved[0]['connections']['primary']
    assert connection['reference'] != ID
    assert connection['retired_references'] == [ID]
    assert store.items[ID] == 'old-synthetic'
    assert store.items[connection['reference']] == 'new-synthetic'


def test_failed_replacement_commit_keeps_previous_and_compensates_new_item(monkeypatch):
    from orbitflow.secrets import administration as admin
    data = metadata()
    store = Store()
    monkeypatch.setattr(admin, 'load', lambda path: deepcopy(data))
    monkeypatch.setattr(admin, 'save', lambda *args: (_ for _ in ()).throw(OSError('synthetic')))
    monkeypatch.setattr(admin, 'make_store', lambda *args: store)
    with pytest.raises(Exception): admin.enroll('synthetic', 'primary', 'new-synthetic')
    assert store.items == {ID: 'old-synthetic'}


def test_hidden_reader_warning_fails_before_echo(monkeypatch):
    from orbitflow.secrets.administration import hidden_token
    def unsafe(prompt):
        warnings.warn('synthetic secure input unavailable', getpass.GetPassWarning)
        pytest.fail('must stop before echoed read')
    with pytest.raises(Exception, match='hidden-input-unavailable'):
        hidden_token(unsafe)


def test_interrupt_after_metadata_commit_never_deletes_selected_token(monkeypatch):
    from orbitflow.secrets import administration as admin
    current = [metadata()]
    store = Store()
    monkeypatch.setattr(admin, 'load', lambda path: deepcopy(current[0]))
    def committed_then_interrupted(value, path):
        current[0] = deepcopy(value)
        raise KeyboardInterrupt()
    monkeypatch.setattr(admin, 'save', committed_then_interrupted)
    monkeypatch.setattr(admin, 'make_store', lambda *args: store)
    with pytest.raises(BaseException): admin.enroll('synthetic', 'primary', 'new-synthetic')
    selected = current[0]['connections']['primary']['reference']
    assert store.items[selected] == 'new-synthetic'
    assert store.items[ID] == 'old-synthetic'


@pytest.mark.parametrize('abort', [EOFError, KeyboardInterrupt])
def test_hidden_reader_abort_does_not_save(abort):
    from orbitflow.secrets.administration import hidden_token
    with pytest.raises(abort): hidden_token(lambda prompt: (_ for _ in ()).throw(abort()))


def test_environment_menu_registration_and_literal_binding(tmp_path, monkeypatch):
    from orbitflow.menu import Console
    from orbitflow.secrets import console, administration as admin
    actions = []
    ui = Console(tmp_path / 'configuration-profile.toml')
    monkeypatch.setattr(ui, 'submenu', lambda title, choices: actions.extend(choices))
    ui.environment_menu()
    assert 'Credentials & integrations' in [name for name, action in actions]
    answers = iter(['primary', 'name', ' literal name ', 'y'])
    ui.read = lambda prompt: next(answers)
    captured = []
    monkeypatch.setattr(admin, 'bind', lambda *args: captured.append(args))
    console.CredentialsConsole(ui).bind()
    assert captured[0][2].name == ' literal name '


def test_configure_bind_status_remove_are_local_and_token_cleanup_is_separate(monkeypatch):
    from orbitflow.secrets import administration as admin
    data = metadata()
    store = Store()
    saved = []
    monkeypatch.setattr(admin, 'load', lambda path: deepcopy(data))
    monkeypatch.setattr(admin, 'save', lambda value, path: saved.append(deepcopy(value)))
    monkeypatch.setattr(admin, 'make_store', lambda *args: store)
    admin.configure('synthetic', 'second', region='eu', organization_id=data['connections']['primary']['organization_id'],
        project_id=data['connections']['primary']['project_id'], backend='linux-secret-service')
    assert 'second' in saved[-1]['connections']
    from orbitflow.secrets import SecretSelector
    admin.bind('synthetic', 'primary', SecretSelector(secret_id=ID))
    assert saved[-1]['bindings']['unms']['secret_id'] == ID
    status = admin.status('synthetic')
    assert 'old-synthetic' not in str(status)
    assert ' exact name ' not in str(status)
    admin.remove_binding('synthetic')
    assert not saved[-1]['bindings']
    assert store.items == {ID: 'old-synthetic'}
    admin.remove_token('synthetic', 'primary', ID)
    assert not store.items


def test_menu_probe_requires_confirmation_and_uses_supervision(tmp_path, monkeypatch):
    from orbitflow.menu import Console
    from orbitflow.secrets.console import CredentialsConsole
    from orbitflow.integrations.unms import collector
    calls = []
    monkeypatch.setattr(collector, 'supervise', lambda *args, **kwargs: calls.append((args, kwargs)) or {'ok': True})
    ui = Console(tmp_path / 'profile.toml', read=lambda prompt: 'n', write=lambda text: None)
    credentials = CredentialsConsole(ui)
    credentials.probe()
    assert not calls
    ui.read = lambda prompt: 'y'
    credentials.probe()
    assert len(calls) == 1 and calls[0][1]['startup_seconds'] == 60


def test_console_abort_and_hidden_input_never_reach_enrollment(tmp_path, monkeypatch):
    from orbitflow.menu import Console
    from orbitflow.secrets.console import CredentialsConsole
    from orbitflow.secrets import administration as admin
    calls = []
    monkeypatch.setattr(admin, 'enroll', lambda *args: calls.append(args))
    ui = Console(tmp_path / 'profile.toml', read=lambda prompt: 'primary', write=lambda text: None)
    credentials = CredentialsConsole(ui, hidden_reader=lambda prompt: (_ for _ in ()).throw(EOFError()))
    credentials.run_action(credentials.enroll)
    assert not calls
