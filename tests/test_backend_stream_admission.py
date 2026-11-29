"""SSE service/account capacity and release across pre-body ASGI failures."""
import asyncio

import pytest
from starlette.requests import ClientDisconnect

from orbitflow.backend.stream_admission import StreamAdmission,AdmittedStream
from orbitflow.backend.events import stream_events
from test_backend_events import Journal,Request,run_scenario


def test_nonwaiting_capacity_actor_isolation_and_idempotent_release():
    admission=StreamAdmission(3,2)
    first=admission.acquire('one')
    second=admission.acquire('one')
    assert admission.acquire('one') is None
    third=admission.acquire('two')
    assert admission.acquire('three') is None
    first();first()
    other=admission.acquire('three')
    assert other is not None
    second();third();other()
    assert admission._active==0 and admission._actors=={}


@pytest.mark.parametrize('fail_at',[1,2,None])
def test_asgi_failure_before_body_iteration_releases_slot(fail_at):
    admission=StreamAdmission(1,1)
    release=admission.acquire('actor')
    started=False
    async def body():
        nonlocal started
        started=True
        yield 'event: complete\ndata: {}\n\n'
    response=AdmittedStream(body(),release=release,media_type='text/event-stream')
    async def scenario():
        calls=0
        async def send(message):
            nonlocal calls
            calls+=1
            if calls==fail_at:raise OSError('socket unavailable')
        async def receive():return {'type':'http.disconnect'}
        if fail_at is None:
            await response({'type':'http','asgi':{'spec_version':'2.4'}},receive,send)
        else:
            with pytest.raises(ClientDisconnect):
                await response({'type':'http','asgi':{'spec_version':'2.4'}},receive,send)
    asyncio.run(scenario())
    assert started==(fail_at!=1)
    assert admission.acquire('actor') is not None


def test_journal_failure_has_fixed_retryable_event_and_no_invented_cursor():
    journal=Journal()
    seen=[]
    def broken(*args):raise OSError('password=not-for-client')
    journal.events=broken
    async def scenario():
        chunks=[chunk async for chunk in stream_events(journal,'job',0,Request(),lambda:None,on_error=lambda exc:seen.append(type(exc).__name__))]
        assert chunks[0]=='retry: 1000\n\n'
        assert 'EVENT_STREAM_UNAVAILABLE' in chunks[-1] and 'retryable' in chunks[-1]
        assert 'not-for-client' not in ''.join(chunks) and 'id:' not in ''.join(chunks)
    run_scenario(scenario)
    assert seen==['OSError']


def test_http_admission_and_stream_diagnostics_are_sanitized(tmp_path,monkeypatch):
    import httpx
    from orbitflow.backend.api import create_app
    from orbitflow.backend.database import ApplicationDatabase
    from orbitflow.backend.jobs import InventoryJobs
    from orbitflow.backend.security import bootstrap
    from orbitflow.backend.workbook import WorkbookTargets
    db=ApplicationDatabase(tmp_path/'app.db')
    db.initialize()
    try:
        actor=bootstrap(db,'admin','fixture-password')
        workbook=tmp_path/'devices.xlsx'
        WorkbookTargets(db,workbook).put(actor,'192.0.2.1','fixture-user','fixture-password')
        job_id=InventoryJobs(db,workbook).submit(actor,['192.0.2.1'])
        app=create_app(db,workbook=workbook,secure_cookies=False,log_root=tmp_path/'logs')
        original=StreamAdmission.acquire
        async def scenario():
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as client:
                await client.post('/api/v1/auth/login',json={'username':'admin','password':'fixture-password'})
                url='/api/v1/inventory-refresh-jobs/'+job_id+'/events'
                monkeypatch.setattr(StreamAdmission,'acquire',lambda *a:None)
                blocked=await client.get(url)
                assert blocked.status_code==503 and blocked.json()['error']['code']=='STREAM_LIMIT'
                monkeypatch.setattr(StreamAdmission,'acquire',original)
                def failed(*args):raise ValueError('sensitive-event-password')
                monkeypatch.setattr(InventoryJobs,'events',failed)
                response=await client.get(url)
                assert response.status_code==200 and 'EVENT_STREAM_UNAVAILABLE' in response.text
                assert 'sensitive-event-password' not in response.text
        run_scenario(scenario)
        diagnostic=''.join(path.read_text() for path in (tmp_path/'logs/api').rglob('exceptions.log'))
        assert 'Event stream journal failed' in diagnostic and 'sensitive-event-password' not in diagnostic
        assert InventoryJobs(db,workbook).get(job_id)['state']=='queued'
    finally:
        db.close()
