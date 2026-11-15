"""Protected immutable plan/review adapter never calls a device or grants apply."""
from concurrent.futures import ThreadPoolExecutor
import httpx
import pytest
from orbitflow.backend.configuration_plans import ConfigurationPlans
from orbitflow.backend.authorization import Administration
from orbitflow.backend.runs import RunConflict
from orbitflow.backend.api import create_app
from test_backend_mac_jobs import environment
from test_backend_mac_projection import pipeline
from test_configuration_execution import make_plan
from test_backend_events import run_scenario


def test_protected_plan_persists_review_versions_and_refuses_conflicts(environment,tmp_path):
    db,_,connections,admin,_,_=environment
    service=ConfigurationPlans(db,tmp_path/'plans')
    _,request,plan=make_plan()
    saved=service.create(admin,plan.content)
    assert saved['digest']==plan.digest and saved['version']==0 and not saved['execution_authorized']
    db.initialize()
    assert service.get(admin,saved['plan_id'],include_content=True)['content']==plan.content
    def review():
        try:return service.review(admin,saved['plan_id'],plan.digest,0,{request['row_id']:'Approve'})
        except RunConflict:return None
    with ThreadPoolExecutor(2) as pool:results=list(pool.map(lambda _:review(),range(2)))
    assert sum(value is not None for value in results)==1
    current=service.get(admin,saved['plan_id'])
    assert current['version']==1 and not current['execution_authorized']
    assert current['review']['decisions'][request['row_id']]=='Approve'
    assert connections==[]
    with pytest.raises(RunConflict):service.review(admin,saved['plan_id'],'0'*64,1,{})
    user=Administration(db).put_user(admin,'operator','operator',password='fixture-password')['user_id']
    with pytest.raises(PermissionError):service.get(user,saved['plan_id'],include_content=True)


def test_plan_audit_failure_does_not_publish_registry_entry(environment,tmp_path,monkeypatch):
    import orbitflow.backend.configuration_plans as module
    db,_,_,admin,_,_=environment
    service=ConfigurationPlans(db,tmp_path/'plans')
    _,_,plan=make_plan()
    monkeypatch.setattr(module,'audit',lambda *a:(_ for _ in ()).throw(OSError('private detail')))
    with pytest.raises(OSError):service.create(admin,plan.content)
    with db.engine.connect() as c:assert c.exec_driver_sql('SELECT count(*) FROM configuration_plans').scalar_one()==0
    assert not list(tmp_path.glob('plans/*/plan.json'))


def test_plan_http_auth_csrf_validation_and_non_authorizing_review(environment,tmp_path):
    db,_,connections,admin,jobs,_=environment
    app=create_app(db,secure_cookies=False,log_root=tmp_path/'logs')
    _,request,plan=make_plan()
    async def scenario():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as c:
            url='/api/v1/configuration/plans'
            assert (await c.post(url,json={'content':plan.content})).status_code==401
            login=await c.post('/api/v1/auth/login',json={'username':'admin','password':'fixture-password'})
            headers={'X-CSRF-Token':login.json()['csrf_token']}
            assert (await c.post(url,json={'content':plan.content})).status_code==403
            invalid=await c.post(url,json={'content':'password=secret-token'},headers=headers)
            assert invalid.status_code==422 and 'secret-token' not in invalid.text
            created=await c.post(url,json={'content':plan.content},headers=headers)
            assert created.status_code==200,created.text
            identity=created.json()['plan_id']
            review=await c.post(url+'/'+identity+'/reviews',headers=headers,json={'expected_digest':plan.digest,'expected_version':0,'decisions':{request['row_id']:'Approve'}})
            assert review.status_code==200,review.text
            assert review.json()['execution_authorized'] is False
            assert (await c.get(url+'/'+identity+'/content')).headers['cache-control']=='no-store'
    run_scenario(scenario)
    assert connections==[]
