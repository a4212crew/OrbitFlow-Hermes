"""Local OS-authorized SQLite snapshots and non-overwriting offline restore.

Application SQLite is only one component of an installation backup. Workbook,
protected configuration authority keys/artifacts and retained sources must be
coordinated separately by the operator. This module never executes jobs/devices.
"""
from contextlib import closing
from datetime import datetime,timezone
import hashlib
import json
import os
from pathlib import Path
import sqlite3
from uuid import uuid4

from .database import ApplicationDatabase
from .security import audit


class MaintenanceError(ValueError):
    """Fixed safe maintenance diagnostic; never includes raw database errors."""


def _safe(path):
    path=Path(path).absolute()
    if path.resolve()!=path:raise MaintenanceError('Maintenance paths must not traverse links')
    return path


def _digest(path):
    result=hashlib.sha256()
    with path.open('rb') as file:
        for block in iter(lambda:file.read(1024*1024),b''):result.update(block)
    return result.hexdigest()


def _readonly(path):
    return sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)


def _check(connection):
    if connection.execute('PRAGMA integrity_check').fetchall()!=[('ok',)]:raise MaintenanceError('Database integrity check failed')
    if connection.execute('PRAGMA foreign_key_check').fetchone() is not None:raise MaintenanceError('Database reference check failed')
    from alembic.script import ScriptDirectory
    head=ScriptDirectory(str(Path(__file__).parent/'migrations')).get_current_head()
    if connection.execute('SELECT version_num FROM alembic_version').fetchall()!=[(head,)]:
        raise MaintenanceError('Restore requires the matching application schema version')
    if connection.execute('SELECT version FROM schema_version').fetchall()!=[(1,)]:raise MaintenanceError('Unsupported application schema')


def backup(database,root='outputs/backups/application'):
    """Take a consistent SQLite online snapshot; audit intent precedes copying."""
    root=_safe(root)
    operation=str(uuid4())
    try:
        with database.transaction() as c:audit(c,'local_maintenance','database_backup_requested',operation)
    except Exception:
        raise MaintenanceError('Backup intent could not be recorded; no snapshot was created') from None
    folder=root/operation
    stage=folder/'application.partial'
    target=folder/'application.sqlite'
    try:
        folder.mkdir(parents=True,mode=0o700)
        os.close(os.open(stage,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600))
        with closing(_readonly(_safe(database.path))) as source,closing(sqlite3.connect(stage)) as destination:
            source.backup(destination,pages=256,sleep=0.01)
            _check(destination)
        stage.chmod(0o600)
        with stage.open('r+b') as file:os.fsync(file.fileno())
        manifest=dict(format=1,operation_id=operation,created_at=datetime.now(timezone.utc).isoformat(),sha256=_digest(stage),size_bytes=stage.stat().st_size)
        os.link(stage,target)
        stage.unlink()
        manifest_path=folder/'manifest.json'
        with manifest_path.open('x',encoding='utf-8') as file:
            os.chmod(manifest_path,0o600)
            json.dump(manifest,file,sort_keys=True);file.write('\n');file.flush();os.fsync(file.fileno())
        with database.transaction() as c:audit(c,'local_maintenance','database_backup_completed',operation)
        return folder
    except Exception:
        # Preserve partial evidence. No failed/partial snapshot is automatically
        # used for restore; the operator must inspect intent/completion records.
        raise MaintenanceError('Backup failed or completion recording is uncertain; inspect protected backup and audit') from None


def restore(folder,destination):
    """Restore into a new path only; revoke sessions and interrupt pending jobs.

    Stop all application/worker services before operator-managed cutover. Existing
    databases, sidecars and unrelated files are never overwritten or removed.
    """
    folder=_safe(folder)
    destination=_safe(destination)
    if any(path.exists() or path.is_symlink() for path in (destination,Path(str(destination)+'-wal'),Path(str(destination)+'-shm'))):
        raise MaintenanceError('Restore destination or SQLite sidecars already exist')
    source=_safe(folder/'application.sqlite')
    manifest_path=_safe(folder/'manifest.json')
    stage=None
    try:
        if manifest_path.stat().st_size>4096:raise MaintenanceError('Invalid backup manifest')
        manifest=json.loads(manifest_path.read_text())
        if (set(manifest)!={'format','operation_id','created_at','sha256','size_bytes'} or manifest['format']!=1
                or type(manifest['size_bytes']) is not int or source.stat().st_size!=manifest['size_bytes']
                or _digest(source)!=manifest['sha256']):raise MaintenanceError('Backup integrity mismatch')
        destination.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
        stage=destination.parent/('.restore-'+uuid4().hex+'.sqlite')
        os.close(os.open(stage,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600))
        with closing(_readonly(source)) as original,closing(sqlite3.connect(stage)) as restored:
            _check(original)
            original.backup(restored,pages=256,sleep=0.01)
            _check(restored)
        stage.chmod(0o600)
        database=ApplicationDatabase(stage,pooled=False)
        try:
            with database.transaction() as c:
                c.exec_driver_sql('DELETE FROM sessions')
                # Restoring an old queue is never permission to repeat work.
                c.exec_driver_sql("UPDATE inventory_jobs SET state=CASE WHEN EXISTS(SELECT 1 FROM job_cancellations r WHERE r.job_id=inventory_jobs.job_id) THEN 'cancelled' ELSE 'interrupted' END,error_category=CASE WHEN EXISTS(SELECT 1 FROM job_cancellations r WHERE r.job_id=inventory_jobs.job_id) THEN 'cancelled' ELSE NULL END WHERE state IN ('queued','running')")
                c.exec_driver_sql("UPDATE configuration_operations SET state='unknown',started_at=COALESCE(started_at,?),updated_at=? WHERE state IN ('preparing','awaiting_confirmation','queued','running')",(datetime.now(timezone.utc).isoformat(),datetime.now(timezone.utc).isoformat()))
                c.exec_driver_sql("UPDATE configuration_observation_jobs SET state=CASE WHEN cancellation_requested=1 THEN 'cancelled' ELSE 'interrupted' END,updated_at=? WHERE state IN ('queued','running')",(datetime.now(timezone.utc).isoformat(),))
                c.exec_driver_sql("UPDATE manual_operations SET state='unknown',updated_at=? WHERE state IN ('awaiting_confirmation','running')",(datetime.now(timezone.utc).isoformat(),))
                audit(c,'local_maintenance','database_restore_completed',manifest['operation_id'])
        finally:database.close()
        with stage.open('r+b') as file:os.fsync(file.fileno())
        # Same-directory hard link atomically refuses an existing destination.
        os.link(stage,destination)
        stage.unlink()
        return destination
    except Exception:
        raise MaintenanceError('Restore failed validation or publication; destination was not authorized for overwrite') from None
