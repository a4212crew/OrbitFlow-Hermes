"""Thin bridge to administrator-pinned Windows helper bytes, not enrollment.

The path, SHA256 and project are trusted installation configuration, never
request inputs. Hash pinning is integrity, not a vault permission boundary.
"""
import argparse
import builtins
import ctypes
from ctypes import wintypes
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess

from . import SecretError, SecretSelector, SecretValue


class WindowsBotVaultProvider:
    def __init__(self, helper_path, helper_sha256: str, project_id: str):
        self._path = Path(helper_path)
        if (not self._path.is_absolute() or not isinstance(helper_sha256, str)
                or not re.fullmatch('[0-9a-f]{64}', helper_sha256)
                or not isinstance(project_id, str) or not project_id):
            raise SecretError('Trusted helper configuration unavailable')
        self._digest = helper_sha256
        self._project = project_id

    def get_secret(self, selector: SecretSelector) -> SecretValue:
        try:
            if os.name != 'nt' or not isinstance(selector, SecretSelector):
                raise ValueError()
            # Check ancestors as well as the final file; never resolve a link first.
            for path in (*reversed(self._path.parents), self._path):
                info = path.lstat()
                if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & 0x400:
                    raise ValueError()
            before = self._path.stat()
            if not stat.S_ISREG(before.st_mode) or before.st_size > 65536:
                raise ValueError()
            with self._path.open('rb') as stream:
                opened = os.fstat(stream.fileno())
                source = stream.read(65537)
                after = os.fstat(stream.fileno())
            if (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns) != (
                    opened.st_dev, opened.st_ino, opened.st_size, opened.st_mtime_ns):
                raise ValueError()
            if (opened.st_size, opened.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
                raise ValueError()
            if hashlib.sha256(source).hexdigest() != self._digest:
                raise ValueError()
            # No helper-directory/cwd insertion into sys.path. Resolve only the
            # helper's known stdlib imports to modules this adapter already owns.
            modules = {'re': re, 'argparse': argparse, 'ctypes': ctypes,
                       'ctypes.wintypes': wintypes, 'json': json, 'os': os,
                       'pathlib': __import__('pathlib'), 'subprocess': subprocess}
            def trusted_import(name, globals=None, locals=None, fromlist=(), level=0):
                if level or name not in modules:
                    raise ImportError('Unapproved helper dependency')
                return modules[name]
            safe_builtins = dict(vars(builtins), __import__=trusted_import)
            namespace = {'__builtins__': safe_builtins, '__name__': '_orbitflow_trusted_vault',
                         '__file__': str(self._path)}
            exec(compile(source, str(self._path), 'exec'), namespace)
            if namespace.get('PROJECT_ID') != self._project or not callable(namespace.get('get_secret')):
                raise ValueError()
            return SecretValue(namespace['get_secret'](name=selector.name, secret_id=selector.secret_id))
        except Exception:
            raise SecretError('Trusted Windows vault helper unavailable') from None
