"""Thin credential-setup adapter, deliberately independent of Teleport settings."""
from pathlib import Path
from . import SecretError, SecretSelector
from . import administration as admin


class CredentialsConsole:
    def __init__(self, console, *, hidden_reader=None):
        self.ui = console
        self.path = Path(console.profile).absolute().with_name('secret-bindings.toml')
        self.hidden_reader = hidden_reader

    def run_action(self, action):
        from orbitflow.menu import Cancelled
        try:
            action()
        except (Cancelled, EOFError, KeyboardInterrupt):
            self.ui.write('Cancelled; previous credentials/binding retained unless an explicitly confirmed removal completed.')
        except SecretError as error:
            # Only module-owned errors carry fixed, actionable application text.
            self.ui.write(str(error))
        except Exception as error:
            from . import public_code
            self.ui.write('Credential setup failed (' + public_code(error) + '); check protected paths and native store prerequisites. No backend details displayed.')

    def menu(self):
        actions = [('Configure Bitwarden connection', self.configure), ('Enroll/replace local bootstrap token', self.enroll),
                   ('Bind UNMS selector', self.bind), ('Masked status', self.status),
                   ('Confirmed read-only binding test', self.probe), ('Remove local UNMS binding', self.remove_binding),
                   ('Separately remove local bootstrap token', self.remove_token)]
        self.ui.write('On-demand per-user credentials; no remote token creation/revocation. Local OS-user trust is not app isolation.')
        self.ui.submenu('Credentials & integrations', [(label, lambda action=action: self.run_action(action)) for label, action in actions])

    def confirm(self, prompt):
        return self.ui.ask(prompt + ' [y/N]: ').lower() == 'y'

    def configure(self):
        name = self.ui.ask('Connection name (letters/digits/_/-): ')
        region = self.ui.ask('Bitwarden region [us/eu]: ')
        org = self.ui.ask('Organization UUID: ')
        project = self.ui.ask('Project UUID: ')
        backend = self.ui.ask('Explicit backend [windows-credential-manager/linux-secret-service]: ')
        if self.confirm('Save nonsecret connection metadata?'):
            admin.configure(self.path, name, region=region, organization_id=org, project_id=project, backend=backend)
            self.ui.write('Connection saved; bootstrap and vault access NOT VERIFIED.')

    def enroll(self):
        name = self.ui.ask('Existing connection name: ')
        token = admin.hidden_token(self.hidden_reader)
        if self.confirm('Store new local token version and switch connection reference?'):
            result = admin.enroll(self.path, name, token)
            self.ui.write('New local token version selected; old version retained. Verify before separately removing it. Previous reference: ' + result['previous_reference'])

    def bind(self):
        name = self.ui.ask('Existing connection name: ')
        kind = self.ui.ask('Selector [id/name] (UUID preferred): ')
        # Literal input bypasses Console.ask stripping/cancellation tokens. A name
        # can itself be "back" or have leading/trailing spaces; Ctrl-C cancels.
        literal = self.ui.read('Exact secret UUID/name (literal; Ctrl-C cancels): ')
        if kind not in {'id', 'name'}:
            raise SecretError('selector-invalid')
        selector = SecretSelector(**{('secret_id' if kind == 'id' else 'name'): literal})
        if self.confirm('Save UNMS binding?'):
            admin.bind(self.path, name, selector)
            self.ui.write('UNMS binding saved; permissions/visibility/completeness NOT VERIFIED.')

    def status(self):
        self.ui.write(str(admin.status(self.path)))

    def probe(self):
        if self.confirm('Read the bound secret from Bitwarden once (no controller access)?'):
            from orbitflow.integrations.unms.collector import supervise
            from .factory import probe_worker
            self.ui.write(str(supervise(probe_worker, (str(self.path),), startup_seconds=60, run_seconds=65)))

    def remove_binding(self):
        if self.confirm('Remove only the local UNMS binding (keep token and remote secret)?'):
            admin.remove_binding(self.path)
            self.ui.write('Local binding removed; local token retained; no remote changes.')

    def remove_token(self):
        name = self.ui.ask('Connection name: ')
        reference = self.ui.ask('Exact local reference UUID (current or retained version): ')
        if self.confirm('Permanently remove this local bootstrap version only (NOT remote revocation)?'):
            self.ui.write(str(admin.remove_token(self.path, name, reference)))
