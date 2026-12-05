"""Actual ASGI revocation and bounded immutable delivery; no devices/services."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
import hashlib
import os
from pathlib import Path
from threading import Event

import pytest
from starlette.requests import ClientDisconnect

from orbitflow.backend.api import create_app
from orbitflow.backend.authorization import Administration
from orbitflow.backend.backup_metadata import BackupMetadata, backup_capture
from orbitflow.backend.database import ApplicationDatabase
from orbitflow.backend.protected_artifacts import ProtectedArtifacts, register_root
from orbitflow.backend.protected_files import snapshot
from orbitflow.backend.runs import RunRegistry, RunUnavailable, RunConflict
from orbitflow.backend.security import Accounts, bootstrap, digest
from orbitflow.inventory import SqliteInventoryStore
from orbitflow.result_spool import ResultSpool
from orbitflow.run_catalog import catalog_scope
from test_backend_events import run_scenario
from test_inventory_refresh import seed, NOW


@pytest.fixture
def delivery(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    db=ApplicationDatabase(tmp_path/'app.db');db.initialize()
    admin=bootstrap(db,'admin','fixture-password')
    peer=Administration(db).put_user(admin,'peer','admin',password='fixture-password')['user_id']
    context=seed(SqliteInventoryStore(db),'192.0.2.1','SYNTHETIC-SERIAL')
    data=b'synthetic protected capture\n'*8000
    backup_root=Path('outputs/backups/configuration').absolute();backup_root.mkdir(parents=True)
    backup_path=backup_root/'capture.txt';backup_path.write_bytes(data)
    backups=BackupMetadata(db)
    backups.publish('synthetic-backup',1,backup_capture(context,backup_path,NOW))
    backup_id=backups.saved(context.device_id)['items'][0]['backup_id']
    with catalog_scope(db):spool=ResultSpool.create(tmp_path/'runs','configuration_execution',0)
    root=spool.path/'backups';root.mkdir();artifact_path=root/'capture.txt';artifact_path.write_bytes(data)
    with spool.collection():pass
    register_root(db,spool,'backups',root)
    registry=RunRegistry(db,(tmp_path/'runs',));artifacts=ProtectedArtifacts(registry)
    with db.engine.connect() as c:run_id=c.exec_driver_sql('SELECT run_id FROM retained_runs WHERE path=?',(str(spool.path),)).scalar_one()
    artifact_id=artifacts.reconcile(admin,run_id)['items'][0]['artifact_id']
    app=create_app(db,secure_cookies=False,log_root=tmp_path/'logs',run_roots=(tmp_path/'runs',))
    yield dict(db=db,admin=admin,peer=peer,backups=backups,backup_id=backup_id,backup_path=backup_path,
        artifacts=artifacts,artifact_id=artifact_id,artifact_path=artifact_path,run_id=run_id,app=app,data=data)
    db.close()


def revoke(state,mode,token):
    db=state['db']
    if mode=='logout':Accounts(db).logout(token,state['admin'])
    elif mode=='expiry':
        with db.transaction() as c:c.exec_driver_sql('UPDATE sessions SET expires_at=0 WHERE token_hash=?',(digest(token),))
    elif mode in {'role_direct','disabled_direct'}:
        with db.transaction() as c:
            c.exec_driver_sql("UPDATE users SET role='viewer' WHERE user_id=?" if mode=='role_direct' else 'UPDATE users SET disabled=1 WHERE user_id=?',(state['admin'],))
            assert c.exec_driver_sql('SELECT 1 FROM sessions WHERE token_hash=?',(digest(token),)).first()
    elif mode=='password':Accounts(db).change_password(state['admin'],'fixture-password','synthetic-new-password')
    else:Administration(db).put_user(state['peer'],'admin','viewer' if mode=='role' else 'admin',disabled=mode=='disabled')


@pytest.mark.parametrize('kind',['backup','artifact'])
@pytest.mark.parametrize('mode',['logout','expiry','password','role','disabled','role_direct','disabled_direct'])
@pytest.mark.parametrize('boundary',['headers','first_chunk'])
def test_actual_asgi_protected_stream_stops_at_revocation(delivery,kind,mode,boundary,monkeypatch):
    from orbitflow.backend import protected_files as files
    opened=[];original=files.tempfile.TemporaryFile
    def create(*a,**kw):
        file=original(*a,**kw);opened.append(file);return file
    monkeypatch.setattr(files.tempfile,'TemporaryFile',create)
    state=delivery;token,_=Accounts(state['db']).login('admin','fixture-password')
    route=(f"/api/v1/configuration-backups/{state['backup_id']}/artifact" if kind=='backup' else
        f"/api/v1/protected-artifacts/{state['artifact_id']}/download")
    async def scenario():
        body=[];headers=[];revoked=False;received=False
        async def receive():
            nonlocal received
            if not received:
                received=True;return dict(type='http.request',body=b'',more_body=False)
            await asyncio.Event().wait()
        async def send(message):
            nonlocal revoked
            if message['type']=='http.response.start':headers.append(message)
            if message['type']=='http.response.body' and message.get('body'):body.append(message['body'])
            if not revoked and ((boundary=='headers' and message['type']=='http.response.start') or
                    (boundary=='first_chunk' and body)):
                if boundary=='first_chunk':await asyncio.sleep(0.02)
                revoke(state,mode,token);revoked=True
        scope=dict(type='http',asgi=dict(version='3.0',spec_version='2.4'),http_version='1.1',
            method='GET',scheme='https',path=route,raw_path=route.encode(),query_string=b'',root_path='',
            headers=[(b'cookie',('orbitflow='+token).encode())],client=('127.0.0.1',1),server=('test',443))
        try:await state['app'](scope,receive,send)
        except ClientDisconnect:pass
        assert revoked and headers[0]['status']==200
        assert dict(headers[0]['headers'])[b'cache-control']==b'no-store'
        assert len(body)==(0 if boundary=='headers' else 1)
        if body:assert body[0]==state['data'][:65536]
        with state['db'].engine.connect() as c:
            action='configuration_backup_downloaded' if kind=='backup' else 'protected_artifact_downloaded'
            assert c.exec_driver_sql('SELECT count(*) FROM audit_events WHERE action=?',(action,)).scalar_one()==1
    run_scenario(scenario)
    assert opened and all(f.closed for f in opened)


@pytest.mark.parametrize('rewritten', [False, True])
def test_snapshot_ordinary_and_rewritten_files_preserve_exact_bytes(tmp_path, monkeypatch, rewritten):
    import time
    monkeypatch.chdir(tmp_path)
    path = tmp_path / 'capture.txt'
    path.write_bytes(b'initial bytes')
    if rewritten:
        time.sleep(0.02)
        path.write_bytes(b'rewritten capture')
    data = path.read_bytes()
    expected = hashlib.sha256(data).hexdigest(), len(data)
    file, checksum, size = snapshot(path, expected=expected)
    with file:
        assert file.read() == data
        assert (checksum, size) == expected


def test_snapshot_cross_api_ctime_is_not_same_api_temporal_change(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from orbitflow.backend import protected_files as files
    monkeypatch.chdir(tmp_path)
    path = tmp_path / 'capture.txt'
    path.write_bytes(b'unchanged capture')
    original = files.os.fstat
    calls = []

    def fstat(descriptor):
        info = original(descriptor)
        values = {name: getattr(info, name) for name in dir(info) if name.startswith('st_')}
        values['st_ctime_ns'] += 1000000000
        calls.append(descriptor)
        return SimpleNamespace(**values)

    monkeypatch.setattr(files.os, 'fstat', fstat)
    if os.name == 'nt':
        file, checksum, size = snapshot(path)
        with file:
            assert file.read() == b'unchanged capture'
            assert (checksum, size) == (hashlib.sha256(b'unchanged capture').hexdigest(), 17)
        assert len(calls) == 2
    else:
        with pytest.raises(RunUnavailable, match='Unsafe protected file'):
            snapshot(path)
        assert calls


@pytest.mark.parametrize('api', ['descriptor', 'pathname'])
@pytest.mark.parametrize('field', ['st_ctime_ns', 'st_ino'])
def test_snapshot_rejects_same_api_temporal_or_identity_change(tmp_path, monkeypatch, api, field):
    from types import SimpleNamespace
    from orbitflow.backend import protected_files as files
    monkeypatch.chdir(tmp_path)
    path = tmp_path/'capture.txt'; path.write_bytes(b'unchanged capture')
    changed = []; observed = []
    original_read = files._read
    original_fstat = files.os.fstat
    original_stat = Path.stat

    def altered(info):
        if not changed:
            return info
        values = {name: getattr(info, name) for name in dir(info) if name.startswith('st_')}
        values[field] += 1
        observed.append(True)
        return SimpleNamespace(**values)

    def fstat(descriptor):
        return altered(original_fstat(descriptor))

    def path_stat(self, *args, **kwargs):
        info = original_stat(self, *args, **kwargs)
        return altered(info) if self == path else info

    def read(file, count):
        changed.append(True)
        return original_read(file, count)

    if api == 'descriptor':
        monkeypatch.setattr(files.os, 'fstat', fstat)
    else:
        monkeypatch.setattr(Path, 'stat', path_stat)
    monkeypatch.setattr(files, '_read', read)
    with pytest.raises(RunUnavailable, match='Protected file changed during validation'):
        snapshot(path)
    assert changed and observed


@pytest.mark.parametrize('field', ['st_ino', 'st_size', 'st_mtime_ns'])
def test_snapshot_rejects_initial_cross_api_identity_or_content_mismatch(tmp_path, monkeypatch, field):
    from types import SimpleNamespace
    from orbitflow.backend import protected_files as files
    monkeypatch.chdir(tmp_path)
    path = tmp_path/'capture.txt'; path.write_bytes(b'unchanged capture')
    original = files.os.fstat; observed = []

    def fstat(descriptor):
        info = original(descriptor)
        values = {name: getattr(info, name) for name in dir(info) if name.startswith('st_')}
        values[field] += 1
        observed.append(True)
        return SimpleNamespace(**values)

    monkeypatch.setattr(files.os, 'fstat', fstat)
    with pytest.raises(RunUnavailable, match='Unsafe protected file'):
        snapshot(path)
    assert observed


@pytest.mark.parametrize('mutation',['growth','content','truncate','restored_mtime'])
def test_descriptor_validation_rejects_concurrent_mutation(tmp_path,monkeypatch,mutation):
    from orbitflow.backend import protected_files as module
    monkeypatch.chdir(tmp_path)
    path=tmp_path/'capture.txt';path.write_bytes(b'a'*100)
    before = path.stat()
    original=module._read;changed=[]
    def read(file,count):
        block=original(file,count)
        if not changed:
            changed.append(True)
            if mutation=='growth':
                with path.open('ab') as f:f.write(b'extra')
            elif mutation=='restored_mtime':
                import time
                temporal_before = os.fstat(file.fileno())
                time.sleep(0.02)
                path.write_bytes(b'b'*100)
                os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns))
                temporal_after = os.fstat(file.fileno())
                assert temporal_after.st_size == temporal_before.st_size
                assert temporal_after.st_mtime_ns == temporal_before.st_mtime_ns
                assert temporal_after.st_ctime_ns != temporal_before.st_ctime_ns
            elif mutation=='content':path.write_bytes(b'b'*100)
            else:path.write_bytes(b'a')
        return block
    monkeypatch.setattr(module,'_read',read)
    with pytest.raises(RunUnavailable, match='Protected file (changed|grew) during validation'):
        snapshot(path,limit=100)
    assert changed == [True]


def test_open_file_replacement_is_os_blocked_or_application_rejected(tmp_path, monkeypatch):
    from orbitflow.backend import protected_files as files
    monkeypatch.chdir(tmp_path)
    path = tmp_path / 'capture.txt'; path.write_bytes(b'a' * 100)
    original = files._read
    attempted = []; blocked = []

    def read(file, count):
        block = original(file, count)
        if not attempted:
            attempted.append(True)
            if os.name == 'nt':
                with pytest.raises(PermissionError) as error:
                    path.unlink()
                assert error.value.winerror == 32
                blocked.append(True)
            else:
                path.unlink(); path.write_bytes(b'a' * 100)
        return block

    monkeypatch.setattr(files, '_read', read)
    if os.name == 'nt':
        file, checksum, size = snapshot(path)
        with file:
            assert file.read() == b'a' * 100 and size == 100
            assert checksum == hashlib.sha256(b'a' * 100).hexdigest()
        assert blocked == [True]  # OS sharing, not application replacement detection.
    else:
        with pytest.raises(RunUnavailable, match='Protected file changed during validation'):
            snapshot(path)
    assert attempted == [True]


@pytest.mark.parametrize('unsafe',['fifo','symlink','symlink_ancestor','hardlink','oversized','owner'])
def test_descriptor_validation_rejects_unsafe_input(tmp_path,monkeypatch,unsafe):
    from orbitflow.backend import protected_files as module
    monkeypatch.chdir(tmp_path);path=tmp_path/'capture.txt';path.write_bytes(b'test')
    if unsafe=='fifo':
        if not hasattr(os,'mkfifo'):pytest.skip('FIFO construction unavailable: os.mkfifo absent')
        path.unlink();os.mkfifo(path)
    elif unsafe in {'symlink', 'symlink_ancestor'}:
        try:
            if unsafe == 'symlink':
                path.rename(tmp_path/'original');path.symlink_to(tmp_path/'original')
            else:
                (tmp_path/'linked').symlink_to(tmp_path, target_is_directory=True)
                path = tmp_path/'linked'/'capture.txt'
        except OSError as error:
            if getattr(error, 'winerror', None) == 1314:
                pytest.skip('Symlink construction unavailable: Windows privilege missing (WinError 1314)')
            raise
    elif unsafe=='hardlink':os.link(path,tmp_path/'alias')
    elif unsafe=='oversized':path.write_bytes(b'x'*9)
    else:
        if not hasattr(os,'geteuid'):pytest.skip('POSIX UID test; native ACL qualification external')
        monkeypatch.setattr(module.os,'geteuid',lambda:-1)
    with pytest.raises((RunUnavailable,OSError)):snapshot(path,limit=8)


@pytest.mark.parametrize('kind',['backup','artifact'])
def test_transmitted_snapshot_does_not_follow_later_source_mutation(delivery,kind):
    state=delivery;service=state['backups'] if kind=='backup' else state['artifacts']
    file,size=service.download(state['admin'],state[kind+'_id'])
    try:
        state[kind+'_path'].write_bytes(b'new content')
        assert file.read()==state['data'] and size==len(state['data'])
    finally:file.close()


@pytest.mark.parametrize('operation',['backup_download','artifact_download','reconcile','publish'])
def test_hashing_does_not_hold_application_writer(delivery,monkeypatch,operation):
    from orbitflow.backend import protected_files as module
    state=delivery;entered,release=Event(),Event();original=module._read
    capture=backup_capture(SqliteInventoryStore(state['db']).contexts()[0],state['backup_path'],NOW)
    def read(file,count):
        if not entered.is_set():entered.set();assert release.wait(5)
        return original(file,count)
    monkeypatch.setattr(module,'_read',read)
    def perform():
        if operation=='reconcile':return state['artifacts'].reconcile(state['admin'],state['run_id'])
        if operation=='publish':return state['backups'].publish('another-source',1,capture)
        kind='backup' if operation=='backup_download' else 'artifact'
        return (state['backups'] if kind=='backup' else state['artifacts']).download(state['admin'],state[kind+'_id'])
    with ThreadPoolExecutor(max_workers=1) as pool:
        future=pool.submit(perform)
        try:
            assert entered.wait(5)
            with state['db'].transaction() as c:c.exec_driver_sql('SELECT 1')
        finally:release.set()
        result=future.result(timeout=5)
        if operation.endswith('download'):result[0].close()


@pytest.mark.parametrize('kind',['backup','artifact'])
def test_audit_failure_closes_private_snapshot(delivery,monkeypatch,kind):
    from orbitflow.backend import protected_files as files
    from orbitflow.backend import backup_metadata,protected_artifacts
    opened=[];original=files.tempfile.TemporaryFile
    def create(*args,**kwargs):
        file=original(*args,**kwargs);opened.append(file);return file
    monkeypatch.setattr(files.tempfile,'TemporaryFile',create)
    module=backup_metadata if kind=='backup' else protected_artifacts
    monkeypatch.setattr(module,'audit',lambda *a:(_ for _ in ()).throw(OSError('synthetic audit unavailable')))
    state=delivery;service=state['backups'] if kind=='backup' else state['artifacts']
    with pytest.raises(OSError):service.download(state['admin'],state[kind+'_id'])
    assert opened and all(f.closed for f in opened)


def test_reconciliation_cumulative_limit_preserves_prior_metadata(delivery,monkeypatch):
    from orbitflow.backend import protected_artifacts as module
    state=delivery
    # Both files individually fit, but their sum exceeds the test-only total.
    monkeypatch.setattr(module,'MAX_TOTAL_BYTES',len(state['data'])+1)
    (state['artifact_path'].parent/'extra.txt').write_bytes(b'xx')
    before=state['artifacts'].list(state['admin'],state['run_id'])
    with pytest.raises((RunUnavailable,RunConflict)):state['artifacts'].reconcile(state['admin'],state['run_id'])
    assert state['artifacts'].list(state['admin'],state['run_id'])==before


@pytest.mark.parametrize('kind',['backup','artifact'])
def test_response_transmits_only_validated_snapshot(delivery,kind):
    from orbitflow.backend.file_response import FileStreamResponse
    state=delivery;service=state['backups'] if kind=='backup' else state['artifacts']
    file,size=service.download(state['admin'],state[kind+'_id'])
    async def scenario():
        chunks=[]
        async def send(message):
            if message['type']=='http.response.start':state[kind+'_path'].write_bytes(b'modified after validation')
            if message['type']=='http.response.body':chunks.append(message.get('body',b''))
        async def receive():return dict(type='http.disconnect')
        await FileStreamResponse(file,size)(dict(type='http',asgi=dict(spec_version='2.4')),receive,send)
        assert b''.join(chunks)==state['data'] and file.closed
    run_scenario(scenario)


@pytest.mark.parametrize('kind',['backup','artifact'])
def test_revocation_during_hashing_denies_audit_and_closes_snapshot(delivery,monkeypatch,kind):
    from orbitflow.backend import protected_files as files
    state=delivery;original=files._read;changed=[];opened=[];create=files.tempfile.TemporaryFile
    def temporary(*a,**kw):
        file=create(*a,**kw);opened.append(file);return file
    def read(file,count):
        if not changed:
            changed.append(True)
            Administration(state['db']).put_user(state['peer'],'admin','viewer')
        return original(file,count)
    monkeypatch.setattr(files,'_read',read)
    monkeypatch.setattr(files.tempfile,'TemporaryFile',temporary)
    service=state['backups'] if kind=='backup' else state['artifacts']
    with pytest.raises(PermissionError):service.download(state['admin'],state[kind+'_id'])
    assert opened and all(f.closed for f in opened)
    with state['db'].engine.connect() as c:
        assert c.exec_driver_sql("SELECT count(*) FROM audit_events WHERE action IN ('configuration_backup_downloaded','protected_artifact_downloaded')").scalar_one()==0


def test_continuous_growth_has_fixed_read_budget(tmp_path,monkeypatch):
    from orbitflow.backend import protected_files as files
    monkeypatch.chdir(tmp_path);path=tmp_path/'capture.txt';path.write_bytes(b'a'*100)
    requested=[];original=files._read
    def growing(file,count):
        requested.append(count)
        with path.open('ab') as writer:writer.write(b'x')
        return original(file,count)
    monkeypatch.setattr(files,'_read',growing)
    with pytest.raises(RunUnavailable):snapshot(path,limit=100)
    assert requested and sum(requested)<=101 and len(requested)<=2


def test_source_and_private_copy_close_on_io_failure(tmp_path,monkeypatch):
    from orbitflow.backend import protected_files as files
    monkeypatch.chdir(tmp_path);path=tmp_path/'capture.txt';path.write_bytes(b'original')
    opened=[];fdopen=files.os.fdopen;temporary=files.tempfile.TemporaryFile
    def source(*a,**kw):
        f=fdopen(*a,**kw);opened.append(f);return f
    def copy(*a,**kw):
        f=temporary(*a,**kw);opened.append(f);return f
    monkeypatch.setattr(files.os,'fdopen',source)
    monkeypatch.setattr(files.tempfile,'TemporaryFile',copy)
    monkeypatch.setattr(files,'_read',lambda *a:(_ for _ in ()).throw(OSError('synthetic storage failure')))
    with pytest.raises(OSError):snapshot(path)
    assert len(opened)>=2 and all(f.closed for f in opened)


def test_raw_descriptor_closes_if_reader_construction_fails(tmp_path,monkeypatch):
    from orbitflow.backend import protected_files as files
    path=tmp_path/'capture.txt';path.write_bytes(b'original');descriptors=[]
    def fail(descriptor,*a,**kw):
        descriptors.append(descriptor);raise OSError('synthetic reader failure')
    monkeypatch.setattr(files.os,'fdopen',fail)
    with pytest.raises(OSError):snapshot(path)
    assert len(descriptors)==1
    with pytest.raises(OSError):os.fstat(descriptors[0])


def test_export_final_send_rechecks_session_after_buffered_chunk(delivery,tmp_path,monkeypatch):
    from orbitflow.backend.run_exports import ExportService
    state=delivery;token,_=Accounts(state['db']).login('admin','fixture-password')
    path=tmp_path/'export.xlsx';path.write_bytes(b'x'*(2*1024*1024))
    file,_,_=snapshot(path,limit=256*1024*1024)
    monkeypatch.setattr(ExportService,'download',lambda *a:file)
    monkeypatch.setattr(ExportService,'get',lambda *a:{})
    async def scenario():
        body=[];received=False
        async def receive():
            nonlocal received
            if not received:received=True;return dict(type='http.request',body=b'',more_body=False)
            await asyncio.Event().wait()
        async def send(message):
            if message['type']=='http.response.body' and message.get('body'):
                body.append(message['body'])
                if len(body)==1:
                    await asyncio.sleep(0.02)
                    Accounts(state['db']).logout(token,state['admin'])
        route='/api/v1/run-exports/synthetic-export/download'
        scope=dict(type='http',asgi=dict(version='3.0',spec_version='2.4'),http_version='1.1',method='GET',
            scheme='https',path=route,raw_path=route.encode(),query_string=b'',root_path='',
            headers=[(b'cookie',('orbitflow='+token).encode())],client=('127.0.0.1',1),server=('test',443))
        try:await state['app'](scope,receive,send)
        except ClientDisconnect:pass
        assert len(body)==1 and file.closed
    run_scenario(scenario)
