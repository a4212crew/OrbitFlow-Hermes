"""Versioned nonsecret bindings, independent of the strict Teleport profile."""
import json
import os
from pathlib import Path
import re
import tempfile
import tomllib
from . import SecretError, SecretSelector
from orbitflow.integrations.unms.privacy import private_path

BINDINGS = Path('data/sys_config/secret-bindings.toml')
BACKENDS = {'windows-credential-manager', 'linux-secret-service'}


def uuid_text(value):
    SecretSelector(secret_id=value)
    return value


def validate(data):
    try:
        if set(data) != {'version', 'installation_id', 'connections', 'bindings'} or type(data['version']) is not int or data['version'] != 1:
            raise ValueError()
        uuid_text(data['installation_id'])
        if not isinstance(data['connections'], dict) or not isinstance(data['bindings'], dict):
            raise ValueError()
        if len(data['connections']) > 100 or set(data['bindings']) - {'unms'}:
            raise ValueError()
        for name, item in data['connections'].items():
            if not isinstance(name, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,64}', name):
                raise ValueError()
            required = {'provider', 'region', 'organization_id', 'project_id', 'backend', 'reference'}
            if not required <= set(item) or set(item) - required - {'retired_references'}:
                raise ValueError()
            retired = item.get('retired_references', [])
            if not isinstance(retired, list) or len(retired) > 128 or len(set(retired)) != len(retired) or item['reference'] in retired:
                raise ValueError()
            for reference in retired:
                uuid_text(reference)
            if item['provider'] != 'bitwarden-sdk' or item['region'] not in {'us', 'eu'} or item['backend'] not in BACKENDS:
                raise ValueError()
            for key in ('organization_id', 'project_id', 'reference'):
                uuid_text(item[key])
        for integration, item in data['bindings'].items():
            if set(item) not in ({'connection', 'name'}, {'connection', 'secret_id'}) or item['connection'] not in data['connections']:
                raise ValueError()
            SecretSelector(**{k:v for k,v in item.items() if k != 'connection'})
        return data
    except Exception:
        raise SecretError('bindings-invalid') from None


def load(path=BINDINGS):
    try:
        path = Path(path).absolute()
        private_path(path.parent)
        private_path(path)
        if path.stat().st_size > 1024*1024:
            raise ValueError()
        with path.open('rb') as source:
            return validate(tomllib.load(source))
    except SecretError:
        raise
    except Exception:
        raise SecretError('bindings-unavailable: qualify protected path and metadata') from None


def save(data, path=BINDINGS):
    validate(data)
    path = Path(path).absolute()
    temporary = None
    try:
        private_path(path.parent)
        if path.exists() or path.is_symlink():
            private_path(path)
        lines = ['version = 1', 'installation_id = ' + json.dumps(data['installation_id'])]
        # JSON basic strings are compatible with TOML except JSON surrogate escapes;
        # ensure_ascii=False retains exact Unicode identifiers without such escapes.
        for section in ('connections', 'bindings'):
            lines.append(f'[{section}]')
            for name, item in data[section].items():
                lines.append(f'[{section}.{json.dumps(name, ensure_ascii=False)}]')
                lines.extend(f'{key} = {json.dumps(value, ensure_ascii=False)}' for key, value in item.items())
        text = '\n'.join(lines) + '\n'
        if len(text.encode('utf-8')) > 1024 * 1024:
            raise ValueError()
        # Validate the serialized form too, before touching the existing file.
        validate(tomllib.loads(text))
        fd, temporary = tempfile.mkstemp(dir=path.parent, prefix='.secret-bindings-', suffix='.tmp')
        with os.fdopen(fd, 'w', encoding='utf-8', newline='\n') as destination:
            destination.write(text)
            destination.flush()
            os.fsync(destination.fileno())
        private_path(Path(temporary))
        if path.exists():
            private_path(path)
        os.replace(temporary, path)
    except Exception:
        raise SecretError('bindings-save-failed: previous binding retained') from None
    finally:
        if temporary is not None:
            Path(temporary).unlink(missing_ok=True)
