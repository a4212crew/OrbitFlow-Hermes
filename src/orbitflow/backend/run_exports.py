"""Scoped offline report exports from registered read-only evidence.

No client path, raw database download, configuration output, or device execution.
A durable intent and digest precede publication; interrupted publication can be
reconciled explicitly using its export ID without executing collection again.
"""
from pathlib import Path
from uuid import uuid4
import hashlib
import os
import stat

MAX_EXPORT_BYTES = 256 * 1024 * 1024

from .authorization import AccessPolicy
from .runs import RunConflict,RunUnavailable,now
from .security import audit

PROTECTED_EXPORT_TASKS={'configuration_backup','configuration_execution','manual_configuration'}
EXPORT_TASKS={'inventory_refresh','interface_vlan_report','mac_table','vlan_compliance'}|PROTECTED_EXPORT_TASKS


class ExportService:
    def __init__(self,registry,root='outputs/reports/retained_runs'):
        self.registry=registry
        self.database=registry.database
        self.root=Path(root).absolute()

    def _authorize(self,connection,actor_id,run_id):
        run=connection.exec_driver_sql('SELECT * FROM retained_runs WHERE run_id=?',(run_id,)).first()
        actor=connection.exec_driver_sql('SELECT role,disabled FROM users WHERE user_id=?',(actor_id,)).first()
        if actor is None or actor[1] or actor[0] not in {'admin','operator'}:raise PermissionError('Export not permitted')
        if run is None:raise RunUnavailable('Run unavailable')
        item=run._mapping
        if actor[0]!='admin' and (not item['source_job_id'] or not AccessPolicy(self.database).job_allowed(actor_id,item['source_job_id'])):
            raise PermissionError('Export not permitted')
        if item['task'] not in EXPORT_TASKS or (item['protected'] and item['task'] not in PROTECTED_EXPORT_TASKS):raise RunConflict('Evidence is protected or unsupported')
        if item['task'] in PROTECTED_EXPORT_TASKS and actor[0]!='admin':raise PermissionError('Protected export requires administrator')
        return item

    def _path(self,path):
        path=Path(path).absolute()
        if path.parent!=self.root or path.resolve()!=path or self.root.resolve()!=self.root:
            raise RunUnavailable('Export unavailable')
        return path

    @staticmethod
    def _digest(file):
        digest=hashlib.sha256()
        size=0
        for block in iter(lambda:file.read(1024*1024),b''):
            size+=len(block)
            if size > MAX_EXPORT_BYTES:raise RunUnavailable('Export exceeds byte bound')
            digest.update(block)
        file.seek(0)
        return digest.hexdigest(),size

    def create(self,actor_id,run_id):
        export_id=str(uuid4())
        with self.database.engine.connect() as c:
            item=self._authorize(c,actor_id,run_id)
        if item['deleted_at'] or item['cleanup_operation_id']:raise RunConflict('Evidence cannot be exported')
        spool=self.registry._spool(item['path'],item['task'])
        self.root.mkdir(parents=True,exist_ok=True,mode=0o700)
        path=self._path(self.root/(export_id+'.xlsx'))
        stage=self._path(self.root/(export_id+'.pending.xlsx'))
        try:
            with spool.lease():
                spool.manifest=spool._load_manifest()
                if not spool.manifest['collection_complete'] or spool.manifest.get('cleanup_started'):raise RunConflict('Complete source required')
                with self.database.transaction() as c:
                    item=self._authorize(c,actor_id,run_id)
                    if item['deleted_at'] or item['cleanup_operation_id']:raise RunConflict('Evidence cannot be exported')
                    if item['source_job_id'] and c.exec_driver_sql("SELECT 1 FROM inventory_jobs WHERE job_id=? AND state IN ('queued','running')",(item['source_job_id'],)).first():raise RunConflict('Collection is active')
                    c.exec_driver_sql('INSERT INTO run_exports VALUES (?,?,?,?,?,?,?,?)',(export_id,run_id,actor_id,str(path),'started',None,None,now()))
                    c.exec_driver_sql('INSERT INTO run_dependencies VALUES (?,?)',(run_id,'export:'+export_id))
                    audit(c,actor_id,'run_export_requested',export_id)
                from orbitflow.run_catalog import catalog_scope
                with catalog_scope(self.database):
                    self._render(spool,stage)
                with stage.open('rb') as file:digest,size=self._digest(file)
                with self.database.transaction() as c:
                    self._authorize(c,actor_id,run_id)
                    c.exec_driver_sql("UPDATE run_exports SET state='prepared',digest=?,size_bytes=? WHERE export_id=?",(digest,size,export_id))
                    audit(c,actor_id,'run_export_prepared',export_id)
                with self.database.transaction() as c:
                    self._authorize(c,actor_id,run_id)
                    os.replace(stage,path)
                    self._complete(c,actor_id,export_id,run_id)
                return self.get(actor_id,export_id)
        except BlockingIOError:
            raise RunConflict('Evidence is busy') from None

    def _render(self,spool,path):
        if spool.manifest['task']=='configuration_backup':
            from orbitflow.configuration_backup import recover_failed_devices
            return recover_failed_devices(spool,path)
        if spool.manifest['task']=='configuration_execution':
            from orbitflow.configuration.execution import export_results
            return export_results(spool.path,path)
        if spool.manifest['task']=='manual_configuration':
            from orbitflow.configuration.manual import regenerate_report
            return regenerate_report(spool.path,path)
        if spool.manifest['task']=='inventory_refresh':
            from orbitflow.inventory_refresh import export_inventory_spool
            return export_inventory_spool(spool,path,cleanup=False)
        if spool.manifest['task']=='interface_vlan_report':
            from orbitflow.reporting import export_report_spool
            return export_report_spool(spool,path,cleanup=False)
        if spool.manifest['task']=='mac_table':
            from orbitflow.mac_lookup import export_mac_spool
            return export_mac_spool(spool,path)
        from orbitflow.compliance_report import export_compliance_spool
        return export_compliance_spool(spool,path,cleanup=False)

    def _complete(self,c,actor_id,export_id,run_id):
        c.exec_driver_sql("UPDATE run_exports SET state='ready' WHERE export_id=?",(export_id,))
        c.exec_driver_sql('DELETE FROM run_dependencies WHERE run_id=? AND dependency_id=?',(run_id,'export:'+export_id))
        audit(c,actor_id,'run_export_completed',export_id)

    def list(self,actor_id,run_id,limit=100,offset=0):
        if type(limit) is not int or not 1<=limit<=500 or type(offset) is not int or not 0<=offset<=2147483647:
            raise ValueError('Invalid export pagination')
        with self.database.engine.connect() as c:
            c.exec_driver_sql('BEGIN')
            self._authorize(c,actor_id,run_id)
            total=c.exec_driver_sql('SELECT count(*) FROM run_exports WHERE run_id=?',(run_id,)).scalar_one()
            rows=c.exec_driver_sql('SELECT export_id,run_id,state,digest,size_bytes,created_at FROM run_exports WHERE run_id=? ORDER BY created_at DESC,export_id LIMIT ? OFFSET ?',(run_id,limit,offset)).all()
        return {'items':[dict(row._mapping) for row in rows],'total':total,'limit':limit,'offset':offset}

    def get(self,actor_id,export_id):
        with self.database.engine.connect() as c:
            row=c.exec_driver_sql('SELECT * FROM run_exports WHERE export_id=?',(export_id,)).first()
            if row is None:raise RunUnavailable('Export unavailable')
            self._authorize(c,actor_id,row._mapping['run_id'])
            value=dict(row._mapping)
        value.pop('path');value.pop('actor_id')
        return value

    def _open(self,row):
        path=self._path(row['path'])
        fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
        file=os.fdopen(fd,'rb')
        try:
            info=os.fstat(file.fileno())
            if (not stat.S_ISREG(info.st_mode) or info.st_nlink!=1
                    or info.st_uid!=os.geteuid() or not 0<=info.st_size<=MAX_EXPORT_BYTES):
                raise RunUnavailable('Unsafe export file')
            if self._digest(file)!=(row['digest'],row['size_bytes']):raise RunUnavailable('Export integrity mismatch')
            after=os.fstat(file.fileno())
            current=path.stat(follow_symlinks=False)
            if ((info.st_dev,info.st_ino,info.st_size,info.st_mtime_ns,info.st_ctime_ns)
                    !=(after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns,after.st_ctime_ns)
                    or (current.st_dev,current.st_ino)!=(info.st_dev,info.st_ino)):
                raise RunUnavailable('Export changed during validation')
            return file
        except BaseException:
            file.close();raise

    def download(self,actor_id,export_id):
        file=None
        try:
            with self.database.transaction() as c:
                row=c.exec_driver_sql('SELECT * FROM run_exports WHERE export_id=?',(export_id,)).first()
                if row is None:raise RunUnavailable('Export unavailable')
                item=row._mapping
                self._authorize(c,actor_id,item['run_id'])
                if item['state']!='ready':raise RunConflict('Export publication incomplete')
                file=self._open(item)
                audit(c,actor_id,'run_export_downloaded',export_id)
            return file
        except BaseException:
            if file is not None:file.close()
            raise

    def recover(self,actor_id,export_id):
        """Reconcile a stopped exporter under the same source lease, never rerender."""
        with self.database.engine.connect() as c:
            row=c.exec_driver_sql('SELECT * FROM run_exports WHERE export_id=?',(export_id,)).first()
            if row is None:raise RunUnavailable('Export unavailable')
            item=dict(row._mapping)
            run=self._authorize(c,actor_id,item['run_id'])
        if item['state'] in {'ready','failed'}:return self.get(actor_id,export_id)
        spool=self.registry._spool(run['path'],run['task'])
        try:
            with spool.lease(),self.database.transaction() as c:
                self._authorize(c,actor_id,item['run_id'])
                # Re-read after the source lease; another recovery may have won.
                item=dict(c.exec_driver_sql('SELECT * FROM run_exports WHERE export_id=?',(export_id,)).one()._mapping)
                if item['state']=='prepared' and self._path(item['path']).is_file():
                    with self._open(item):pass
                    self._complete(c,actor_id,export_id,item['run_id'])
                elif item['state'] not in {'ready','failed'}:
                    c.exec_driver_sql("UPDATE run_exports SET state='failed' WHERE export_id=?",(export_id,))
                    c.exec_driver_sql('DELETE FROM run_dependencies WHERE run_id=? AND dependency_id=?',(item['run_id'],'export:'+export_id))
                    audit(c,actor_id,'run_export_interrupted',export_id,'failed')
        except BlockingIOError:raise RunConflict('Export source is busy') from None
        return self.get(actor_id,export_id)
