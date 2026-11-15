"""Producer-declared ownership; clients select opaque IDs, never filesystem paths."""
import os
import re
from pathlib import Path
import stat
from uuid import uuid5,NAMESPACE_URL
from .authorization import Administration
from .security import audit
from .runs import RunConflict,RunUnavailable
from .backup_metadata import file_digest
from .protected_files import snapshot

MAX_BYTES=128*1024*1024
MAX_TOTAL_BYTES=256*1024*1024
MAX_ENTRIES=10000


def register_root(database,spool,kind,path):
    """Internal producer hook, before networking; no HTTP root-registration API."""
    path=Path(path).absolute()
    task=spool.manifest['task']
    if path.resolve()!=path:raise RunUnavailable('Linked artifact root')
    valid=(task=='configuration_backup' and kind=='backups' and (path==spool.path.parent.parent or re.fullmatch(r'[0-9]{8}T[0-9]{6}_[0-9]{6}Z_[0-9a-f]{32}',path.name) is not None))
    valid|=(task=='manual_configuration' and kind in {'backups','manual_reports'} and path.name==spool.path.name)
    valid|=(task=='configuration_execution' and kind=='backups' and (path==spool.path/'backups' or path.name==spool.path.name))
    if not valid:raise RunConflict('Artifact ownership mismatch')
    with database.transaction() as c:
        row=c.exec_driver_sql('SELECT run_id,protected FROM retained_runs WHERE path=?',(str(spool.path),)).first()
        if row is None or not row[1]:raise RunUnavailable('Protected source registration required')
        previous=c.exec_driver_sql('SELECT run_id,kind FROM protected_artifact_roots WHERE path=?',(str(path),)).first()
        if previous and tuple(previous)!=(row[0],kind):raise RunConflict('Artifact root already owned')
        bound=c.exec_driver_sql('SELECT path FROM protected_artifact_roots WHERE run_id=? AND kind=?',(row[0],kind)).first()
        if bound and bound[0]!=str(path):raise RunConflict('Artifact owner cannot be rebound')
        if not bound:
            c.exec_driver_sql('INSERT INTO protected_artifact_roots VALUES (?,?,?)',(row[0],kind,str(path)))
            audit(c,'producer','protected_artifact_root_registered',row[0])


class ProtectedArtifacts:
    def __init__(self,registry):
        self.registry,self.database=registry,registry.database

    def _source(self,c,actor,identity):
        Administration._admin(c,actor)
        row=c.exec_driver_sql('SELECT * FROM retained_runs WHERE run_id=?',(identity,)).first()
        if row is None or not row._mapping['protected'] or row._mapping['deleted_at']:raise RunUnavailable('Protected source unavailable')
        return dict(row._mapping)

    @staticmethod
    def _open(root,name,*,expected=None):
        root=Path(root)
        if Path(name).name!=name or name in {'','.','..'} or root.resolve()!=root:raise RunUnavailable('Artifact unavailable')
        path=root/name
        if path.resolve()!=path:raise RunUnavailable('Linked artifact')
        file,_,_=snapshot(path,limit=MAX_BYTES,expected=expected)
        return file

    def _stopped(self,c,actor,identity):
        source=self._source(c,actor,identity)
        for table in ('configuration_operations','manual_operations','configuration_observation_jobs'):
            if c.exec_driver_sql(f"SELECT 1 FROM {table} WHERE run_path=? AND state='running'",(source['path'],)).first():raise RunConflict('Artifact owner still running')
        if source['source_job_id'] and c.exec_driver_sql("SELECT 1 FROM inventory_jobs WHERE job_id=? AND state IN ('queued','running')",(source['source_job_id'],)).first():raise RunConflict('Artifact owner still running')
        return source

    @staticmethod
    def _roots(c,identity):
        return [tuple(row) for row in c.exec_driver_sql('SELECT kind,path FROM protected_artifact_roots WHERE run_id=? ORDER BY kind',(identity,))]

    def reconcile(self,actor,identity):
        with self.database.engine.connect() as c:source=self._source(c,actor,identity)
        spool=self.registry._spool(source['path'],source['task'])
        with spool.lease():
            with self.database.transaction() as c:
                self._stopped(c,actor,identity)
                roots=self._roots(c,identity)
                audit(c,actor,'protected_artifact_reconciliation_requested',identity)
            count=0;total=0;values=[]
            # Source lease, bounded entries/bytes; no application write lock during I/O.
            for kind,root in roots:
                root=Path(root)
                if root.resolve()!=root:raise RunUnavailable('Linked artifact root')
                if not root.exists():continue
                with os.scandir(root) as entries:
                    for entry in entries:
                        count+=1
                        if count>MAX_ENTRIES:raise RunConflict('Artifact inventory exceeds bound')
                        if Path(entry.name).suffix not in {'.txt','.xlsx'}:continue
                        if total+entry.stat(follow_symlinks=False).st_size>MAX_TOTAL_BYTES:raise RunConflict('Artifact snapshot exceeds byte bound')
                        with self._open(root,entry.name) as file:sha256,size=file_digest(file)
                        total+=size
                        if total>MAX_TOTAL_BYTES:raise RunConflict('Artifact snapshot exceeds byte bound')
                        artifact=str(uuid5(NAMESPACE_URL,identity+':'+kind+':'+entry.name))
                        values.append((artifact,identity,kind,entry.name,sha256,size))
            with self.database.transaction() as c:
                self._stopped(c,actor,identity)
                if self._roots(c,identity)!=roots:raise RunConflict('Artifact ownership changed')
                c.exec_driver_sql('UPDATE protected_artifacts SET available=0 WHERE run_id=?',(identity,))
                for value in values:
                    c.exec_driver_sql('INSERT INTO protected_artifacts VALUES (?,?,?,?,?,?,1) ON CONFLICT(artifact_id) DO UPDATE SET sha256=excluded.sha256,size_bytes=excluded.size_bytes,available=1',value)
                audit(c,actor,'protected_artifacts_reconciled',identity)
        return self.list(actor,identity)

    def list(self,actor,identity,limit=100,offset=0):
        if type(limit) is not int or not 1<=limit<=100 or type(offset) is not int or offset<0:raise ValueError('Invalid artifact page')
        with self.database.engine.connect() as c:
            c.exec_driver_sql('BEGIN');self._source(c,actor,identity)
            total=c.exec_driver_sql('SELECT count(*) FROM protected_artifacts WHERE run_id=?',(identity,)).scalar_one()
            rows=c.exec_driver_sql('SELECT artifact_id,run_id,kind,sha256,size_bytes,available FROM protected_artifacts WHERE run_id=? ORDER BY artifact_id LIMIT ? OFFSET ?',(identity,limit,offset)).all()
        return dict(items=[dict(row._mapping)|dict(available=bool(row._mapping['available'])) for row in rows],total=total,limit=limit,offset=offset)

    def download(self,actor,identity):
        file=None
        query='SELECT a.*,r.path FROM protected_artifacts a JOIN protected_artifact_roots r USING(run_id,kind) WHERE artifact_id=?'
        try:
            with self.database.engine.connect() as c:
                c.exec_driver_sql('BEGIN')
                Administration._admin(c,actor)
                row=c.exec_driver_sql(query,(identity,)).first()
                if row is None or not row._mapping['available']:raise RunUnavailable('Artifact unavailable')
                item=dict(row._mapping);self._source(c,actor,item['run_id'])
            file=self._open(item['path'],item['name'],expected=(item['sha256'],item['size_bytes']))
            size=item['size_bytes']
            with self.database.transaction() as c:
                self._source(c,actor,item['run_id'])
                current=c.exec_driver_sql(query,(identity,)).first()
                if current is None or dict(current._mapping)!=item:raise RunUnavailable('Artifact changed during validation')
                audit(c,actor,'protected_artifact_downloaded',identity)
            return file,size
        except BaseException:
            if file is not None:file.close()
            raise
