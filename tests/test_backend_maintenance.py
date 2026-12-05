"""Synthetic SQLite snapshots and new-path restoration; never production services."""
from pathlib import Path
from contextlib import closing
import os
import pytest
from orbitflow.backend.maintenance import backup,restore,MaintenanceError
from orbitflow.backend.database import ApplicationDatabase
from orbitflow.backend.security import Accounts
from test_backend_mac_jobs import environment
from test_backend_mac_projection import pipeline


def test_snapshot_restore_revokes_sessions_and_never_replays_queue(environment,tmp_path,monkeypatch):
    import orbitflow.backend.maintenance as module
    import sqlite3
    original_fsync = module.os.fsync
    flushed = []
    def flush(fd):
        original_fsync(fd)
        flushed.append(os.fstat(fd).st_size)
    monkeypatch.setattr(module.os, 'fsync', flush)
    db,_,connections,admin,jobs,_=environment
    job=jobs.submit(admin,['192.0.2.1'])
    token,_=Accounts(db).login('admin','fixture-password')
    folder=backup(db,tmp_path/'backups')
    snapshot_bytes = (folder/'application.sqlite').read_bytes()
    target=restore(folder,tmp_path/'restored.sqlite')
    restored=ApplicationDatabase(target)
    restored.initialize()
    assert Accounts(restored).resolve(token) is None
    with restored.engine.connect() as c:
        assert c.exec_driver_sql('SELECT state FROM inventory_jobs WHERE job_id=?',(job,)).scalar_one()=='interrupted'
        assert c.exec_driver_sql("SELECT count(*) FROM audit_events WHERE action='database_restore_completed'").scalar_one()==1
    assert connections==[] and jobs.get(job)['state']=='queued'
    assert Accounts(db).resolve(token) is not None
    assert (folder/'application.sqlite').read_bytes() == snapshot_bytes
    assert len(flushed) == 3 and all(size > 0 for size in flushed)
    with closing(sqlite3.connect(target)) as checked:
        assert checked.execute('PRAGMA integrity_check').fetchone() == ('ok',)
    restored.close()
    if os.name=='posix':assert target.stat().st_mode&0o077==0


def test_restore_rejects_existing_sidecars_tampering_and_links(environment,tmp_path):
    db=environment[0]
    folder=backup(db,tmp_path/'backups')
    target=tmp_path/'restore.sqlite'
    target.write_bytes(b'unrelated')
    with pytest.raises(MaintenanceError):restore(folder,target)
    assert target.read_bytes()==b'unrelated'
    target.unlink()
    for suffix in ('-wal','-shm'):
        sidecar=Path(str(target)+suffix);sidecar.write_bytes(b'unrelated')
        with pytest.raises(MaintenanceError):restore(folder,target)
        assert sidecar.read_bytes()==b'unrelated' and not target.exists()
        sidecar.unlink()
    source=folder/'application.sqlite'
    original=source.read_bytes();source.write_bytes(b'corrupt')
    with pytest.raises(MaintenanceError):restore(folder,target)
    assert not target.exists()
    source.write_bytes(original)


def test_restore_rejects_directory_symlink(environment,tmp_path):
    folder=backup(environment[0],tmp_path/'backups')
    link=tmp_path/'linked'
    try:
        link.symlink_to(folder,target_is_directory=True)
    except OSError as error:
        if getattr(error, 'winerror', None) == 1314:
            pytest.skip('Directory symlink construction unavailable: WinError 1314')
        raise
    target=tmp_path/'restore.sqlite'
    with pytest.raises(MaintenanceError):restore(link,target)
    assert not target.exists()


def test_snapshot_audit_failure_prevents_copy(environment,tmp_path,monkeypatch):
    import orbitflow.backend.maintenance as module
    monkeypatch.setattr(module,'audit',lambda *a:(_ for _ in ()).throw(OSError('private diagnostic')))
    with pytest.raises(MaintenanceError):backup(environment[0],tmp_path/'backups')
    assert not (tmp_path/'backups').exists()


@pytest.mark.parametrize('failure', ['stage_flush','manifest_flush','completion_audit','collision'])
def test_backup_failure_retains_uncertain_evidence_and_order(environment,tmp_path,monkeypatch,failure):
    import orbitflow.backend.maintenance as module
    import sqlite3
    db=environment[0]; root=tmp_path/'backups'
    original_sync=module.os.fsync; original_audit=module.audit; original_link=module.os.link
    events=[]; flushes=[]
    def sync(fd):
        flushes.append(fd)
        events.append('stage_flush' if len(flushes)==1 else 'manifest_flush')
        if failure==events[-1]:raise OSError('private flush detail')
        return original_sync(fd)
    def audit(c,actor,action,*args):
        events.append(action)
        if failure=='completion_audit' and action=='database_backup_completed':raise OSError('private audit detail')
        return original_audit(c,actor,action,*args)
    def link(source,target):
        events.append('publish')
        if failure=='collision':Path(target).write_bytes(b'unrelated')
        return original_link(source,target)
    monkeypatch.setattr(module.os,'fsync',sync)
    monkeypatch.setattr(module,'audit',audit)
    monkeypatch.setattr(module.os,'link',link)
    with pytest.raises(MaintenanceError) as caught:backup(db,root)
    assert 'private' not in str(caught.value)
    assert events[0]=='database_backup_requested' and events[1]=='stage_flush'
    folder,=root.iterdir()
    assert folder.is_dir() and any(folder.iterdir())
    if failure=='stage_flush':
        assert events==['database_backup_requested','stage_flush']
        assert (folder/'application.partial').exists() and not (folder/'application.sqlite').exists()
    elif failure=='collision':
        assert (folder/'application.sqlite').read_bytes()==b'unrelated'
        assert (folder/'application.partial').exists() and 'manifest_flush' not in events
    else:
        assert events[:4]==['database_backup_requested','stage_flush','publish','manifest_flush']
        with closing(sqlite3.connect(folder/'application.sqlite')) as c:
            assert c.execute('PRAGMA integrity_check').fetchone()==('ok',)
        assert (folder/'manifest.json').exists()
    with db.engine.connect() as c:
        actions=list(c.exec_driver_sql("SELECT action FROM audit_events WHERE action LIKE 'database_backup_%'").scalars())
    assert actions==['database_backup_requested']


@pytest.mark.parametrize('failure', ['stage_flush','completion_audit','collision'])
def test_restore_failure_preserves_snapshot_and_partial_transaction(environment,tmp_path,monkeypatch,failure):
    import orbitflow.backend.maintenance as module
    import sqlite3
    db,_,_,admin,jobs,_=environment
    job=jobs.submit(admin,['192.0.2.1'])
    token,_=Accounts(db).login('admin','fixture-password')
    folder=backup(db,tmp_path/'backups'); original=(folder/'application.sqlite').read_bytes()
    target=tmp_path/'restored.sqlite'; events=[]
    original_sync=module.os.fsync; original_audit=module.audit; original_link=module.os.link
    def sync(fd):
        events.append('stage_flush')
        if failure=='stage_flush':raise OSError('private flush detail')
        return original_sync(fd)
    def audit(c,actor,action,*args):
        events.append(action)
        if failure=='completion_audit':raise OSError('private audit detail')
        return original_audit(c,actor,action,*args)
    def link(source,destination):
        events.append('publish')
        if failure=='collision':Path(destination).write_bytes(b'unrelated')
        return original_link(source,destination)
    monkeypatch.setattr(module.os,'fsync',sync)
    monkeypatch.setattr(module,'audit',audit)
    monkeypatch.setattr(module.os,'link',link)
    with pytest.raises(MaintenanceError) as caught:restore(folder,target)
    assert 'private' not in str(caught.value)
    assert events[0]=='database_restore_completed'
    assert (folder/'application.sqlite').read_bytes()==original
    stage,=tmp_path.glob('.restore-*.sqlite')
    with closing(sqlite3.connect(stage)) as c:
        assert c.execute('PRAGMA integrity_check').fetchone()==('ok',)
        state=c.execute('SELECT state FROM inventory_jobs WHERE job_id=?',(job,)).fetchone()[0]
        audit_count=c.execute("SELECT count(*) FROM audit_events WHERE action='database_restore_completed'").fetchone()[0]
        sessions=c.execute('SELECT count(*) FROM sessions').fetchone()[0]
    if failure=='completion_audit':
        assert events==['database_restore_completed']
        assert state=='queued' and audit_count==0 and sessions==1  # transaction rolled back
    else:
        assert state=='interrupted' and audit_count==1 and sessions==0
    if failure=='collision':assert target.read_bytes()==b'unrelated'
    else:assert not target.exists()
    assert Accounts(db).resolve(token) is not None and jobs.get(job)['state']=='queued'


def test_restore_checks_schema_even_with_matching_manifest_hash(environment,tmp_path):
    import hashlib,json,sqlite3
    folder=backup(environment[0],tmp_path/'backups')
    source=folder/'application.sqlite'
    with closing(sqlite3.connect(source)) as c:
        c.execute('UPDATE schema_version SET version=999');c.commit()
    manifest_path=folder/'manifest.json';manifest=json.loads(manifest_path.read_text())
    manifest.update(sha256=hashlib.sha256(source.read_bytes()).hexdigest(),size_bytes=source.stat().st_size)
    manifest_path.write_text(json.dumps(manifest))
    target=tmp_path/'rejected.sqlite'
    with pytest.raises(MaintenanceError):restore(folder,target)
    assert not target.exists()
