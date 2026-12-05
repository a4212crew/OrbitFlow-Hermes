"""Local diagnostics and configured CORS do not imply device readiness."""
import json
import sys
from pathlib import Path
import httpx
import pytest
from orbitflow.backend.api import create_app
from orbitflow.backend.health import worker_state
from orbitflow.backend.worker import worker_ownership
from test_backend_mac_jobs import environment
from test_backend_mac_projection import pipeline
from test_backend_events import run_scenario


def test_health_authentication_no_probe_and_readiness_csrf(environment,tmp_path):
    db,_,connections,_,_,_=environment
    called=[]
    app=create_app(db,secure_cookies=False,log_root=tmp_path/'logs',teleport_readiness=lambda:called.append(True) or True)
    async def scenario():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as c:
            assert (await c.get('/api/v1/system/health')).status_code==401
            login=await c.post('/api/v1/auth/login',json={'username':'admin','password':'fixture-password'})
            result=await c.get('/api/v1/system/health')
            assert result.status_code==200 and result.json()['worker']==('not_running' if sys.platform=='linux' else 'unsupported')
            assert result.json()['storage']['free_bytes']>0 and called==[]

            assert (await c.post('/api/v1/system/teleport/readiness')).status_code==403
            result=await c.post('/api/v1/system/teleport/readiness',headers={'X-CSRF-Token':login.json()['csrf_token']})
            assert result.json()=={'configured':True,'ready':True,'reachability_tested':False}
    run_scenario(scenario)
    assert called==[True] and connections==[]


@pytest.mark.skipif(sys.platform!='linux',reason='Managed worker ownership is Linux-only')
def test_health_uses_real_worker_lock(environment,tmp_path):
    db = environment[0]
    app=create_app(db,secure_cookies=False,log_root=tmp_path/'logs')
    async def scenario():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as c:
            await c.post('/api/v1/auth/login',json={'username':'admin','password':'fixture-password'})
            assert worker_state(db) == 'not_running'
            with worker_ownership(db):
                assert worker_state(db) == 'running'
                assert (await c.get('/api/v1/system/health')).json()['worker']=='running'
            assert worker_state(db) == 'not_running'
    run_scenario(scenario)


@pytest.mark.parametrize('origins',[['*'],['http://frontend.example'],['https://frontend.example/path'],['https://user:password@frontend.example']])
def test_cors_configuration_rejects_unsafe_origins(environment,origins):
    with pytest.raises(ValueError):create_app(environment[0],allowed_origins=origins)


def test_cors_preflight_is_allowlisted_and_access_logged(environment,tmp_path):
    app=create_app(environment[0],secure_cookies=False,allowed_origins=['https://ui.example'],log_root=tmp_path/'logs')
    async def scenario():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as c:
            headers={'Origin':'https://ui.example','Access-Control-Request-Method':'POST','Access-Control-Request-Headers':'X-CSRF-Token'}
            result=await c.options('/api/v1/auth/login',headers=headers)
            assert result.status_code==200 and result.headers['access-control-allow-origin']=='https://ui.example'
            headers['Origin']='https://attacker.example'
            assert (await c.options('/api/v1/auth/login',headers=headers)).status_code==400
    run_scenario(scenario)
    records=[json.loads(line) for path in (tmp_path/'logs').glob('api/*/access.log') for line in path.read_text().splitlines()]
    completed=[item for item in records if item.get('event')=='request_completed']
    assert len(completed)==2 and {item['http_status'] for item in completed}=={200,400}
    assert len({item['request_id'] for item in completed})==2


def test_allowed_cors_origin_can_read_sanitized_unexpected_error(environment,tmp_path,monkeypatch):
    from orbitflow.backend.authorization import Administration
    app=create_app(environment[0],secure_cookies=False,allowed_origins=['https://ui.example'],log_root=tmp_path/'logs')
    def broken(*args,**kwargs):raise RuntimeError('private-secret-content')
    monkeypatch.setattr(Administration,'page',broken)
    async def scenario():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as c:
            await c.post('/api/v1/auth/login',json={'username':'admin','password':'fixture-password'})
            response=await c.get('/api/v1/users',headers={'Origin':'https://ui.example'})
            assert response.status_code==500 and 'private-secret-content' not in response.text
            assert response.headers['access-control-allow-origin']=='https://ui.example'
    run_scenario(scenario)


@pytest.mark.skipif(sys.platform!='linux',reason='Managed API ownership integration requires Linux')
def test_managed_transport_profile_wires_readiness_without_manual_enable(environment,tmp_path,monkeypatch):
    from orbitflow.backend.__main__ import main
    from orbitflow.environment import save_profile,PATHS
    from orbitflow.backend import worker
    import uvicorn
    import httpx
    from test_backend_events import run_scenario
    profile=tmp_path/'profile.toml'
    save_profile(dict(teleport=dict(proxy='example.test',cluster='example.test',bastion_host='jump.test',bastion_user='operator'),
        execution=dict(connection_start_interval=0,connection_retry_delay=0),paths=PATHS),profile)
    apps=[];probes=[]
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(uvicorn,'run',lambda app,**kwargs:apps.append(app))
    monkeypatch.setattr(worker,'teleport_ready',lambda config:probes.append(config) or True)
    main(['--database',str(environment[0].path),'serve','--transport-profile',str(profile)])
    assert probes==[]
    async def scenario():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=apps[0]),base_url='https://test') as client:
            login=await client.post('/api/v1/auth/login',json=dict(username='admin',password='fixture-password'))
            headers={'X-CSRF-Token':login.json()['csrf_token']}
            result=await client.post('/api/v1/system/teleport/readiness',headers=headers)
            assert result.status_code==200 and result.json()['ready'] is True
            disabled=await client.post('/api/v1/configuration/manual/preparations',headers=headers,json=dict(rows=[dict(source_row=2,management_ip='192.0.2.1',commands='hostname test')],password='not-used'))
            assert disabled.status_code==503
    run_scenario(scenario)
    assert len(probes)==1
