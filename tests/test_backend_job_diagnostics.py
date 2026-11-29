"""Single-worker lifecycle diagnostics never expose arbitrary failure text."""
import json
from pathlib import Path
from unittest.mock import Mock
from test_backend_mac_jobs import environment
from test_backend_mac_projection import pipeline
from test_inventory_refresh import CONFIG


def test_worker_diagnostics_correlate_outcome_projection_and_terminal_status(environment):
    db,_,_,admin,jobs,_=environment
    job=jobs.submit(admin,['192.0.2.1'],mac_options={})
    assert jobs.run_next(CONFIG,authorize_actor=True)['state']=='completed'
    records=[json.loads(line) for path in Path(jobs.log_root).glob('jobs/*/jobs.log') for line in path.read_text().splitlines()]
    entries=[item for item in records if item.get('job_id')==job]
    assert {'job_started','job_outcome','job_projection','job_finished'}<={item['event'] for item in entries}
    assert all('fixture-password' not in json.dumps(item) for item in entries)


def test_worker_exception_text_is_not_logged_and_sink_failure_preserves_outcome(environment,monkeypatch):
    import orbitflow.mac_lookup as mac
    db,_,_,admin,jobs,_=environment
    monkeypatch.setattr(mac,'run_lookup',Mock(side_effect=RuntimeError('token=private-unlogged-secret')))
    job=jobs.submit(admin,['192.0.2.1'],mac_options={})
    assert jobs.run_next(CONFIG)['state']=='failed'
    text=''.join(path.read_text() for path in Path(jobs.log_root).glob('jobs/*/jobs.log'))
    assert 'RuntimeError' in text and 'private-unlogged-secret' not in text
    # Secondary diagnostics cannot rewrite an already committed terminal result.
    monkeypatch.setattr(jobs,'_diagnostic',Mock(return_value=False))
    second=jobs.submit(admin,['192.0.2.1'],mac_options={})
    result=jobs.run_next(CONFIG)
    assert result['job_id']==second and result['state']=='failed'
    with db.engine.connect() as c:
        assert c.exec_driver_sql("SELECT count(*) FROM audit_events WHERE action='job_diagnostics_unavailable' AND resource_id=?",(second,)).scalar_one()==1
