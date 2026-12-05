"""Offline coordinated private bundle restores keys, workbook, provenance and state."""
from datetime import datetime,timedelta,timezone
from uuid import uuid4
import json
import hashlib
import sys
import pytest
from orbitflow.backend.database import ApplicationDatabase
from orbitflow.backend.security import bootstrap,Accounts
from orbitflow.backend.installation_backup import backup_installation,restore_installation
from orbitflow.backend.maintenance import MaintenanceError
from orbitflow.backend.service_lifecycle import api_ownership
from orbitflow.backend.worker import worker_ownership
from orbitflow.backend.workbook import WorkbookTargets
from orbitflow.backend.jobs import InventoryJobs
from orbitflow.backend.legacy_approvals import LegacyApprovals
from orbitflow.inventory import SqliteInventoryStore
from test_configuration_plans import context,request_data


@pytest.fixture
def installation(tmp_path,context,request_data):
    root=tmp_path/'installation';(root/'outputs').mkdir(parents=True)
    db=ApplicationDatabase(root/'data/application/orbitflow.db');db.initialize()
    actor=bootstrap(db,'admin','fixture-password')
    workbook=root/'data/input/devices.xlsx'
    WorkbookTargets(db,workbook).put(actor,'192.0.2.1','fixture-user','fixture-password')
    SqliteInventoryStore(db,id_factory=lambda:'switch-1').reconcile(context)
    plans=LegacyApprovals(db,root/'outputs/runs/legacy_configuration_api',root/'data/configuration')
    plan=plans.create(actor,request_data)
    plans.decide(actor,plan['plan_id'],str(uuid4()),plan['digest'],'approved',(datetime.now(timezone.utc)+timedelta(hours=1)).isoformat())
    yield root,db,actor,workbook,plans,plan
    db.close()


@pytest.mark.skipif(sys.platform!='linux',reason='Coordinated installation backup uses Linux managed ownership')
def test_bundle_restore_keeps_signed_authority_and_relocates_safe_references(installation,tmp_path):
    root,db,actor,workbook,plans,plan=installation
    job=InventoryJobs(db,workbook).submit(actor,['192.0.2.1'])
    Accounts(db).login('admin','fixture-password')
    bundle=backup_installation(db,root,tmp_path/'bundle')
    target=restore_installation(bundle,tmp_path/'restored')
    restored=ApplicationDatabase(target/'data/application/orbitflow.db')
    try:
        restored.initialize()
        with restored.engine.connect() as c:
            assert c.exec_driver_sql('SELECT count(*) FROM sessions').scalar_one()==0
            assert c.exec_driver_sql('SELECT state FROM inventory_jobs WHERE job_id=?',(job,)).scalar_one()=='interrupted'
            assert c.exec_driver_sql('PRAGMA foreign_key_check').all()==[]
        verifier=LegacyApprovals(restored,target/'outputs/runs/legacy_configuration_api',target/'data/configuration')
        assert verifier.verify(actor,plan['plan_id'])['status']=='approved'
        assert verifier.get(actor,plan['plan_id'])['digest']==plan['digest']
        assert (target/'data/configuration/approval.key').read_bytes()==(root/'data/configuration/approval.key').read_bytes()
        assert WorkbookTargets(restored,target/'data/input/devices.xlsx').addresses()==['192.0.2.1']
        assert (target/'RESTORE_COMPLETE.json').is_file()
    finally:restored.close()


@pytest.mark.skipif(sys.platform!='linux',reason='Coordinated installation backup uses Linux managed ownership')
def test_active_services_and_destination_overwrite_are_refused(installation,tmp_path):
    root,db,_,_,_,_=installation
    for ownership in (api_ownership,worker_ownership):
        with ownership(db):
            with pytest.raises(RuntimeError):backup_installation(db,root,tmp_path/'blocked')
        assert not (tmp_path/'blocked').exists()
    bundle=backup_installation(db,root,tmp_path/'bundle')
    existing=tmp_path/'existing';existing.mkdir();(existing/'unrelated').write_text('keep')
    with pytest.raises(FileExistsError):restore_installation(bundle,existing)
    assert (existing/'unrelated').read_text()=='keep'
    with pytest.raises(MaintenanceError):backup_installation(db,root,root/'outputs/recursive-bundle')


@pytest.mark.skipif(sys.platform!='linux',reason='Linked installation backup uses Linux managed ownership')
def test_bundle_tampering_links_and_traversal_fail_before_publication(installation,tmp_path):
    root,db,_,_,_,_=installation
    link=root/'outputs/linked'
    try:
        link.symlink_to(root/'data/configuration/approval.key')
    except OSError as error:
        if getattr(error, 'winerror', None) == 1314:
            pytest.skip('Symlink construction unavailable: WinError 1314')
        raise
    with pytest.raises(MaintenanceError):backup_installation(db,root,tmp_path/'linked-bundle')
    link.unlink()
    bundle=backup_installation(db,root,tmp_path/'bundle')
    manifest_path=bundle/'manifest.json';original=manifest_path.read_text()
    manifest=json.loads(original);manifest['files'][0]['path']='../outside'
    manifest_path.write_text(json.dumps(manifest))
    with pytest.raises(MaintenanceError):restore_installation(bundle,tmp_path/'bad')
    assert not (tmp_path/'bad').exists()
    manifest_path.write_text(original)
    (bundle/'data/configuration/approval.key').write_bytes(b'altered')
    with pytest.raises(MaintenanceError):restore_installation(bundle,tmp_path/'bad')
    assert not (tmp_path/'bad').exists()


@pytest.fixture
def small_bundle(tmp_path):
    """Real schema-valid snapshot; no managed installation backup is simulated."""
    bundle = tmp_path/'small-bundle'
    path = bundle/'data/application/orbitflow.db'
    db = ApplicationDatabase(path); db.initialize(); db.close()
    payload = bundle/'outputs/capture.txt'; payload.parent.mkdir()
    payload.write_bytes(b'synthetic capture')
    entries = [dict(path=p.relative_to(bundle).as_posix(),
                    sha256=hashlib.sha256(p.read_bytes()).hexdigest(), size_bytes=p.stat().st_size)
               for p in (path, payload)]
    manifest = dict(format=1,operation_id=str(uuid4()),created_at=datetime.now(timezone.utc).isoformat(),
                    source_root=str(tmp_path/'source'),database='data/application/orbitflow.db',files=entries)
    (bundle/'manifest.json').write_text(json.dumps(manifest))
    return bundle, manifest


@pytest.mark.parametrize('damage', ['malformed','traversal','duplicate','hash','missing_app','missing_file'])
def test_portable_bundle_validation_rejects_before_publication(small_bundle,tmp_path,damage):
    bundle, manifest = small_bundle
    original = (bundle/'data/application/orbitflow.db').read_bytes()
    if damage == 'malformed':manifest.pop('format')
    elif damage == 'traversal':manifest['files'][0]['path'] = '../outside'
    elif damage == 'duplicate':manifest['files'].append(dict(manifest['files'][0]))
    elif damage == 'hash':manifest['files'][0]['sha256'] = '0'*64
    elif damage == 'missing_app':manifest['files'] = manifest['files'][1:]
    else:(bundle/'outputs/capture.txt').unlink()
    (bundle/'manifest.json').write_text(json.dumps(manifest))
    destination = tmp_path/'rejected'
    if damage == 'missing_file':
        with pytest.raises(FileNotFoundError):restore_installation(bundle,destination)
    else:
        reason = {'malformed':'Invalid installation manifest','traversal':'Invalid bundle path',
                  'duplicate':'Duplicate bundle path','hash':'Bundle integrity mismatch',
                  'missing_app':'Application snapshot missing'}[damage]
        with pytest.raises(MaintenanceError,match=reason):restore_installation(bundle,destination)
    assert not destination.exists()
    assert (bundle/'data/application/orbitflow.db').read_bytes() == original


def test_portable_bundle_existing_destination_preserves_unrelated_bytes(small_bundle,tmp_path):
    bundle, _ = small_bundle
    existing = tmp_path/'existing'; existing.mkdir()
    (existing/'unrelated').write_bytes(b'keep')
    with pytest.raises(FileExistsError):restore_installation(bundle,existing)
    assert [(p.name,p.read_bytes()) for p in existing.iterdir()] == [('unrelated',b'keep')]


def test_portable_recursive_bundle_destination_rejected_before_ownership(tmp_path):
    source = tmp_path/'installation'
    db = ApplicationDatabase(source/'data/application/orbitflow.db');db.initialize()
    try:
        destination = source/'outputs/recursive'
        with pytest.raises(MaintenanceError,match='outside source installation'):
            backup_installation(db,source,destination)
        assert not destination.exists()
    finally:db.close()
