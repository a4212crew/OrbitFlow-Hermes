"""Offline coordinated installation bundles; private files, no extraction overwrite.

Stop API/worker and standalone CLI writers before invoking. OS service/source
leases and an application writer reservation prevent managed work during copying.
Bundles contain protected credentials/keys/captures: keep them on private storage.
"""
from contextlib import ExitStack,closing
from pathlib import Path,PurePosixPath
from uuid import uuid4
from datetime import datetime,timezone
import json
import os
import sqlite3
import stat

from .maintenance import MaintenanceError,_safe,_digest,_readonly,_check
from .security import audit
from .service_lifecycle import api_ownership
from .worker import worker_ownership
from orbitflow.result_spool import _lease
from .database import ApplicationDatabase

MAX_FILES=100000
MAX_MANIFEST=32*1024*1024


def _sync_tree(root):
    for current,_,_ in os.walk(root,topdown=False):
        fd=os.open(current,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
        try:os.fsync(fd)
        finally:os.close(fd)


def _private_copy(source,target):
    if source.resolve()!=source:raise MaintenanceError('Linked installation entry')
    fd=os.open(source,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,'rb') as original:
        metadata=os.fstat(original.fileno())
        if not stat.S_ISREG(metadata.st_mode) or metadata.st_nlink!=1:raise MaintenanceError('Unsafe installation file')
        header=original.read(16);original.seek(0)
        target.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
        descriptor=os.open(target,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
        with os.fdopen(descriptor,'wb') as copied:
            if header!=b'SQLite format 3\x00':
                for chunk in iter(lambda:original.read(1024*1024),b''):copied.write(chunk)
                copied.flush();os.fsync(copied.fileno())
        if header==b'SQLite format 3\x00':
            with closing(_readonly(source)) as src,closing(sqlite3.connect(target)) as dst:
                src.backup(dst,pages=256,sleep=0.01)
                if dst.execute('PRAGMA integrity_check').fetchall()!=[('ok',)]:raise MaintenanceError('Component SQLite integrity failed')
            with target.open('rb') as copied:os.fsync(copied.fileno())
        else:
            current=os.fstat(original.fileno())
            if (current.st_size,current.st_mtime_ns,current.st_ino)!=(metadata.st_size,metadata.st_mtime_ns,metadata.st_ino):raise MaintenanceError('Installation changed during backup')


def backup_installation(database,installation,destination):
    installation=_safe(installation);destination=_safe(destination)
    if not database.path.is_relative_to(installation/'data'):raise MaintenanceError('Application database must belong to installation data')
    if destination.is_relative_to(installation):raise MaintenanceError('Bundle destination must be outside source installation')
    operation=str(uuid4())
    with api_ownership(database),worker_ownership(database),ExitStack() as leases:
        from .workbook import workbook_lock
        leases.enter_context(workbook_lock(installation/'data/input/devices.xlsx'))
        with database.transaction() as c:audit(c,'local_maintenance','installation_backup_requested',operation)
        with database.transaction() as c:
            files=[]
            for component in ('data','outputs'):
                root=installation/component
                if root.resolve()!=root or not root.is_dir():raise MaintenanceError('Required installation component unavailable')
                for path in root.rglob('*'):
                    if path.is_symlink():raise MaintenanceError('Linked installation entry')
                    if path.is_dir():continue
                    if path.name.endswith(('.lock','-wal','-shm')):continue
                    if len(files)>=MAX_FILES:raise MaintenanceError('Installation file limit exceeded')
                    files.append(path)
                    if path.name in {'r.db','results.sqlite'}:leases.enter_context(_lease(path.parent))
            # Reservation blocks new managed registry/identity/authority intents.
            destination.mkdir(parents=True,mode=0o700,exist_ok=False)
            entries=[]
            for source in sorted(files):
                relative=source.relative_to(installation).as_posix();target=destination/relative
                _private_copy(source,target)
                entries.append(dict(path=relative,sha256=_digest(target),size_bytes=target.stat().st_size))
            with closing(_readonly(destination/database.path.relative_to(installation))) as app:_check(app)
            manifest=dict(format=1,operation_id=operation,created_at=datetime.now(timezone.utc).isoformat(),
                          source_root=str(installation),database=database.path.relative_to(installation).as_posix(),files=entries)
            body=json.dumps(manifest,sort_keys=True).encode()
            if len(body)>MAX_MANIFEST:raise MaintenanceError('Installation manifest limit exceeded')
            with (destination/'manifest.json').open('xb') as output:
                os.chmod(destination/'manifest.json',0o600);output.write(body);output.flush();os.fsync(output.fileno())
        _sync_tree(destination)
        with database.transaction() as c:audit(c,'local_maintenance','installation_backup_completed',operation)
    return destination


def _relative(value):
    if not isinstance(value,str) or not value or '\\' in value:raise MaintenanceError('Invalid bundle path')
    path=PurePosixPath(value)
    if path.is_absolute() or any(part in {'','.','..'} for part in value.split('/')) or path.parts[0] not in {'data','outputs'}:raise MaintenanceError('Invalid bundle path')
    return Path(*path.parts)


def restore_installation(bundle,destination):
    """Restore into an absent new root; no active state or existing file is replaced."""
    bundle=_safe(bundle);destination=_safe(destination)
    manifest_path=_safe(bundle/'manifest.json')
    if manifest_path.stat().st_size>MAX_MANIFEST:raise MaintenanceError('Installation manifest limit exceeded')
    manifest=json.loads(manifest_path.read_text())
    if set(manifest)!={'format','operation_id','created_at','source_root','database','files'} or manifest['format']!=1:raise MaintenanceError('Invalid installation manifest')
    if not isinstance(manifest['files'],list) or len(manifest['files'])>MAX_FILES:raise MaintenanceError('Invalid installation entries')
    app_relative=_relative(manifest['database']);seen=set()
    validated=[]
    for item in manifest['files']:
        if set(item)!={'path','sha256','size_bytes'}:raise MaintenanceError('Invalid installation entry')
        relative=_relative(item['path'])
        if str(relative) in seen:raise MaintenanceError('Duplicate bundle path')
        seen.add(str(relative));source=_safe(bundle/relative)
        if source.stat().st_nlink!=1 or source.stat().st_size!=item['size_bytes'] or _digest(source)!=item['sha256']:raise MaintenanceError('Bundle integrity mismatch')
        validated.append((source,relative))
    if str(app_relative) not in seen:raise MaintenanceError('Application snapshot missing')
    with closing(_readonly(bundle/app_relative)) as app:_check(app)
    from orbitflow.configuration import ApprovalStore,PlanError
    for source,relative in validated:
        if relative.name not in {'approval.key','approvals.sqlite3'}:continue
        parent=relative.parent
        if not all(str(parent/name) in seen for name in ('approval.key','approvals.sqlite3')):
            raise MaintenanceError('Signed authority pair missing from bundle')
        try:ApprovalStore(bundle/parent).validate()
        except PlanError:raise MaintenanceError('Signed authority failed authentication') from None
    destination.mkdir(parents=True,mode=0o700,exist_ok=False)
    for source,relative in validated:_private_copy(source,destination/relative)
    database=ApplicationDatabase(destination/app_relative,pooled=False)
    try:
        with database.transaction() as c:
            c.exec_driver_sql('DELETE FROM sessions')
            c.exec_driver_sql("UPDATE inventory_jobs SET state=CASE WHEN EXISTS(SELECT 1 FROM job_cancellations x WHERE x.job_id=inventory_jobs.job_id) THEN 'cancelled' ELSE 'interrupted' END WHERE state IN ('queued','running')")
            c.exec_driver_sql("UPDATE configuration_observation_jobs SET state=CASE WHEN cancellation_requested=1 THEN 'cancelled' ELSE 'interrupted' END WHERE state IN ('queued','running')")
            c.exec_driver_sql("UPDATE configuration_operations SET state='unknown',started_at=COALESCE(started_at,?) WHERE state IN ('preparing','awaiting_confirmation','queued','running')",(datetime.now(timezone.utc).isoformat(),))
            c.exec_driver_sql("UPDATE manual_operations SET state='unknown' WHERE state IN ('awaiting_confirmation','running')")
            paths={'protected_artifact_roots':'path','retained_runs':'path','configuration_plans':'path','configuration_draft_versions':'path',
                   'configuration_operations':'run_path','configuration_observation_jobs':'run_path','manual_operations':'run_path',
                   'legacy_configuration_plans':'path','configuration_backups':'path','run_exports':'path'}
            original=Path(manifest['source_root'])
            if not original.is_absolute():raise MaintenanceError('Invalid source installation root')
            for table,column in paths.items():
                for rowid,value in c.exec_driver_sql(f'SELECT rowid,{column} FROM {table} WHERE {column} IS NOT NULL').all():
                    old=Path(value)
                    if not old.is_absolute() or not old.is_relative_to(original):raise MaintenanceError('External artifact reference requires explicit reconciliation')
                    relative=old.relative_to(original)
                    if relative.parts[0] not in {'data','outputs'}:raise MaintenanceError('Unbundled artifact reference')
                    c.exec_driver_sql(f'UPDATE {table} SET {column}=? WHERE rowid=?',(str(destination/relative),rowid))
            audit(c,'local_maintenance','installation_restore_completed',manifest['operation_id'])
    finally:database.close()
    with (destination/'RESTORE_COMPLETE.json').open('x') as output:
        os.chmod(destination/'RESTORE_COMPLETE.json',0o600)
        json.dump(dict(operation_id=manifest['operation_id'],source_root=manifest['source_root']),output)
        output.flush();os.fsync(output.fileno())
    _sync_tree(destination)
    return destination
