"""Saved local service diagnostics; no SSH/Teleport/device calls on health GET."""
import os
import shutil
import sys


def worker_state(database):
    if sys.platform!='linux':return 'unsupported'
    import fcntl
    path=database.path.with_name(database.path.name+'.worker.lock')
    try:
        descriptor=os.open(path,os.O_RDONLY|os.O_NOFOLLOW)
    except FileNotFoundError:return 'not_running'
    except OSError:return 'unavailable'
    with os.fdopen(descriptor,'rb') as file:
        try:
            fcntl.flock(file,fcntl.LOCK_EX|fcntl.LOCK_NB)
            fcntl.flock(file,fcntl.LOCK_UN)
            return 'not_running'
        except BlockingIOError:return 'running'
        except OSError:return 'unavailable'


def health(database):
    with database.engine.connect() as c:
        c.exec_driver_sql('BEGIN')
        c.exec_driver_sql('SELECT 1').scalar_one()
        states=dict(c.exec_driver_sql('SELECT state,count(*) FROM inventory_jobs GROUP BY state').all())
        configuration_states=dict(c.exec_driver_sql('SELECT state,count(*) FROM configuration_operations GROUP BY state').all())
        observation_states=dict(c.exec_driver_sql('SELECT state,count(*) FROM configuration_observation_jobs GROUP BY state').all())
        manual_states=dict(c.exec_driver_sql('SELECT state,count(*) FROM manual_operations GROUP BY state').all())
        revision=c.exec_driver_sql('SELECT version_num FROM alembic_version').scalar_one()
    try:
        usage=shutil.disk_usage(database.path.parent)
        storage=dict(total_bytes=usage.total,free_bytes=usage.free)
    except OSError:storage=None
    return dict(status='ok' if storage is not None else 'degraded',database='available',schema_revision=revision,
                worker=worker_state(database),jobs=states,configuration_operations=configuration_states,configuration_observation_jobs=observation_states,manual_operations=manual_states,storage=storage)
