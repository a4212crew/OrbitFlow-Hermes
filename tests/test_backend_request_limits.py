"""Oversized bodies, including untrusted chunked input, never reach handlers."""
import httpx
from orbitflow.backend.api import create_app
from test_backend_mac_jobs import environment
from test_backend_mac_projection import pipeline
from test_backend_events import run_scenario


def test_body_limits_log_all_rejections_without_recording_contents(environment,tmp_path):
    app=create_app(environment[0],secure_cookies=False,log_root=tmp_path/'limited-logs',max_request_bytes=128)
    async def scenario():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as c:
            too_large=await c.post('/api/v1/auth/login',content=b'private-secret-marker'*20)
            assert too_large.status_code==413
            assert too_large.headers['X-Request-ID']==too_large.json()['error']['request_id']
            async def chunks():
                yield b'x'*65
                yield b'y'*64
            streamed=await c.post('/api/v1/auth/login',content=chunks())
            assert streamed.status_code==413
            bad=await c.post('/api/v1/auth/login',content=b'{}',headers={'Content-Length':'-1'})
            assert bad.status_code==400
            valid=await c.post('/api/v1/auth/login',json=dict(username='admin',password='fixture-password'))
            assert valid.status_code==200
            assert (await c.get('/api/v1/identity')).status_code in {200,404}
    run_scenario(scenario)
    logs=''.join(path.read_text() for path in (tmp_path/'limited-logs').rglob('*.log'))
    assert 'private-secret-marker' not in logs
    assert 'REQUEST_TOO_LARGE' in logs


def test_global_admission_rejects_before_body_and_releases_after_cancellation():
    import asyncio
    from orbitflow.backend.request_limits import RequestBodyLimit
    async def scenario():
        entered=asyncio.Event();release=asyncio.Event();sent=[]
        async def application(scope,receive,send):
            entered.set();await release.wait()
        middleware=RequestBodyLimit(application,concurrency=1)
        scope=dict(type='http',headers=[],state={'request_id':'bounded'})
        async def receive():return dict(type='http.request',body=b'',more_body=False)
        async def send(message):sent.append(message)
        first=asyncio.create_task(middleware(dict(scope),receive,send))
        await entered.wait()
        async def forbidden_receive():raise AssertionError('Overloaded request body was read')
        await middleware(dict(scope),forbidden_receive,send)
        assert next(item for item in sent if item['type']=='http.response.start')['status']==503
        first.cancel()
        try:await first
        except asyncio.CancelledError:pass
        release.set();await middleware(dict(scope),receive,send)
        assert middleware.active==0
    asyncio.run(scenario())


def test_slow_incomplete_body_times_out_without_dispatch():
    import asyncio
    from orbitflow.backend.request_limits import RequestBodyLimit
    async def scenario():
        calls=[];sent=[]
        async def app(*args):calls.append('dispatch')
        async def receive():await asyncio.sleep(60)
        async def send(message):sent.append(message)
        limit=RequestBodyLimit(app,body_timeout=0.01)
        await limit(dict(type='http',headers=[],state={}),receive,send)
        assert sent[0]['status']==408 and calls==[] and limit.active==0
    asyncio.run(scenario())


def test_body_deadline_remains_absolute_after_slow_chunk_processing():
    import asyncio,time
    from orbitflow.backend.request_limits import RequestBodyLimit
    async def scenario():
        calls=[];sent=[];chunks=0
        async def app(*args):calls.append('dispatch')
        async def receive():
            nonlocal chunks
            chunks+=1
            if chunks==1:
                time.sleep(0.02)
                return dict(type='http.request',body=b'x',more_body=True)
            return dict(type='http.request',body=b'',more_body=False)
        async def send(message):sent.append(message)
        await RequestBodyLimit(app,body_timeout=0.01)(dict(type='http',headers=[],state={}),receive,send)
        assert sent[0]['status']==408 and calls==[]
    asyncio.run(scenario())
