"""Explicit native bootstrap stores; no discovery, plaintext or unlock fallback."""
import os
from pathlib import Path
import stat
import sys
from . import SecretError
from .config import uuid_text
from orbitflow.integrations.unms.privacy import link_free


class StoreError(SecretError):
    pass


def session_environment():
    """Accept only a same-user local filesystem D-Bus session, never TCP/overrides."""
    try:
        uid = os.geteuid()
        runtime = Path(os.environ['XDG_RUNTIME_DIR'])
        home = Path(os.environ['HOME'])
        if runtime != Path('/run/user') / str(uid):
            raise ValueError()
        for path in (runtime, home):
            link_free(path)
            info = path.stat()
            if not stat.S_ISDIR(info.st_mode) or info.st_uid != uid or info.st_mode & 0o022:
                raise ValueError()
        bus = runtime / 'bus'
        link_free(bus)
        info = bus.stat()
        if not stat.S_ISSOCK(info.st_mode) or info.st_uid != uid:
            raise ValueError()
        address = 'unix:path=' + str(bus)
        if os.environ['DBUS_SESSION_BUS_ADDRESS'] != address:
            raise ValueError()
        return {'HOME': str(home), 'XDG_RUNTIME_DIR': str(runtime), 'DBUS_SESSION_BUS_ADDRESS': address}
    except Exception:
        raise StoreError('bootstrap-session-unavailable: use same-user unlocked local SecretService session') from None


def _token(value):
    if not isinstance(value, str) or not value or len(value) > 4096 or any(ord(c) < 32 or ord(c) == 127 for c in value):
        raise StoreError('bootstrap-invalid')
    return value


class WindowsStore:
    def __init__(self, installation_id, *, native=None):
        self.installation_id = uuid_text(installation_id)
        if native is None:
            try:
                from win32ctypes.pywin32 import win32cred
                native = win32cred
            except ImportError:
                raise StoreError('bootstrap-dependency-missing') from None
        self.native = native

    def _target(self, reference):
        return 'OrbitFlow/' + self.installation_id + '/bootstrap/v1/' + uuid_text(reference)

    def put(self, reference, token):
        try:
            self.native.CredWrite(dict(Type=self.native.CRED_TYPE_GENERIC, TargetName=self._target(reference),
                UserName='OrbitFlow', CredentialBlob=_token(token),
                Persist=self.native.CRED_PERSIST_LOCAL_MACHINE, Comment='OrbitFlow bootstrap v1'), 0)
        except Exception:
            raise StoreError('bootstrap-write-failed') from None

    def load(self, reference):
        try:
            item = self.native.CredRead(TargetName=self._target(reference), Type=self.native.CRED_TYPE_GENERIC)
            if item['UserName'] != 'OrbitFlow' or item['Persist'] != self.native.CRED_PERSIST_LOCAL_MACHINE:
                raise ValueError()
            value = item['CredentialBlob']
            if isinstance(value, bytes):
                value = value.decode('utf-16-le')
            return _token(value)
        except Exception:
            raise StoreError('bootstrap-unavailable: check current OS identity and local item') from None

    def remove(self, reference):
        try:
            self.native.CredDelete(TargetName=self._target(reference), Type=self.native.CRED_TYPE_GENERIC)
        except Exception:
            raise StoreError('bootstrap-remove-failed') from None


class LinuxStore:
    def __init__(self, installation_id, *, collection=None):
        self.installation_id = uuid_text(installation_id)
        if collection is None:
            session_environment()
            try:
                import secretstorage
                self.bus = secretstorage.dbus_init()
                collection = secretstorage.get_default_collection(self.bus)
            except ImportError:
                raise StoreError('bootstrap-dependency-missing') from None
            except Exception:
                raise StoreError('bootstrap-unavailable: unlock existing same-user SecretService collection') from None
        self.collection = collection

    def _attributes(self, reference):
        return {'application': 'OrbitFlow', 'installation': self.installation_id,
                'kind': 'bootstrap-v1', 'reference': uuid_text(reference)}

    def _unlocked(self):
        if self.collection.is_locked():
            raise StoreError('bootstrap-locked: unlock existing collection outside OrbitFlow')

    def _item(self, reference):
        self._unlocked()
        items = list(self.collection.search_items(self._attributes(reference)))
        if len(items) != 1 or items[0].is_locked():
            raise StoreError('bootstrap-unavailable: missing, ambiguous or locked local item')
        return items[0]

    def put(self, reference, token):
        try:
            self._unlocked()
            self.collection.create_item('OrbitFlow bootstrap v1', self._attributes(reference),
                _token(token).encode('utf-8'), replace=False, content_type='text/plain; charset=utf8')
        except StoreError:
            raise
        except Exception:
            raise StoreError('bootstrap-write-failed') from None

    def load(self, reference):
        try:
            return _token(self._item(reference).get_secret().decode('utf-8'))
        except StoreError:
            raise
        except Exception:
            raise StoreError('bootstrap-unavailable') from None

    def remove(self, reference):
        try:
            self._item(reference).delete()
        except StoreError:
            raise
        except Exception:
            raise StoreError('bootstrap-remove-failed') from None


def make_store(backend, installation_id):
    if backend == 'windows-credential-manager' and sys.platform == 'win32':
        return WindowsStore(installation_id)
    if backend == 'linux-secret-service' and sys.platform == 'linux':
        return LinuxStore(installation_id)
    raise StoreError('bootstrap-platform-unsupported: select native Windows Credential Manager or Linux SecretService')
