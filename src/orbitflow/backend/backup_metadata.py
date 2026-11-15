"""Verified-device capture metadata and audited descriptor-safe downloads."""
import hashlib
import os
from pathlib import Path
import re
import stat
from uuid import uuid5,NAMESPACE_URL
from datetime import datetime
import json
from .projection import timestamp
from .authorization import Administration
from .security import audit
from .runs import RunUnavailable,RunConflict
from orbitflow.result_spool import ResultSpool


def file_digest(file):
    value=hashlib.sha256();size=0
    for block in iter(lambda:file.read(1024*1024),b''):
        value.update(block);size+=len(block)
    return value.hexdigest(),size


def backup_capture(context,path,observed_at):
    path=Path(path).absolute()
    with path.open('rb') as file:sha256,size=file_digest(file)
    return dict(version=1,device_id=context.device_id,management_ip=context.management_ip,observed_at=timestamp(observed_at),
                path=str(path),sha256=sha256,size_bytes=size)


def backup_attempt(context,observed_at,*,success,stage):
    return dict(version=1,device_id=context.device_id,management_ip=context.management_ip,
                observed_at=timestamp(observed_at),success=success,stage=stage)


class BackupMetadata:
    def __init__(self,database,root='outputs/backups/configuration'):
        self.database,self.root=database,Path(root).absolute()

    def _open(self,item):
        path=Path(item['path'])
        if not path.is_absolute() or self.root.resolve()!=self.root or path.resolve()!=path or not path.is_relative_to(self.root) or path==self.root:
            raise RunUnavailable('Backup reference unavailable')
        file=os.fdopen(os.open(path,os.O_RDONLY|getattr(os,'O_NOFOLLOW',0)|getattr(os,'O_NONBLOCK',0)),'rb')
        try:
            metadata=os.fstat(file.fileno())
            if not stat.S_ISREG(metadata.st_mode) or metadata.st_nlink!=1 or metadata.st_size!=item['size_bytes']:
                raise RunUnavailable('Backup integrity unavailable')
            sha256,size=file_digest(file)
            if sha256!=item['sha256'] or size!=item['size_bytes']:
                raise RunUnavailable('Backup integrity unavailable')
            file.seek(0)
            return file
        except BaseException:
            file.close();raise

    def publish(self,run_id,position,item,*,attempt=None):
        if type(position) is not int or position<1:raise ValueError('Invalid backup position')
        if item is not None:
            if set(item)!={'version','device_id','management_ip','observed_at','path','sha256','size_bytes'} or item['version']!=1:
                raise ValueError('Invalid backup envelope')
            if type(item['size_bytes']) is not int or item['size_bytes']<0 or not re.fullmatch('[0-9a-f]{64}',item['sha256']):
                raise ValueError('Invalid backup metadata')
            if attempt is None:attempt={key:item[key] for key in ('version','device_id','management_ip','observed_at')}|dict(success=True,stage='complete')
        if not isinstance(attempt,dict) or set(attempt)!={'version','device_id','management_ip','observed_at','success','stage'} or attempt['version']!=1 or type(attempt['success']) is not bool:
            raise ValueError('Invalid backup attempt')
        if attempt['stage'] not in {'complete','input','connect','inventory','capture','disconnect','write','worker','authorization'}:
            raise ValueError('Invalid backup stage')
        if attempt['success']!=(item is not None):raise ValueError('Backup outcome mismatch')
        if item and any(item[key]!=attempt[key] for key in ('device_id','management_ip','observed_at')):raise ValueError('Backup attempt association mismatch')
        observed=timestamp(datetime.fromisoformat(attempt['observed_at']))
        binding=(attempt['device_id'],observed,'success' if item else 'failed',attempt['stage'])
        identity=str(uuid5(NAMESPACE_URL,json.dumps([run_id,position,'backup'])))
        with self.database.transaction() as c:
            receipt=c.exec_driver_sql('SELECT device_id,observed_at,status,stage FROM configuration_backup_attempts WHERE run_id=? AND position=?',(run_id,position)).first()
            if receipt:
                if tuple(receipt)!=binding:raise ValueError('Backup receipt conflict')
                return 'published' if item else 'failed'
            device=c.exec_driver_sql('SELECT facts FROM devices WHERE device_id=?',(attempt['device_id'],)).first()
            facts=json.loads(device[0]) if device else {}
            if not facts.get('vendor','').strip() or not facts.get('serial_number','').strip():raise ValueError('Unverified backup device')
            if item:
                with self._open(item):pass
                previous=c.exec_driver_sql('SELECT backup_id FROM configuration_backups WHERE run_id=? AND position=?',(run_id,position)).first()
                if previous is None:
                    c.exec_driver_sql('INSERT INTO configuration_backups VALUES (?,?,?,?,?,?,?,?)',(identity,run_id,position,item['device_id'],observed,item['path'],item['sha256'],item['size_bytes']))
            c.exec_driver_sql('INSERT INTO configuration_backup_attempts VALUES (?,?,?,?,?,?)',(run_id,position,*binding))
            audit(c,'projection','backup_attempt_recorded',identity,'success' if item else 'failed')
        return 'published' if item else 'failed'

    def attempts(self,device_id,limit=100,offset=0):
        if type(limit) is not int or not 1<=limit<=100 or type(offset) is not int or offset<0:raise ValueError('Invalid attempt page')
        with self.database.engine.connect() as c:
            c.exec_driver_sql('BEGIN')
            total=c.exec_driver_sql('SELECT count(*) FROM configuration_backup_attempts WHERE device_id=?',(device_id,)).scalar_one()
            rows=c.exec_driver_sql('SELECT run_id AS source_run_id,position,device_id,observed_at,status,stage FROM configuration_backup_attempts WHERE device_id=? ORDER BY observed_at DESC,run_id DESC,position DESC LIMIT ? OFFSET ?',(device_id,limit,offset)).all()
        return dict(items=[dict(row._mapping) for row in rows],total=total,limit=limit,offset=offset)

    def saved(self,device_id,limit=100,offset=0):
        if type(limit) is not int or not 1<=limit<=100 or type(offset) is not int or offset<0:raise ValueError('Invalid backup page')
        with self.database.engine.connect() as c:
            c.exec_driver_sql('BEGIN')
            total=c.exec_driver_sql('SELECT count(*) FROM configuration_backups WHERE device_id=?',(device_id,)).scalar_one()
            rows=c.exec_driver_sql('SELECT backup_id,run_id AS source_run_id,position,device_id,observed_at,sha256,size_bytes FROM configuration_backups WHERE device_id=? ORDER BY observed_at DESC,backup_id LIMIT ? OFFSET ?',(device_id,limit,offset)).all()
            latest=c.exec_driver_sql('SELECT run_id AS source_run_id,position,device_id,observed_at,status,stage FROM configuration_backup_attempts WHERE device_id=? ORDER BY observed_at DESC,run_id DESC,position DESC LIMIT 1',(device_id,)).first()
        return dict(items=[dict(row._mapping) for row in rows],total=total,limit=limit,offset=offset,latest_attempt=dict(latest._mapping) if latest else None)

    def download(self,actor,identity):
        # Raw configuration is a separately protected admin capability. Keep the
        # descriptor owned here until the mandatory audit transaction commits.
        file=None
        try:
            with self.database.transaction() as c:
                Administration._admin(c,actor)
                row=c.exec_driver_sql('SELECT * FROM configuration_backups WHERE backup_id=?',(identity,)).first()
                if row is None:raise RunUnavailable('Backup unavailable')
                item=dict(row._mapping)
                try:file=self._open(item)
                except OSError:raise RunUnavailable('Backup unavailable') from None
                audit(c,actor,'configuration_backup_downloaded',identity)
            return file,item['size_bytes']
        except BaseException:
            if file is not None:file.close()
            raise


def replay_backup_run(path,database,*,root='outputs/backups/configuration',on_projection=None,authorize_projection=None):
    spool=path if isinstance(path,ResultSpool) else ResultSpool(path)
    count=0
    with spool.indexed():
        if spool.manifest.get('task')!='configuration_backup' or spool.manifest.get('collection_complete') is not True:raise ValueError('Complete backup source required')
        for record in spool.records():
            item=record['payload'].get('capture')
            attempt=record['payload'].get('attempt')
            if item is None and attempt is None:continue
            if (item or attempt).get('management_ip')!=record['target']:raise ValueError('Backup target association mismatch')
            if authorize_projection is not None:authorize_projection()
            result=BackupMetadata(database,root).publish(record['run_id'],record['input_position'],item,attempt=attempt)
            if on_projection is not None:on_projection(record['input_position'],'backup',result)
            count+=1
    from orbitflow.run_catalog import projection_state
    projection_state(spool,'complete')
    return count
