"""Bounded collection and a reaped, single-process controller-I/O supervisor.

This is not a device worker pool. Credentials are retrieved inside the child;
IPC contains only fixed heartbeats and sanitized summaries, never credentials.
"""
from contextlib import contextmanager
import multiprocessing
import math
import os
import sys
from pathlib import Path
import threading
import time

from .client import Client
from .validation import stable


class CollectionError(Exception):
    pass


IDENTIFICATION = {
    'sites': ('id', 'name', 'parent', 'status', 'suspended', 'type', 'updated'),
    'devices': ('id', 'name', 'displayName', 'hostname', 'site', 'category', 'type', 'role', 'vendor', 'model'),
    'interfaces': ('name', 'displayName', 'description', 'type', 'mac'),
}


def project(row, family):
    if family == 'links':
        result = {key: row[key] for key in ('id', 'type', 'state', 'origin') if key in row}
        for side in ('from', 'to'):
            if side not in row:
                continue
            endpoint = row[side]
            if endpoint is None:
                result[side] = None
            else:
                result[side] = {kind: None if endpoint[kind] is None else project(endpoint[kind],
                    {'site': 'sites', 'device': 'devices', 'interface': 'interfaces'}[kind])
                    for kind in ('site', 'device', 'interface') if kind in endpoint}
        return result
    identification = row['identification']
    result = {'identification': {key: identification[key] for key in IDENTIFICATION[family] if key in identification}}
    if family == 'devices':
        if 'overview' in row:
            result['overview'] = {key: row['overview'][key] for key in ('status',) if key in (row['overview'] or {})}
        for key in ('ipAddress', 'ipAddressList'):
            if key in row:
                result[key] = row[key]
    if family == 'interfaces':
        for key in ('status', 'addresses'):
            if key in row:
                result[key] = row[key]
    return result


def _pass(client):
    start_version = client.version()
    sites = [project(row, 'sites') for row in client.sites()]
    devices = [project(row, 'devices') for row in client.devices()]
    interfaces = {row['identification']['id']: [project(port, 'interfaces') for port in
        client.interfaces(row['identification']['id'])] for row in devices}
    links = [project(row, 'links') for row in client.data_links()]
    end_version = client.version()
    if start_version.get('version') != end_version.get('version'):
        raise CollectionError('controller version drift')
    # Arrays are inventory sets; ordering is not structural change.
    for rows, key in ((sites, lambda r: r['identification']['id']),
                      (devices, lambda r: r['identification']['id']), (links, lambda r: r['id'])):
        rows.sort(key=key)
    for ports in interfaces.values():
        ports.sort(key=lambda r: r['identification']['name'])
    return {'version': {'version': start_version['version']}, 'sites': sites,
            'devices': devices, 'interfaces': interfaces, 'links': links}


def collect_into(client, stage, coverage):
    for attempt in range(2):
        first = _pass(client)
        second = _pass(client)
        if stable(first, second):
            return stage.seal(second, coverage, stable=True)
    return stage.seal(second, coverage, stable=False)


_spawn_lock = threading.Lock()


@contextmanager
def _child_environment():
    # Spawn is serialized only while inheriting the minimal allowlisted env.
    # No secret value is exported or copied to a worker argument/IPC.
    keep = {'SYSTEMROOT', 'WINDIR', 'USERPROFILE', 'APPDATA', 'LOCALAPPDATA', 'TEMP', 'TMP', 'TMPDIR'}
    with _spawn_lock:
        previous = dict(os.environ)
        clean = {k: v for k, v in previous.items() if k.upper() in keep}
        if sys.platform == 'linux':
            from orbitflow.secrets.bootstrap import session_environment, StoreError
            try:
                clean.update(session_environment())
            except StoreError:
                # Synthetic/offline targets do not need a credential session.
                # SecretService revalidates and fails closed in the consuming child.
                pass
        clean['PYTHONNOUSERSITE'] = '1'
        clean['PYTHONPATH'] = str(Path(__file__).parents[3])
        try:
            os.environ.clear()
            os.environ.update(clean)
            yield
        finally:
            os.environ.clear()
            os.environ.update(previous)


def _entry(target, connection, arguments, memory_bytes):
    try:
        if os.name == 'posix':
            import resource
            resource.setrlimit(resource.RLIMIT_AS, (memory_bytes, memory_bytes))
        target(connection, *arguments)
    except BaseException as error:
        try:
            from orbitflow.secrets import public_code
            connection.send(('error', public_code(error)))
        except (OSError, EOFError):
            pass
    finally:
        connection.close()


def _windows_job(process, memory_bytes):
    import ctypes
    from ctypes import wintypes
    size = ctypes.c_size_t
    class Basic(ctypes.Structure):
        _fields_ = [('PerProcessUserTimeLimit', ctypes.c_int64), ('PerJobUserTimeLimit', ctypes.c_int64),
                    ('LimitFlags', wintypes.DWORD), ('MinimumWorkingSetSize', size),
                    ('MaximumWorkingSetSize', size), ('ActiveProcessLimit', wintypes.DWORD),
                    ('Affinity', size), ('PriorityClass', wintypes.DWORD), ('SchedulingClass', wintypes.DWORD)]
    class IO(ctypes.Structure):
        _fields_ = [(name, ctypes.c_uint64) for name in ('ReadOperationCount', 'WriteOperationCount',
                    'OtherOperationCount', 'ReadTransferCount', 'WriteTransferCount', 'OtherTransferCount')]
    class Extended(ctypes.Structure):
        _fields_ = [('BasicLimitInformation', Basic), ('IoInfo', IO), ('ProcessMemoryLimit', size),
                    ('JobMemoryLimit', size), ('PeakProcessMemoryUsed', size), ('PeakJobMemoryUsed', size)]
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    kernel.CreateJobObjectW.restype = wintypes.HANDLE
    kernel.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    kernel.SetInformationJobObject.restype = wintypes.BOOL
    kernel.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    kernel.AssignProcessToJobObject.restype = wintypes.BOOL
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    job = kernel.CreateJobObjectW(None, None)
    if not job:
        raise CollectionError('collector memory containment unavailable')
    limits = Extended()
    limits.BasicLimitInformation.LimitFlags = 0x100 | 0x2000  # process commit cap; kill on close
    limits.ProcessMemoryLimit = memory_bytes
    if (not kernel.SetInformationJobObject(job, 9, ctypes.byref(limits), ctypes.sizeof(limits))
            or not kernel.AssignProcessToJobObject(job, wintypes.HANDLE(process.sentinel))):
        kernel.CloseHandle(job)
        raise CollectionError('collector memory containment unavailable')
    return lambda: kernel.CloseHandle(job)


def supervise(target, arguments, *, startup_seconds=60, request_seconds=60, run_seconds=5400, memory_bytes=1024**3):
    if (not isinstance(startup_seconds, (int, float)) or not math.isfinite(startup_seconds)
            or not 0 < startup_seconds <= 60):
        raise CollectionError('invalid startup budget')
    context = multiprocessing.get_context('spawn')
    parent, child = context.Pipe(duplex=False)
    process = context.Process(target=_entry, args=(target, child, arguments, memory_bytes), daemon=False)
    deadline = time.monotonic() + run_seconds
    startup_deadline = time.monotonic() + startup_seconds
    ready = False
    outstanding = None
    result = None
    close_job = lambda: None
    try:
        with _child_environment():
            process.start()
        if os.name == 'nt':
            close_job = _windows_job(process, memory_bytes)
        child.close()
        while True:
            now = time.monotonic()
            if not ready and now >= startup_deadline:
                raise CollectionError('collector startup deadline exceeded')
            if now >= deadline or (outstanding is not None and now - outstanding >= request_seconds):
                raise CollectionError('collector deadline exceeded')
            try:
                available = parent.poll(0.02)
            except (EOFError, BrokenPipeError):
                break
            if available:
                try:
                    event, value = parent.recv()
                except (EOFError, BrokenPipeError):
                    break
                if event == 'ready':
                    if ready or value is not None:
                        raise CollectionError('invalid collector heartbeat')
                    ready = True
                elif event == 'request-start':
                    if outstanding is not None:
                        raise CollectionError('invalid collector heartbeat')
                    outstanding = time.monotonic()
                elif event == 'request-finish':
                    outstanding = None
                elif event == 'result':
                    result = value
                elif event == 'error':
                    from orbitflow.secrets import PUBLIC_CODES
                    if not isinstance(value, str) or value not in PUBLIC_CODES:
                        raise CollectionError('collection failed; details suppressed')
                    raise CollectionError(value)
                else:
                    raise CollectionError('collection failed; details suppressed')
            elif not process.is_alive():
                break
        process.join(timeout=1)
        if process.is_alive() or process.exitcode != 0 or result is None or outstanding is not None:
            raise CollectionError('collector did not complete')
        return result
    finally:
        child.close()
        parent.close()
        if process.pid is not None:
            if process.is_alive():
                process.terminate()
                process.join(timeout=5)
            if process.is_alive():
                process.kill()
                process.join(timeout=5)
            if process.is_alive():
                raise CollectionError('collector termination could not be verified')
            process.close()
        close_job()


def collection_worker(connection, config, stage_path):
    from orbitflow.secrets.factory import registration_for
    from .staging import Stage
    from .validation import Coverage
    registration = registration_for(config['binding'], config['bindings_path'])
    secret = registration.retrieve()
    connection.send(('ready', None))
    coverage = None if config.get('coverage') is None else Coverage(**config['coverage'])
    with Client(config['origin'], secret, heartbeat=lambda event: connection.send((event, None))) as client:
        frozen = collect_into(client, Stage(stage_path), coverage)
    connection.send(('result', {'run_id': frozen['run_id'], 'digest': frozen['digest'],
                               'validation': frozen['validation']}))
