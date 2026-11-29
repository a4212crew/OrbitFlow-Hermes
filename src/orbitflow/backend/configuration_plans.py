"""Protected plan persistence and optimistic review, reusing the existing planner.

These records express planning/review intent, never signed execution authority.
All paths are generated locally. No transport or configuration executor is called.
"""
import json
import hashlib
from pathlib import Path
from uuid import uuid4

from orbitflow.configuration.v2.planning import BulkPlan,load,save,evaluate_decisions,DECISIONS
from orbitflow.configuration.plans import PlanError
from orbitflow.indexed_json import close_json_resources
from .authorization import Administration
from .runs import RunConflict,RunUnavailable,now
from .security import audit


class ConfigurationPlans:
    def __init__(self,database,root='outputs/runs/configuration_api'):
        self.database=database
        self.root=Path(root).absolute()

    def _path(self,path):
        path=Path(path).absolute()
        if path.resolve()!=path or path.parent.parent!=self.root or path.name!='plan.json':
            raise RunUnavailable('Protected plan unavailable')
        return path

    def _row(self,c,actor_id,plan_id):
        Administration._admin(c,actor_id)
        row=c.exec_driver_sql('SELECT * FROM configuration_plans WHERE plan_id=?',(plan_id,)).first()
        if row is None:raise RunUnavailable('Plan unavailable')
        return row._mapping

    def create(self,actor_id,content,source_run_id=None):
        if not isinstance(content,str) or len(content.encode('utf-8'))>8*1024*1024:raise ValueError('Plan limit exceeded')
        with self.database.engine.connect() as c:Administration._admin(c,actor_id)
        original=BulkPlan(content)
        try:
            original.revalidate()
            plan_id=str(uuid4())
            path=self._path(self.root/plan_id/'plan.json')
            with self.database.transaction() as c:
                Administration._admin(c,actor_id)
                if source_run_id is not None:
                    source=c.exec_driver_sql('SELECT task,deleted_at,cleanup_operation_id FROM retained_runs WHERE run_id=?',(source_run_id,)).first()
                    if source is None or source[0]!='configuration_observation_v2' or source[1] or source[2]:
                        raise RunConflict('Source evidence unavailable or selected for cleanup')
                    c.exec_driver_sql('INSERT INTO run_dependencies VALUES (?,?)',(source_run_id,'plan:'+plan_id))
                audit(c,actor_id,'configuration_plan_created',plan_id)
                # Immutable protected artifact may survive a failed DB commit;
                # without the committed registry entry it cannot be served.
                path.parent.mkdir(parents=True,mode=0o700)
                save(original,path)
                path.chmod(0o600)
                c.exec_driver_sql('INSERT INTO configuration_plans VALUES (?,?,?,?,?,?,?)',
                    (plan_id,actor_id,original.digest,str(path),source_run_id,0,now()))
            return self.get(actor_id,plan_id)
        finally:close_json_resources(original.view())

    def get(self,actor_id,plan_id,*,include_content=False):
        with self.database.engine.connect() as c:
            c.exec_driver_sql('BEGIN')
            row=dict(self._row(c,actor_id,plan_id))
            review=c.exec_driver_sql('SELECT decisions,digest,created_at FROM configuration_reviews WHERE plan_id=? AND version=?',(plan_id,row['version'])).first()
        original=load(self._path(row.pop('path')))
        try:
            if original.digest!=row['digest']:raise RunUnavailable('Plan integrity mismatch')
            row.update(execution_authorized=False,review=None if review is None else dict(decisions=json.loads(review[0]),digest=review[1],created_at=review[2]))
            if include_content:row['content']=original.content
            return row
        finally:close_json_resources(original.view())

    def review(self,actor_id,plan_id,expected_digest,expected_version,decisions):
        if type(expected_version) is not int or expected_version<0 or type(decisions) is not dict or len(decisions)>5000:
            raise ValueError('Invalid review')
        if any(not isinstance(k,str) or not isinstance(v,str) or v not in DECISIONS for k,v in decisions.items()):raise ValueError('Invalid decisions')
        with self.database.engine.connect() as c:
            c.exec_driver_sql('BEGIN')
            row=dict(self._row(c,actor_id,plan_id))
            previous=c.exec_driver_sql('SELECT decisions FROM configuration_reviews WHERE plan_id=? AND version=?',(plan_id,row['version'])).scalar_one_or_none()
        decisions={**(json.loads(previous) if previous else {}),**decisions}
        if row['digest']!=expected_digest or row['version']!=expected_version:raise RunConflict('Plan review conflict')
        original=load(self._path(row['path']))
        evaluation=None
        try:
            evaluation=evaluate_decisions(original,decisions,expected_digest=expected_digest)
            # Preserve only validated decision IDs/values, not renderer evidence
            # or commands, in application SQLite.
            intent=evaluation.view()['decisions']
            with self.database.transaction() as c:
                current=self._row(c,actor_id,plan_id)
                if current['version']!=expected_version or current['digest']!=expected_digest:raise RunConflict('Plan review conflict')
                version=expected_version+1
                c.exec_driver_sql('INSERT INTO configuration_reviews VALUES (?,?,?,?,?,?)',(plan_id,version,actor_id,json.dumps(intent,sort_keys=True),hashlib.sha256(evaluation.content.encode()).hexdigest(),now()))
                c.exec_driver_sql('UPDATE configuration_plans SET version=? WHERE plan_id=?',(version,plan_id))
                audit(c,actor_id,'configuration_plan_reviewed',plan_id)
            return self.get(actor_id,plan_id)
        finally:
            if evaluation is not None:close_json_resources(evaluation.view())
            close_json_resources(original.view())
