"""New CLI sources retain provenance without importing historical device facts."""
from pathlib import Path
import pytest
from orbitflow.result_spool import ResultSpool
from orbitflow.run_catalog import APP_TASKS,PROTECTED_TASKS,catalog_scope
from orbitflow.backend.database import ApplicationDatabase
from orbitflow.backend.runs import RunRegistry


@pytest.mark.parametrize('task',sorted(APP_TASKS))
def test_all_application_tasks_register_without_observation_backfill(tmp_path,monkeypatch,task):
    monkeypatch.chdir(tmp_path)
    db=ApplicationDatabase();db.initialize()
    with catalog_scope(db):
        spool=ResultSpool.create('outputs/runs/test',task,0)
        with spool.collection():pass
        spool.consume(lambda source: 'output',cleanup=True)
    registry=RunRegistry(db)
    item=registry.list()['items'][0]
    assert item['source_run_id']==spool.manifest['run_id']
    assert item['source_job_id'] is None and item['origin']=='cli'
    assert item['protected']==(task in PROTECTED_TASKS)
    assert item['state']=='consumed' and item['availability']=='available'
    assert (spool.path/'r.db').exists()
    with db.engine.connect() as c:
        assert c.exec_driver_sql('SELECT count(*) FROM devices').scalar_one()==0
        assert c.exec_driver_sql("SELECT count(*) FROM audit_events WHERE action='run_registered'").scalar_one()==1


def test_physical_short_names_remain_unchanged_across_roots(tmp_path,monkeypatch):
    monkeypatch.chdir(tmp_path)
    db=ApplicationDatabase();db.initialize()
    with catalog_scope(db):
        a=ResultSpool.create('outputs/runs/one','manual_configuration',0,short_name=True)
        b=ResultSpool.create('outputs/runs/two','manual_configuration',0,short_name=True)
    assert a.path.name==b.path.name
    rows=RunRegistry(db).list()['items']
    assert len(rows)==2 and rows[0]['run_id']!=rows[1]['run_id']
    assert rows[0]['source_run_id']==rows[1]['source_run_id']


def test_catalog_audit_failure_stops_before_collection(tmp_path,monkeypatch):
    import orbitflow.backend.runs as runs
    monkeypatch.chdir(tmp_path)
    db=ApplicationDatabase();db.initialize()
    monkeypatch.setattr(runs,'audit',lambda *args: (_ for _ in ()).throw(OSError('unavailable')))
    with catalog_scope(db),pytest.raises(OSError):
        ResultSpool.create('outputs/runs/test','inventory_refresh',1)
    manifest=next(Path('outputs/runs/test').glob('*/manifest.json'))
    assert 'created' in manifest.read_text()
    assert RunRegistry(db).list()['total']==0
