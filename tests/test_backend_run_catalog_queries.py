"""Scoped filtered catalog and bounded size aggregation; offline only."""
from pathlib import Path
import pytest
import httpx
from orbitflow.backend.api import create_app
from orbitflow.backend.authorization import Administration
from test_backend_runs import completed
from test_backend_mac_jobs import environment
from test_backend_mac_projection import pipeline
from test_backend_events import run_scenario


def test_catalog_filters_and_summary_share_current_source_metadata(environment):
    registry,result,run_id=completed(environment)
    db,_,_,admin,_,_=environment
    item=registry.list_for(admin,task='mac_table',collection_complete=True)['items'][0]
    assert item['module']=='orbitflow.mac_lookup'
    assert registry.list_for(admin,module='orbitflow.reporting')['total']==0
    assert registry.list_for(admin,origin='backend',state='collected',offset=1)['items']==[]
    summary=registry.summary_for(admin,task='mac_table')
    assert summary['total']==summary['available']==summary['collection_complete']==1
    assert summary['known_size_bytes']==item['size_bytes'] and summary['unknown_size_count']==0
    (Path(result['run_path'])/'unrelated.txt').write_text('unrelated')
    summary=registry.summary_for(admin)
    assert summary['unavailable']==summary['collection_unknown']==summary['unknown_size_count']==1
    assert summary['known_size_bytes']==0


@pytest.mark.parametrize('filters',[{'task':'bad'},{'module':'path/to/file'},{'protected':1},{'state':'bad'},{'extra':True}])
def test_catalog_invalid_filters_fail_closed(environment,filters):
    registry,result,run_id=completed(environment)
    admin=environment[3]
    with pytest.raises(ValueError):registry.list_for(admin,**filters)
    with pytest.raises(ValueError):registry.summary_for(admin,**filters)


def test_catalog_summary_api_roles_and_validation(environment,tmp_path):
    registry,result,run_id=completed(environment)
    db,_,_,admin,jobs,_=environment
    Administration(db).put_user(admin,'viewer','viewer',password='fixture-password')
    app=create_app(db,secure_cookies=False,log_root=tmp_path/'logs',run_roots=(jobs.run_root,))
    async def scenario():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as client:
            assert (await client.get('/api/v1/runs/summary')).status_code==401
            await client.post('/api/v1/auth/login',json={'username':'viewer','password':'fixture-password'})
            assert (await client.get('/api/v1/runs/summary')).status_code==403
            await client.post('/api/v1/auth/login',json={'username':'admin','password':'fixture-password'})
            result=await client.get('/api/v1/runs/summary?task=mac_table&collection_complete=true')
            assert result.status_code==200,result.text
            assert result.json()['available']==1 and 'path' not in result.text
            assert (await client.get('/api/v1/runs?task=bad')).status_code==422
            assert (await client.get('/api/v1/runs?module=orbitflow.reporting')).json()['total']==0
    run_scenario(scenario)
