"""Explicit history adoption never imports observations or changes physical IDs."""
import pytest
from orbitflow.backend.run_reconciliation import RunReconciliation
from orbitflow.backend.runs import RunRegistry,RunUnavailable,RunConflict
from orbitflow.backend.authorization import Administration
from orbitflow.result_spool import ResultSpool
from test_backend_mac_jobs import environment
from test_backend_mac_projection import pipeline


def test_discovery_adoption_preserves_source_and_never_backfills(environment,tmp_path):
    db,_,connections,admin,_,_=environment
    root=tmp_path/'history'
    spool=ResultSpool.create(root,'interface_vlan_report',0)
    with spool.collection():pass
    # Simulate only a lost catalog receipt, never alter the physical source.
    with db.transaction() as c:c.exec_driver_sql('DELETE FROM retained_runs WHERE path=?',(str(spool.path),))
    service=RunReconciliation(RunRegistry(db,(root,)))
    discovered=service.discover(admin)['items'][0]
    assert discovered['registered_run_id'] is None and 'path' not in discovered
    with pytest.raises(RunConflict):service.adopt(admin,discovered['candidate_id'],'0'*64)
    adopted=service.adopt(admin,discovered['candidate_id'],discovered['fingerprint'])
    assert adopted['source_run_id']==spool.manifest['run_id']
    assert service.adopt(admin,discovered['candidate_id'],discovered['fingerprint'])['run_id']==adopted['run_id']
    with db.engine.connect() as c:assert c.exec_driver_sql('SELECT count(*) FROM observations').scalar_one()==0
    assert connections==[]


def test_discovery_rejects_scopes_links_active_sources_and_audit_failure(environment,tmp_path,monkeypatch):
    import orbitflow.backend.run_reconciliation as module
    db,_,_,admin,_,_=environment
    root=tmp_path/'history';spool=ResultSpool.create(root,'configuration_execution',0)
    service=RunReconciliation(RunRegistry(db,(root,)))
    viewer=Administration(db).put_user(admin,'viewer','viewer',password='fixture-password')['user_id']
    with pytest.raises(PermissionError):service.discover(viewer)
    with spool.lease():assert service.discover(admin)['items']==[]
    with pytest.raises(RunUnavailable):service.adopt(admin,'0'*64,'0'*64)
    monkeypatch.setattr(module,'audit',lambda *args:(_ for _ in ()).throw(OSError('private failure')))
    with pytest.raises(OSError):service.discover(admin)
