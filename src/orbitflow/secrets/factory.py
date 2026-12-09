
"""Metadata-only factory; provider construction/retrieval belongs in supervised children."""
from . import Registration, SecretSelector, SecretError
from .config import load


def registration_for(integration, path):
    if integration != 'unms':
        raise SecretError('binding-unsupported')
    data = load(path)
    try:
        binding = data['bindings'][integration]
        connection = data['connections'][binding['connection']]
    except KeyError:
        raise SecretError('binding-missing: configure Credentials & integrations') from None
    from .bootstrap import make_store
    from .bitwarden import BitwardenProvider
    store = make_store(connection['backend'], data['installation_id'])
    provider = BitwardenProvider(connection['organization_id'], connection['project_id'], connection['region'],
        lambda: store.load(connection['reference']))
    return Registration(integration, SecretSelector(**{k:v for k,v in binding.items() if k != 'connection'}), provider)


def probe_worker(channel, path):
    registration_for('unms', path).retrieve()
    channel.send(('ready', None))
    channel.send(('result', {'ok': True, 'status': 'read-only-binding-test-passed'}))
