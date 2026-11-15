"""Explicit Linux collection/configuration worker; no network activity on import or saved GET.

The database-specific OS lock is held across recovery and all device work. It is
released by the kernel on process death. Never unlink this lock while deployed.
"""
from contextlib import contextmanager
import os
import subprocess
import sys
from threading import Event


@contextmanager
def worker_ownership(database):
    """Reject a second managed worker before it can recover or claim any jobs."""
    if sys.platform != 'linux':
        raise RuntimeError('Managed worker requires Linux')
    import fcntl
    path = database.path.with_name(database.path.name + '.worker.lock')
    descriptor = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    with os.fdopen(descriptor, 'a+b') as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError('Managed inventory worker already running') from None
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def teleport_ready(config):
    """Check operator login without capturing profile output or attempting login.

    This is a local session prerequisite, not a target reachability guarantee.
    Key/certificate existence is checked because Linux transport requires both.
    """
    from pathlib import Path
    if not all(path and Path(path).is_file() for path in
               (config.teleport_key_path, config.teleport_cert_path)):
        return False
    try:
        result = subprocess.run([config.tsh_path or 'tsh', '--proxy=' + config.proxy, 'status'],
                                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, timeout=10, check=False)
        return result.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def run_worker(jobs, transport_config, *, execution_config=None, stop=None,
               poll_seconds=2, readiness=teleport_ready,configuration_operations=None,configuration_observations=None):
    """Run authorized collection and confirmed predefined operations through shared execution.

    SIGTERM callers set stop to drain the current batch, then exit. Hard kills
    leave running collections interrupted and configuration work unknown at next
    exclusive startup, without replay. Expired Teleport leaves queued work untouched until operator login.
    """
    if not 0.1 <= poll_seconds <= 60:
        raise ValueError('Poll interval must be between 0.1 and 60 seconds')
    stop = stop if stop is not None else Event()
    with worker_ownership(jobs.database):
        jobs.recover()
        if configuration_operations is not None:configuration_operations.recover()
        if configuration_observations is not None:configuration_observations.recover()
        queues=[]
        if configuration_operations is not None:queues.append(lambda:configuration_operations.run_next(transport_config))
        if configuration_observations is not None:queues.append(lambda:configuration_observations.run_next(transport_config,execution_config=execution_config))
        queues.append(lambda:jobs.run_next(transport_config,execution_config=execution_config,authorize_actor=True))
        cursor=0
        try:
            while not stop.is_set():
                worked=False
                if readiness(transport_config) and not stop.is_set():
                    for offset in range(len(queues)):
                        if stop.is_set():break
                        selected=(cursor+offset)%len(queues)
                        if queues[selected]() is not None:
                            cursor=(selected+1)%len(queues)
                            worked=True
                            break
                if not worked:stop.wait(poll_seconds)
        finally:
            # KeyboardInterrupt/controlled exceptions do not leave a false running job.
            jobs.recover()
            if configuration_operations is not None:configuration_operations.recover()
            if configuration_observations is not None:configuration_observations.recover()
