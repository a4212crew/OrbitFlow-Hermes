"""Self-service password rotation, session revocation and paginated administration."""
import httpx
import pytest
from orbitflow.backend.security import Accounts
from orbitflow.backend.authorization import Administration
from test_backend_mac_jobs import environment
from test_backend_mac_projection import pipeline
from test_backend_events import run_scenario


def test_password_change_revokes_all_sessions_and_audit_failure_rolls_back(environment,monkeypatch):
    import orbitflow.backend.security as module
    db,_,_,admin,_,_=environment
    accounts=Accounts(db)
    first,_=accounts.login('admin','fixture-password')
    second,_=accounts.login('admin','fixture-password')
    with pytest.raises(PermissionError):accounts.change_password(admin,'wrong-password','replacement-password')
    original=module.audit
    monkeypatch.setattr(module,'audit',lambda *a:(_ for _ in ()).throw(OSError('private diagnostic')))
    with pytest.raises(OSError):accounts.change_password(admin,'fixture-password','replacement-password')
    assert accounts.resolve(first) and accounts.resolve(second)
    monkeypatch.setattr(module,'audit',original)
    accounts.change_password(admin,'fixture-password','replacement-password')
    assert accounts.resolve(first) is None and accounts.resolve(second) is None
    assert accounts.login('admin','replacement-password')
    assert accounts.login('admin','fixture-password') is None


def test_password_http_csrf_session_revocation_and_admin_pagination(environment):
    db,_,_,admin,_,app=environment
    service=Administration(db)
    service.put_user(admin,'viewer','viewer',password='fixture-password')
    service.put_group(admin,'empty',[],[])
    async def scenario():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as c:
            login=await c.post('/api/v1/auth/login',json={'username':'admin','password':'fixture-password'})
            headers={'X-CSRF-Token':login.json()['csrf_token']}
            page=await c.get('/api/v1/users?limit=1&offset=1')
            assert page.status_code==200 and page.json()['total']==2 and len(page.json()['items'])==1
            assert (await c.get('/api/v1/device-groups?limit=1')).json()['total']==1
            assert (await c.get('/api/v1/users?limit=0')).status_code==422
            body={'current_password':'fixture-password','new_password':'replacement-password'}
            assert (await c.post('/api/v1/auth/password',json=body)).status_code==403
            response=await c.post('/api/v1/auth/password',json=body,headers=headers)
            assert response.status_code==204,response.text
            assert (await c.get('/api/v1/auth/me')).status_code==401
            assert (await c.post('/api/v1/auth/login',json={'username':'admin','password':'replacement-password'})).status_code==200
    run_scenario(scenario)


def test_password_verification_attempts_are_durably_bounded(environment):
    db,_,_,admin,_,_=environment
    accounts=Accounts(db)
    for _ in range(5):
        with pytest.raises(PermissionError):accounts.change_password(admin,'wrong-password','replacement-password')
    with pytest.raises(PermissionError):accounts.change_password(admin,'fixture-password','replacement-password')
    with db.engine.connect() as c:
        assert c.exec_driver_sql("SELECT count(*) FROM audit_events WHERE action='password_change_throttled'").scalar_one()==1
