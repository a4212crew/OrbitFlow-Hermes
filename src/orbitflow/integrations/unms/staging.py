"""Exclusive, bounded per-run SQLite with a content-bound sealed manifest."""
from contextlib import contextmanager
from dataclasses import asdict
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import sqlite3
import uuid

from .privacy import StageError, link_free, private_path
from .validation import Coverage, canonical, digest, validate

MAX_STAGE_BYTES = 1024**3
MAX_DATA_BYTES = 512*1024**2
RETENTION_SECONDS = 24 * 3600


def process_active(pid):
    if type(pid) is not int or pid <= 0:
        raise StageError('invalid staging process lease')
    if os.name == 'nt':
        import ctypes
        from ctypes import wintypes
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel.OpenProcess.restype = wintypes.HANDLE
        kernel.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        handle = kernel.OpenProcess(0x1000, False, pid)
        if not handle:
            if ctypes.get_last_error() == 87:  # invalid PID, not access denied
                return False
            raise StageError('staging lease liveness unavailable')
        try:
            code = wintypes.DWORD()
            if not kernel.GetExitCodeProcess(handle, ctypes.byref(code)):
                raise StageError('staging lease liveness unavailable')
            return code.value == 259
        finally:
            kernel.CloseHandle(handle)
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        raise StageError('staging lease liveness unavailable') from None


def now():
    return datetime.now(timezone.utc).isoformat()


class Stage:
    def __init__(self, path, *, owned=False):
        self.path = Path(path)
        self._owned = owned

    @classmethod
    def create(cls, root, *, source_id, origin, visibility, expected_head):
        root = Path(root)
        private_path(root)
        aggregate = 0
        for directory in root.iterdir():
            if not directory.name.startswith('unms-'):
                continue  # never inspect or remove unrelated entries
            try:
                if str(uuid.UUID(directory.name[5:])) != directory.name[5:]:
                    continue
            except ValueError:
                continue
            link_free(directory)
            candidate = cls(directory / 'stage.sqlite')
            candidate._bounds()
            with candidate._connect(readonly=True) as c:
                raw, sealed = c.execute('SELECT payload,digest FROM manifest WHERE id=1').fetchone()
            lease = json.loads(raw)
            age = (datetime.now(timezone.utc) - datetime.fromisoformat(lease['started_at'])).total_seconds()
            if sealed is not None and age > RETENTION_SECONDS and not process_active(lease['owner_pid']):
                candidate.cleanup_expired()
            else:
                aggregate += sum(file.stat().st_size for file in directory.iterdir())
        if aggregate:
            # A dedicated root reserves the whole budget for one producer.
            # Parallel collectors must use separate qualified roots; CAS still
            # serializes their source promotion. Retained generations keep the
            # reservation until receipt cleanup or expired/inactive cleanup.
            raise StageError('aggregate staging budget already reserved')
        if aggregate + 65536 > MAX_STAGE_BYTES:
            raise StageError('aggregate staging budget exceeded')
        if shutil.disk_usage(root).free < MAX_STAGE_BYTES:
            raise StageError('staging free space budget unavailable')
        run_id = str(uuid.uuid4())
        directory = root / ('unms-' + run_id)
        reservation = root / '.unms-reservation'
        try:
            fd = os.open(reservation, os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, 'O_BINARY', 0), 0o600)
        except FileExistsError:
            raise StageError('aggregate staging budget already reserved') from None
        try:
            os.write(fd, run_id.encode('ascii'))
            os.fsync(fd)
        finally:
            os.close(fd)
        result = cls(directory / 'stage.sqlite')
        try:
            directory.mkdir(mode=0o700)
            result._owned = True
            private_path(reservation)
            private_path(directory)
            fd = os.open(result.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, 'O_BINARY', 0), 0o600)
            os.close(fd)
            private_path(result.path)
            with result._connect() as c:
                c.execute('CREATE TABLE staged_records (family TEXT NOT NULL, identity TEXT NOT NULL, payload TEXT NOT NULL, PRIMARY KEY(family,identity))')
                c.execute('CREATE TABLE manifest (id INTEGER PRIMARY KEY CHECK(id=1), payload TEXT NOT NULL, digest TEXT)')
                manifest = {'run_id': run_id, 'source_id': source_id, 'origin': origin,
                            'visibility': visibility, 'expected_head': expected_head, 'started_at': now(),
                            'owner_pid': os.getpid()}
                c.execute('INSERT INTO manifest VALUES(1,?,NULL)', (canonical(manifest),))
            return result
        except BaseException:
            result.close()
            raise

    @contextmanager
    def _connect(self, *, readonly=False):
        private_path(self.path)
        uri = self.path.absolute().as_uri() + ('?mode=ro' if readonly else '?mode=rw')
        c = sqlite3.connect(uri, uri=True, timeout=5)
        c.execute('PRAGMA foreign_keys=ON')
        c.execute('PRAGMA busy_timeout=5000')
        c.execute('PRAGMA temp_store=MEMORY')
        c.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 32*1024**2)
        if readonly:
            c.execute('PRAGMA query_only=ON')
        else:
            c.execute('PRAGMA journal_mode=DELETE')
            c.execute('PRAGMA synchronous=FULL')
            # Reserve half for DELETE rollback journal plus small ownership file.
            c.execute(f'PRAGMA max_page_count={max(1, MAX_STAGE_BYTES//8192 - 1)}')
        try:
            with c:
                yield c
        finally:
            c.close()

    def seal(self, data, coverage, *, stable):
        if len(canonical(data).encode('utf-8')) > MAX_DATA_BYTES:
            raise StageError('staging data budget exceeded')
        with self._connect() as c:
            manifest_json, sealed = c.execute('SELECT payload,digest FROM manifest WHERE id=1').fetchone()
            if sealed is not None:
                raise StageError('stage already sealed')
            manifest = json.loads(manifest_json)
            validation = validate(data, coverage, manifest['origin'], manifest['visibility'])
            validation['stable'] = bool(stable)
            validation['eligible'] = validation['eligible'] and bool(stable)
            manifest.update({'finished_at': now(), 'validation': validation,
                             'coverage': None if coverage is None else asdict(coverage),
                             'version': data['version']})
            records = []
            for family in ('sites', 'devices', 'links'):
                for row in data[family]:
                    key = row['id'] if family == 'links' else row['identification']['id']
                    records.append((family, canonical([key]), canonical(row)))
            for device, interfaces in data['interfaces'].items():
                # Store an explicit device response even when empty.
                records.append(('interfaces', canonical([device]), canonical(interfaces)))
            c.executemany('INSERT INTO staged_records VALUES(?,?,?)', records)
            content = {'manifest': manifest, 'records': sorted(records)}
            c.execute('UPDATE manifest SET payload=?,digest=? WHERE id=1', (canonical(manifest), digest(content)))
        self._bounds()
        return self._load()

    def _bounds(self):
        total = 0
        for path in self.path.parent.iterdir():
            link_free(path)
            if path.name not in {'stage.sqlite', 'stage.sqlite-journal', 'stage.sqlite-wal', 'stage.sqlite-shm'}:
                raise StageError('unexpected staging file')
            total += path.stat().st_size
        if total > MAX_STAGE_BYTES:
            raise StageError('staging disk budget exceeded')

    def read(self):
        frozen = self._load()
        age = (datetime.now(timezone.utc) - datetime.fromisoformat(frozen['started_at'])).total_seconds()
        if not 0 <= age <= RETENTION_SECONDS:
            raise StageError('staging retention lease expired')
        return frozen

    def cleanup_expired(self):
        frozen = self._load()
        if self.path.name != 'stage.sqlite' or self.path.parent.name != 'unms-' + frozen['run_id']:
            raise StageError('unrecognized staging ownership')
        age = (datetime.now(timezone.utc) - datetime.fromisoformat(frozen['started_at'])).total_seconds()
        if age <= RETENTION_SECONDS:
            return False
        if process_active(frozen['owner_pid']):
            raise StageError('active staging lease cannot be removed')
        self._owned = True
        self.close()
        return True

    def _load(self):
        self._bounds()
        with self._connect(readonly=True) as c:
            if c.execute('PRAGMA integrity_check').fetchone()[0] != 'ok' or c.execute('PRAGMA foreign_key_check').fetchall():
                raise StageError('staging integrity failure')
            payload, checksum = c.execute('SELECT payload,digest FROM manifest WHERE id=1').fetchone()
            manifest = json.loads(payload)
            records = c.execute('SELECT family,identity,payload FROM staged_records ORDER BY family,identity,payload').fetchall()
            if checksum is None or digest({'manifest': manifest, 'records': records}) != checksum:
                raise StageError('staging digest mismatch')
        data = {'version': manifest['version'], 'sites': [], 'devices': [], 'links': [], 'interfaces': {}}
        for family, identity, row in records:
            if family == 'interfaces':
                data[family][json.loads(identity)[0]] = json.loads(row)
            elif family in {'sites', 'devices', 'links'}:
                data[family].append(json.loads(row))
            else:
                raise StageError('unknown staging family')
        coverage = None if manifest['coverage'] is None else Coverage(**manifest['coverage'])
        validation = validate(data, coverage, manifest['origin'], manifest['visibility'])
        validation['stable'] = manifest['validation']['stable']
        validation['eligible'] = validation['eligible'] and validation['stable']
        if validation != manifest['validation']:
            raise StageError('staging validation changed')
        return {**manifest, 'data': data, 'digest': checksum}

    def close(self):
        if self._owned:
            # Delete only this exclusively created run's known files, never recurse
            # through unknown directories or sweep another run's crash leftovers.
            reservation = self.path.parent.parent / '.unms-reservation'
            link_free(reservation)
            if reservation.stat().st_size > 64 or reservation.read_bytes() != self.path.parent.name[5:].encode('ascii'):
                raise StageError('staging reservation changed; cleanup refused')
            files = list(self.path.parent.iterdir())
            for path in files:
                link_free(path)
                if path.name not in {'stage.sqlite', 'stage.sqlite-journal', 'stage.sqlite-wal', 'stage.sqlite-shm'}:
                    raise StageError('cleanup contains unknown files')
            for path in files:
                path.unlink()
            self.path.parent.rmdir()
            reservation.unlink()
            self._owned = False

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
