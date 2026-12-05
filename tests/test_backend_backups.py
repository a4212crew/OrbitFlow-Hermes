"""Protected backup metadata/jobs/downloads; synthetic transport only."""
import httpx
import pytest
from orbitflow import configuration_backup as backup,mac_lookup
from orbitflow.backend.backup_metadata import BackupMetadata
from orbitflow.backend.runs import RunRegistry,RunUnavailable
from orbitflow.inventory import SqliteInventoryStore
from test_backend_mac_jobs import environment
from test_backend_mac_projection import pipeline
from test_backend_events import run_scenario
from test_inventory_refresh import CONFIG


def test_backup_job_metadata_download_audit_and_tamper(environment,monkeypatch,tmp_path):
    db,_,connections,admin,jobs,app=environment
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(backup,'connect_device',mac_lookup.connect_device)
    monkeypatch.setattr(backup.ConfigurationService,'collect',lambda *a,**kw:'hostname router\ninterface Gi0/1\n')
    monkeypatch.setattr(backup,'recover_failed_devices',lambda *a,**kw:pytest.fail('HTTP exported Excel'))
    async def scenario():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as c:
            login=await c.post('/api/v1/auth/login',json=dict(username='admin',password='fixture-password'))
            headers={'X-CSRF-Token':login.json()['csrf_token'],'Idempotency-Key':'backup-1'}
            url='/api/v1/backup-collection-jobs'
            response=await c.post(url,json=dict(management_ips=['192.0.2.1']),headers=headers)
            assert response.status_code==202,response.text
            identity=response.json()['job_id']
            assert connections==[]
            result=jobs.run_next(CONFIG,authorize_actor=True)
            assert result['state']=='completed',result
            assert result['projection_state']=='complete'
            assert (await c.get(url+'/'+identity)).status_code==200
            assert (await c.get('/api/v1/core-collection-jobs/'+identity)).status_code==404
            ctx=SqliteInventoryStore(db).contexts()[0]
            metadata=await c.get(f'/api/v1/devices/{ctx.device_id}/backups')
            assert metadata.status_code==200,metadata.text
            item=metadata.json()['items'][0]
            assert 'path' not in item and item['size_bytes']>0
            source=next(r for r in RunRegistry(db,(jobs.run_root,)).list_for(admin)['items'] if r['source_job_id']==identity)
            assert source['protected']
            assert RunRegistry(db,(jobs.run_root,)).replay(admin,source['run_id'])['processed']==1
            route='/api/v1/configuration-backups/'+item['backup_id']+'/artifact'
            artifact=await c.get(route)
            assert artifact.status_code==200 and artifact.content==b'hostname router\ninterface Gi0/1\n'
            assert artifact.headers['cache-control']=='no-store'
            assert connections==['192.0.2.1']
            with db.engine.connect() as con:
                path=con.exec_driver_sql('SELECT path FROM configuration_backups').scalar_one()
                assert con.exec_driver_sql("SELECT count(*) FROM audit_events WHERE action='configuration_backup_downloaded'").scalar_one()==1
            from pathlib import Path
            Path(path).write_text('changed')
            assert (await c.get(route)).status_code==404
            assert (await c.get('/api/v1/configuration-backups/unknown/artifact')).status_code==404
    run_scenario(scenario)


@pytest.mark.parametrize('case', ['portable', 'symlink'])
def test_backup_download_denied_outside_root_symlink_hardlink_and_audit_failure(environment,tmp_path,monkeypatch,case):
    from orbitflow.backend.authorization import Administration
    import orbitflow.backend.backup_metadata as module
    from orbitflow.backend.backup_metadata import backup_capture
    from test_inventory_refresh import NOW
    db,_,_,admin,jobs,_=environment
    mac_lookup.run_lookup([dict(management_ip='192.0.2.1',username='fixture-user',password='fixture-password')],CONFIG,inventory_path=db.path,export=False)
    ctx=SqliteInventoryStore(db).contexts()[0]
    root=tmp_path/'protected';root.mkdir()
    file=root/'one.txt';file.write_text('hostname router')
    service=BackupMetadata(db,root)
    item=backup_capture(ctx,file,NOW)
    assert service.publish('source',1,item)=='published'
    identity=service.saved(ctx.device_id)['items'][0]['backup_id']
    if case == 'symlink':
        original=file.read_bytes();file.unlink()
        (tmp_path/'outside.txt').write_bytes(original)
        try:
            file.symlink_to(tmp_path/'outside.txt')
        except OSError as error:
            if getattr(error, 'winerror', None) == 1314:
                pytest.skip('Symlink construction unavailable: WinError 1314')
            raise
        with pytest.raises(RunUnavailable):service.download(admin,identity)
        return
    viewer=Administration(db).put_user(admin,'viewer','viewer',password='fixture-password')['user_id']
    with pytest.raises(PermissionError):service.download(viewer,identity)
    import os
    os.link(file,root/'linked.txt')
    with pytest.raises(RunUnavailable):service.download(admin,identity)
    (root/'linked.txt').unlink()
    outside=tmp_path/'outside.txt';outside.write_bytes(file.read_bytes())
    with db.transaction() as c:
        c.exec_driver_sql('UPDATE configuration_backups SET path=? WHERE backup_id=?',(str(outside),identity))
    with pytest.raises(RunUnavailable):service.download(admin,identity)
    with db.transaction() as c:
        c.exec_driver_sql('UPDATE configuration_backups SET path=? WHERE backup_id=?',(str(file),identity))
    assert outside.read_bytes()==file.read_bytes()
    original_audit=module.audit
    monkeypatch.setattr(module,'audit',lambda *args:(_ for _ in ()).throw(OSError('private diagnostic')))
    with pytest.raises(OSError):service.download(admin,identity)
    monkeypatch.setattr(module,'audit',original_audit)
    opened=[]
    original_open=service._open
    def tracked(item):
        file=original_open(item);opened.append(file);return file
    monkeypatch.setattr(service,'_open',tracked)
    from contextlib import contextmanager
    original_transaction=db.transaction
    @contextmanager
    def failed_commit():
        with original_transaction() as c:
            yield c
            raise OSError('synthetic commit failure')
    monkeypatch.setattr(db,'transaction',failed_commit)
    with pytest.raises(OSError):service.download(admin,identity)
    assert opened[0].closed


def test_verified_failure_attempt_preserves_success_and_monotonic_history(environment,tmp_path):
    from orbitflow.backend.backup_metadata import backup_capture,backup_attempt
    from test_inventory_refresh import NOW
    from datetime import timedelta
    db,_,_,admin,_,_=environment
    mac_lookup.run_lookup([dict(management_ip='192.0.2.1',username='fixture-user',password='fixture-password')],CONFIG,inventory_path=db.path,export=False)
    context=SqliteInventoryStore(db).contexts()[0]
    root=tmp_path/'captures';root.mkdir();path=root/'capture.txt';path.write_text('hostname example')
    service=BackupMetadata(db,root)
    capture=backup_capture(context,path,NOW)
    assert service.publish('good',1,capture)=='published'
    failed=backup_attempt(context,NOW+timedelta(hours=1),success=False,stage='capture')
    assert service.publish('failure',1,None,attempt=failed)=='failed'
    assert service.publish('failure',1,None,attempt=failed)=='failed'
    old=backup_attempt(context,NOW-timedelta(hours=1),success=False,stage='write')
    service.publish('old',1,None,attempt=old)
    saved=service.saved(context.device_id)
    assert saved['total']==1 and saved['latest_attempt']['source_run_id']=='failure'
    assert service.attempts(context.device_id)['total']==3
    with pytest.raises(ValueError):service.publish('failure',1,None,attempt=dict(failed,stage='write'))


def test_actual_verified_capture_failure_is_durable_and_replayable(environment,tmp_path,monkeypatch):
    from orbitflow.backend.backup_metadata import replay_backup_run
    db,_,connections,admin,jobs,_=environment
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(backup,'connect_device',mac_lookup.connect_device)
    monkeypatch.setattr(backup.ConfigurationService,'collect',lambda *a,**kw:'hostname router\n')
    job=jobs.submit(admin,['192.0.2.1'],backup=True)
    assert jobs.run_next(CONFIG,authorize_actor=True)['state']=='completed'
    context=SqliteInventoryStore(db).contexts()[0]
    def fail(*args,**kwargs):raise OSError('raw-credential-output')
    monkeypatch.setattr(backup.ConfigurationService,'collect',fail)
    job=jobs.submit(admin,['192.0.2.1'],backup=True)
    result=jobs.run_next(CONFIG,authorize_actor=True)
    assert result['state']=='failed' and result['projection_state']=='complete'
    assert result['capability_outcomes'][0]['device_id']==context.device_id
    saved=BackupMetadata(db).saved(context.device_id)
    assert saved['total']==1 and saved['latest_attempt']['status']=='failed'
    count=len(connections)
    assert replay_backup_run(result['run_path'],db)==1
    assert len(connections)==count and BackupMetadata(db).attempts(context.device_id)['total']==2


def test_file_response_closes_descriptor_when_headers_cannot_be_sent():
    import asyncio
    from io import BytesIO
    from orbitflow.backend.file_response import FileStreamResponse
    file=BytesIO(b'owned')
    async def scenario():
        async def receive():return {'type':'http.disconnect'}
        async def send(message):raise OSError('synthetic send failure')
        from starlette.requests import ClientDisconnect
        with pytest.raises(ClientDisconnect):await FileStreamResponse(file,5)({'type':'http','asgi':{'spec_version':'2.4'}},receive,send)
    asyncio.run(scenario())
    assert file.closed


def test_backup_attempt_audit_failure_rolls_back_both_receipts(environment,tmp_path,monkeypatch):
    from orbitflow.backend import backup_metadata as module
    from test_inventory_refresh import NOW
    db,_,_,_,_,_=environment
    mac_lookup.run_lookup([dict(management_ip='192.0.2.1',username='fixture-user',password='fixture-password')],CONFIG,inventory_path=db.path,export=False)
    context=SqliteInventoryStore(db).contexts()[0]
    root=tmp_path/'owned';root.mkdir();path=root/'capture.txt';path.write_text('hostname test')
    service=BackupMetadata(db,root);capture=module.backup_capture(context,path,NOW)
    original=module.audit
    monkeypatch.setattr(module,'audit',lambda *args:(_ for _ in ()).throw(OSError('synthetic recording failure')))
    with pytest.raises(OSError):service.publish('atomic',1,capture)
    assert service.saved(context.device_id)['total']==0 and service.attempts(context.device_id)['total']==0
    monkeypatch.setattr(module,'audit',original)
    assert service.publish('atomic',1,capture)=='published'


def test_replacement_identity_revokes_collection_before_backup_commands(environment,tmp_path,monkeypatch):
    from orbitflow.backend.authorization import Administration
    from test_inventory_refresh import seed
    db,_,_,admin,jobs,_=environment
    monkeypatch.chdir(tmp_path)
    old=seed(SqliteInventoryStore(db),'192.0.2.1','OLD-SERIAL')
    from dataclasses import replace
    from datetime import datetime,timezone
    def replacement(*args,**kwargs):
        observed=replace(old,device_id='',serial_number='NEW-SERIAL',last_collection_attempt=datetime.now(timezone.utc),last_successful_collection=datetime.now(timezone.utc))
        return SqliteInventoryStore(db).reconcile(observed)[0]
    monkeypatch.setattr(backup.DeviceInventoryResolver,'resolve',replacement)
    service=Administration(db)
    actor=service.put_user(admin,'scoped-operator','operator',password='fixture-password')['user_id']
    service.put_group(admin,'old-device',[actor],[old.device_id])
    monkeypatch.setattr(backup,'connect_device',mac_lookup.connect_device)
    calls=[]
    monkeypatch.setattr(backup.ConfigurationService,'collect',lambda *args,**kwargs:calls.append(1) or 'hostname replacement')
    jobs.submit(actor,['192.0.2.1'],backup=True)
    result=jobs.run_next(CONFIG,authorize_actor=True)
    assert result['state']=='failed' and calls==[]
    assert result['outcomes'][0]['error_category']=='permission_denied'
