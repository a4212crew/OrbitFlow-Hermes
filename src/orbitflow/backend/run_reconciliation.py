"""Explicit bounded history discovery/adoption; no observation backfill or device work."""
import hashlib
import json
import os
from pathlib import Path
from .authorization import Administration
from .security import audit
from .runs import RunConflict,RunUnavailable


class RunReconciliation:
    def __init__(self,registry):
        self.registry,self.database=registry,registry.database

    def _scan(self,actor):
        with self.database.engine.connect() as c:Administration._admin(c,actor)
        candidates=[];visited=0;truncated=False
        for root in self.registry.roots:
            if root.resolve()!=root:raise RunUnavailable('Linked discovery root')
            if not root.exists():continue
            pending=[root]
            while pending:
                path=pending.pop();visited+=1
                if visited>10000 or len(candidates)>=500:
                    truncated=True;break
                children=[]
                try:
                    with os.scandir(path) as entries:
                        for entry in entries:
                            visited+=1
                            if visited>10000:
                                truncated=True;break
                            if entry.is_dir(follow_symlinks=False):children.append(Path(entry.path))
                except OSError:continue
                if truncated:break
                pending.extend(sorted(children,reverse=True))
                try:
                    manifest=path/'manifest.json'
                    if not manifest.is_file() or manifest.is_symlink() or manifest.stat().st_size>65536:continue
                    spool=self.registry._spool(path)
                    with spool.lease():
                        fingerprint=hashlib.sha256(manifest.read_bytes()).hexdigest()
                        source=spool.manifest['run_id']
                        if not isinstance(source,str) or not source or len(source)>256:continue
                        identity=hashlib.sha256(json.dumps([str(path),source,fingerprint]).encode()).hexdigest()
                        with self.database.engine.connect() as c:
                            previous=c.exec_driver_sql('SELECT run_id,source_run_id,deleted_at FROM retained_runs WHERE path=?',(str(path),)).first()
                        public=dict(candidate_id=identity,source_run_id=source,task=spool.manifest['task'],
                            collection_complete=spool.manifest['collection_complete'],fingerprint=fingerprint,
                            registered_run_id=previous[0] if previous and previous[1]==source and previous[2] is None else None)
                        candidates.append((public,path))
                except (RunUnavailable,OSError,ValueError):continue
            if truncated:break
        with self.database.engine.connect() as c:Administration._admin(c,actor)
        return candidates,truncated

    def discover(self,actor):
        with self.database.transaction() as c:
            Administration._admin(c,actor);audit(c,actor,'run_discovery_requested','trusted_roots')
        values,truncated=self._scan(actor)
        return dict(items=[public for public,_ in values],truncated=truncated)

    def adopt(self,actor,candidate_id,fingerprint):
        candidates,_=self._scan(actor)
        found=next(((item,path) for item,path in candidates if item['candidate_id']==candidate_id),None)
        if found is None:raise RunUnavailable('Discovery candidate unavailable; rescan')
        candidate,path=found
        if candidate['fingerprint']!=fingerprint:raise RunConflict('Discovery fingerprint changed')
        spool=self.registry._spool(path,candidate['task'])
        with spool.lease(),self.database.transaction() as c:
            Administration._admin(c,actor)
            if hashlib.sha256((path/'manifest.json').read_bytes()).hexdigest()!=fingerprint:raise RunConflict('Source changed after discovery')
            if spool.manifest['run_id']!=candidate['source_run_id']:raise RunConflict('Source identity changed')
            prior=c.exec_driver_sql('SELECT run_id,source_run_id,deleted_at FROM retained_runs WHERE path=?',(str(path),)).first()
            if prior:
                if prior[1]!=candidate['source_run_id'] or prior[2] is not None:raise RunConflict('Historical source binding conflict')
                identity=prior[0]
            else:
                audit(c,actor,'historical_run_adoption_requested',candidate_id)
                identity=self.registry.register_cli(c,spool)
                audit(c,actor,'historical_run_adopted',identity)
        return self.registry.get_for(actor,identity)
