"""Local administrative operations; no remote-vault mutation or implicit enrollment."""
from copy import deepcopy
import getpass
from pathlib import Path
from uuid import uuid4
import warnings
from . import SecretError
from .bootstrap import make_store, _token
from .config import load, save, validate


def hidden_token(reader=None):
    # A warning is promoted before getpass's insecure fallback can read/echo.
    with warnings.catch_warnings():
        warnings.simplefilter('error', getpass.GetPassWarning)
        try:
            return _token((reader or getpass.getpass)('Already-authorized machine token (hidden; Ctrl-C cancels): '))
        except getpass.GetPassWarning:
            raise SecretError('hidden-input-unavailable: use a secure interactive terminal') from None


def configure(path, name, **connection):
    if Path(path).exists():
        data = load(path)
    else:
        data = {'version': 1, 'installation_id': str(uuid4()), 'connections': {}, 'bindings': {}}
    if name in data['connections']:
        raise SecretError('connection-exists: use a new name to change connection identity')
    data['connections'][name] = dict(provider='bitwarden-sdk', reference=str(uuid4()), **connection)
    save(validate(data), path)


def enroll(path, name, token):
    _token(token)
    data = deepcopy(load(path))
    try:
        connection = data['connections'][name]
    except KeyError:
        raise SecretError('connection-missing') from None
    store = make_store(connection['backend'], data['installation_id'])
    old_reference = connection['reference']
    new_reference = str(uuid4())
    connection['reference'] = new_reference
    connection['retired_references'] = [*connection.get('retired_references', []), old_reference]
    validate(data)
    try:
        store.put(new_reference, token)
        save(data, path)
    except BaseException:
        try:
            current = load(path)
        except Exception:
            raise SecretError('replacement-state-unverified; new local version retained; reference=' + new_reference) from None
        if current['installation_id'] != data['installation_id']:
            raise SecretError('replacement-state-unverified; new local version retained; reference=' + new_reference) from None
        if any(new_reference in [item['reference'], *item.get('retired_references', [])]
               for item in current['connections'].values()):
            # Atomic rename may have completed immediately before cancellation.
            # Never delete a now-selected version or invent cross-store rollback.
            raise SecretError('replacement-committed-before-interruption; selected and previous local versions retained') from None
        # Never delete the previous version. Only this newly-owned item may be
        # compensated. An interrupted/unreachable store can leave this exact
        # nonsecret reference for explicitly confirmed later cleanup.
        try:
            store.remove(new_reference)
        except Exception:
            raise SecretError('replacement-not-committed; previous reference retained; cleanup reference=' + new_reference) from None
        raise
    return {'status': 'local-token-replaced', 'previous_reference': old_reference,
            'cleanup': 'previous version retained; remove separately after verification'}


def bind(path, name, selector):
    data = deepcopy(load(path))
    if name not in data['connections']:
        raise SecretError('connection-missing')
    data['bindings']['unms'] = dict(connection=name, **({'name': selector.name} if selector.name is not None else {'secret_id': selector.secret_id}))
    save(data, path)


def status(path):
    data = load(path)
    # No bootstrap load, SDK construction, selector or token display on status.
    return {'connections': len(data['connections']), 'unms': 'configured-unverified' if 'unms' in data['bindings'] else 'not-bound',
            'tokens': 'not-read', 'live_completeness': 'NOT VERIFIED'}


def remove_binding(path):
    data = deepcopy(load(path))
    data['bindings'].pop('unms', None)
    save(data, path)


def remove_token(path, name, reference):
    data = load(path)
    try:
        connection = data['connections'][name]
    except KeyError:
        raise SecretError('connection-missing') from None
    if reference not in [connection['reference'], *connection.get('retired_references', [])]:
        raise SecretError('reference-not-owned-by-connection')
    make_store(connection['backend'], data['installation_id']).remove(reference)
    return {'status': 'local-token-removed', 'remote_token': 'not-revoked'}
