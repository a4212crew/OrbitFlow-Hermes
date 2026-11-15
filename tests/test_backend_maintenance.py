"""Synthetic SQLite snapshots and new-path restoration; never production services."""
from pathlib import Path
import os
import pytest
from orbitflow.backend.maintenance import backup,restore,MaintenanceError
from orbitflow.backend.database import ApplicationDatabase
from orbitflow.backend.security import Accounts
from test_backend_mac_jobs import environment
from test_backend_mac_projection import pipeline


def test_snapshot_restore_revokes_sessions_and_never_replays_queue(environment,tmp_path):
    db,_,connections,admin,jobs,_=environment
    job=jobs.submit(admin,['192.0.2.1'])
    token,_=Accounts(db).login('admin','fixture-password')
    folder=backup(db,tmp_path/'backups')
    target=restore(folder,tmp_path/'restored.sqlite')
    restored=ApplicationDatabase(target)
    restored.initialize()
    assert Accounts(restored).resolve(token) is None
    with restored.engine.connect() as c:
        assert c.exec_driver_sql('SELECT state FROM inventory_jobs WHERE job_id=?',(job,)).scalar_one()=='interrupted'
        assert c.exec_driver_sql("SELECT count(*) FROM audit_events WHERE action='database_restore_completed'").scalar_one()==1
    assert connections==[] and jobs.get(job)['state']=='queued'
    if os.name=='posix':assert target.stat().st_mode&0o077==0


def test_restore_rejects_existing_sidecars_tampering_and_links(environment,tmp_path):
    db=environment[0]
    folder=backup(db,tmp_path/'backups')
    target=tmp_path/'restore.sqlite'
    target.write_bytes(b'unrelated')
    with pytest.raises(MaintenanceError):restore(folder,target)
    assert target.read_bytes()==b'unrelated'
    target.unlink()
    sidecar=Path(str(target)+'-wal');sidecar.write_bytes(b'unrelated')
    with pytest.raises(MaintenanceError):restore(folder,target)
    sidecar.unlink()
    source=folder/'application.sqlite'
    original=source.read_bytes();source.write_bytes(b'corrupt')
    with pytest.raises(MaintenanceError):restore(folder,target)
    assert not target.exists()
    source.write_bytes(original)
    link=tmp_path/'linked';link.symlink_to(folder,target_is_directory=True)
    with pytest.raises(MaintenanceError):restore(link,target)


def test_snapshot_audit_failure_prevents_copy(environment,tmp_path,monkeypatch):
    import orbitflow.backend.maintenance as module
    monkeypatch.setattr(module,'audit',lambda *a:(_ for _ in ()).throw(OSError('private diagnostic')))
    with pytest.raises(MaintenanceError):backup(environment[0],tmp_path/'backups')
    assert not (tmp_path/'backups').exists()
