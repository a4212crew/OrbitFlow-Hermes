"""Offline regressions for Issue170 independent-review resource/race findings."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
import hashlib
import io
import os
from pathlib import Path
from threading import Event

import pytest
from starlette.requests import ClientDisconnect

from orbitflow.backend.database import ApplicationDatabase
from orbitflow.backend.security import Accounts, bootstrap
from orbitflow.backend.run_exports import ExportService, MAX_EXPORT_BYTES
from orbitflow.backend.runs import RunUnavailable
from orbitflow.backend.file_response import FileStreamResponse


@pytest.fixture
def accounts(tmp_path):
    db=ApplicationDatabase(tmp_path/'application.db');db.initialize()
    actor=bootstrap(db,'admin','synthetic-password')
    yield Accounts(db),db,actor
    db.close()


@pytest.mark.parametrize('change',['password','disabled','role','identity'])
def test_login_hashing_releases_writer_and_rechecks_account(accounts,monkeypatch,change):
    service,db,actor=accounts
    entered,release=Event(),Event()
    def verify(*args):
        entered.set();assert release.wait(5);return True
    monkeypatch.setattr('orbitflow.backend.security.verify_password',verify)
    with ThreadPoolExecutor(max_workers=1) as pool:
        future=pool.submit(service.login,'admin','synthetic-password')
        try:
            assert entered.wait(5)
            # Must complete while hashing is paused: no writer or pool connection held.
            with db.transaction() as c:
                if change=='password':c.exec_driver_sql("UPDATE users SET password_hash='changed' WHERE user_id=?",(actor,))
                elif change=='disabled':c.exec_driver_sql('UPDATE users SET disabled=1 WHERE user_id=?',(actor,))
                elif change=='role':c.exec_driver_sql("UPDATE users SET role='viewer' WHERE user_id=?",(actor,))
                else:c.exec_driver_sql("UPDATE users SET username='renamed' WHERE user_id=?",(actor,))
        finally:release.set()
        assert future.result(timeout=5) is None
    with db.engine.connect() as c:assert c.exec_driver_sql('SELECT count(*) FROM sessions').scalar_one()==0


def test_authentication_admission_bounds_unknown_name_abuse(accounts,monkeypatch):
    service,db,_=accounts
    entered,release=Event(),Event()
    from threading import BoundedSemaphore
    monkeypatch.setattr(service,'_login_slots',BoundedSemaphore(1))
    def verify(*args):entered.set();assert release.wait(5);return False
    monkeypatch.setattr('orbitflow.backend.security.verify_password',verify)
    with ThreadPoolExecutor(max_workers=1) as pool:
        future=pool.submit(service.login,'unknown-one','synthetic-password')
        try:
            assert entered.wait(5)
            for i in range(10):assert service.login('unknown-'+str(i),'synthetic-password') is None
            with db.transaction() as c:
                assert c.exec_driver_sql('SELECT count(*) FROM login_attempts').scalar_one()==1
        finally:release.set()
        assert future.result(timeout=5) is None
    assert service._login_slots.acquire(blocking=False);service._login_slots.release()


@pytest.mark.parametrize('kind',['fifo','symlink','hardlink','oversized'])
def test_export_rejects_unsafe_files_without_blocking(tmp_path,monkeypatch,kind):
    service=object.__new__(ExportService);service.root=tmp_path
    path=tmp_path/'report.xlsx';path.write_bytes(b'synthetic-report')
    row=dict(path=str(path),digest=hashlib.sha256(path.read_bytes()).hexdigest(),size_bytes=path.stat().st_size)
    if kind=='fifo':
        if not hasattr(os, 'mkfifo'):
            pytest.skip('FIFO construction unavailable: os.mkfifo absent')
        path.unlink();os.mkfifo(path)
    elif kind=='symlink':
        path.rename(tmp_path/'source')
        try:
            path.symlink_to(tmp_path/'source')
        except OSError as error:
            if getattr(error, 'winerror', None) == 1314:
                pytest.skip('Symlink construction unavailable: Windows privilege missing (WinError 1314)')
            raise
    elif kind=='hardlink':os.link(path,tmp_path/'alias')
    elif kind=='oversized':
        with path.open('r+b') as file:file.truncate(MAX_EXPORT_BYTES+1)
    with pytest.raises((RunUnavailable,OSError)):service._open(row)


def test_export_real_replacement_distinguishes_os_sharing_from_detection(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    service = object.__new__(ExportService); service.root = tmp_path
    path = tmp_path/'report.xlsx'; path.write_bytes(b'synthetic-report')
    row = dict(path=str(path), digest=hashlib.sha256(path.read_bytes()).hexdigest(), size_bytes=path.stat().st_size)
    original = service._digest; attempted = []

    def replace(file):
        result = original(file)
        attempted.append(True)
        path.unlink(); path.write_bytes(b'synthetic-report')
        return result

    monkeypatch.setattr(service, '_digest', replace)
    if os.name == 'nt':
        with pytest.raises(PermissionError) as error:
            service._open(row)
        assert error.value.winerror == 32  # OS sharing, not application detection.
        assert path.read_bytes() == b'synthetic-report'
    else:
        with pytest.raises(RunUnavailable, match='Protected file changed during validation'):
            service._open(row)
    assert attempted == [True]


@pytest.mark.parametrize('failure',['header','body','read','authorization','cancel','disconnect','success'])
def test_descriptor_owned_for_entire_response(failure):
    async def scenario():
        file=io.BytesIO(b'synthetic-report')
        def chunks():
            if failure=='read':raise OSError('synthetic read failure')
            if failure=='authorization':raise PermissionError('revoked')
            yield file.read()
        response=FileStreamResponse(file,len(file.getvalue()),content=chunks())
        async def send(message):
            if failure=='cancel':raise asyncio.CancelledError()
            if (failure=='header' and message['type']=='http.response.start') or (failure=='body' and message['type']=='http.response.body'):
                raise OSError('synthetic send failure')
        async def receive():return {'type':'http.disconnect'}
        try:
            await response(dict(type='http',asgi=dict(spec_version='2.0' if failure=='disconnect' else '2.4')),receive,send)
        except (ClientDisconnect,asyncio.CancelledError):pass
        assert file.closed
    from test_backend_events import run_scenario
    run_scenario(scenario)


def test_attempt_reservation_survives_verification_failure(accounts,monkeypatch):
    service,db,_=accounts
    calls=[]
    def reject(*args):calls.append(1);return False
    monkeypatch.setattr('orbitflow.backend.security.verify_password',reject)
    for _ in range(7):assert service.login('admin','synthetic-wrong-password') is None
    assert len(calls)==5
    with db.engine.connect() as c:
        assert c.exec_driver_sql('SELECT attempts FROM login_attempts').scalar_one()==5
        assert c.exec_driver_sql("SELECT count(*) FROM audit_events WHERE action='login_throttled'").scalar_one()==2


def test_login_audit_failure_prevents_session_and_releases_slot(accounts,monkeypatch):
    import orbitflow.backend.security as module
    service,db,_=accounts
    original=module.audit
    def audit(c,actor,action,*args):
        if action=='login':raise OSError('synthetic audit unavailable')
        return original(c,actor,action,*args)
    monkeypatch.setattr(module,'audit',audit)
    monkeypatch.setattr(module,'verify_password',lambda *a:True)
    with pytest.raises(OSError):service.login('admin','synthetic-password')
    with db.engine.connect() as c:assert c.exec_driver_sql('SELECT count(*) FROM sessions').scalar_one()==0
    assert service._login_slots.acquire(blocking=False);service._login_slots.release()


def test_export_route_rechecks_session_between_chunks(accounts,tmp_path,monkeypatch):
    from orbitflow.backend.api import create_app
    from starlette.requests import Request
    from test_backend_events import run_scenario
    service,db,actor=accounts
    token,_=service.login('admin','synthetic-password')
    payload=tmp_path/'report.xlsx';payload.write_bytes(b'x'*(2*1024*1024))
    file=payload.open('rb')
    monkeypatch.setattr(ExportService,'download',lambda *a:file)
    monkeypatch.setattr(ExportService,'get',lambda *a:{})
    app=create_app(db,secure_cookies=False,log_root=tmp_path/'logs')
    endpoint=next(r.endpoint for r in app.routes if r.path=='/api/v1/run-exports/{export_id}/download')
    async def scenario():
        request=Request(dict(type='http',method='GET',headers=[(b'cookie',('orbitflow='+token).encode())],state={}))
        response=await endpoint('synthetic-export',request)
        bodies=[]
        async def send(message):
            if message['type']=='http.response.body' and message.get('body'):
                bodies.append(message['body'])
                with db.transaction() as c:c.exec_driver_sql('DELETE FROM sessions')
        async def receive():return {'type':'http.disconnect'}
        with pytest.raises(ClientDisconnect):
            await response(dict(type='http',asgi=dict(spec_version='2.4')),receive,send)
        assert len(bodies)==1 and len(bodies[0])==1024*1024 and file.closed
    run_scenario(scenario)


@pytest.mark.parametrize('boundary',[1,2])
def test_workbook_rechecks_administrator_before_intent_and_publication(accounts,tmp_path,boundary):
    from orbitflow.backend.workbook import WorkbookTargets
    from orbitflow.backend.authorization import Administration
    service,db,actor=accounts
    path=tmp_path/'input'/'devices.xlsx'
    checks=[]
    def authorize(c,identity):
        checks.append(1)
        if len(checks)==boundary:
            c.exec_driver_sql('UPDATE users SET disabled=1 WHERE user_id=?',(identity,))
        Administration._admin(c,identity)
    targets=WorkbookTargets(db,path,authorize_actor=authorize)
    with pytest.raises(PermissionError):targets.put(actor,'192.0.2.1','synthetic-user','synthetic-password')
    assert not path.exists() and len(checks)==boundary
    # The denied transaction rolls back, leaving durable intent only at boundary2.
    with db.engine.connect() as c:
        assert c.exec_driver_sql('SELECT count(*) FROM workbook_operations').scalar_one()==boundary-1


def test_waiting_workbook_mutation_observes_revocation(accounts,tmp_path):
    from orbitflow.backend.workbook import WorkbookTargets,workbook_lock
    from orbitflow.backend.authorization import Administration
    _,db,actor=accounts
    path=tmp_path/'input'/'devices.xlsx'
    targets=WorkbookTargets(db,path,authorize_actor=Administration._admin)
    started=Event()
    def mutate():
        started.set();targets.put(actor,'192.0.2.1','synthetic-user','synthetic-password')
    with ThreadPoolExecutor(max_workers=1) as pool:
        with workbook_lock(path):
            future=pool.submit(mutate);assert started.wait(5)
            with db.transaction() as c:c.exec_driver_sql('UPDATE users SET disabled=1 WHERE user_id=?',(actor,))
        with pytest.raises(PermissionError):future.result(timeout=5)
    assert not path.exists()


def test_revoked_login_session_returns_authentication_error(accounts,tmp_path,monkeypatch):
    import httpx
    from orbitflow.backend.api import create_app
    from test_backend_events import run_scenario
    _,db,_=accounts
    app=create_app(db,secure_cookies=False,log_root=tmp_path/'logs')
    monkeypatch.setattr(Accounts,'resolve',lambda *a:None)
    async def scenario():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as client:
            result=await client.post('/api/v1/auth/login',json=dict(username='admin',password='synthetic-password'))
            assert result.status_code==401 and 'set-cookie' not in result.headers
    run_scenario(scenario)


def test_collection_submission_offloads_workbook_wait(accounts,tmp_path,monkeypatch):
    import httpx
    import threading
    from orbitflow.backend.api import create_app
    from orbitflow.backend.workbook import WorkbookTargets
    from test_backend_events import run_scenario
    _,db,_=accounts
    owner=threading.get_ident();called=[]
    def addresses(*args):
        assert threading.get_ident()!=owner
        called.append(True);return []
    monkeypatch.setattr(WorkbookTargets,'addresses',addresses)
    app=create_app(db,secure_cookies=False,log_root=tmp_path/'logs')
    async def scenario():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as client:
            login=await client.post('/api/v1/auth/login',json=dict(username='admin',password='synthetic-password'))
            result=await client.post('/api/v1/inventory-refresh-jobs',json=dict(management_ips=['192.0.2.1']),headers={'X-CSRF-Token':login.json()['csrf_token']})
            assert result.status_code==422 and called==[True]
    run_scenario(scenario)
