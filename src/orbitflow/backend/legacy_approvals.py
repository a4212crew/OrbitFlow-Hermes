"""Offline v1 HTTP adapter retaining original signed authority and fixed dry-run."""
from datetime import datetime
from pathlib import Path
from uuid import UUID,uuid4

from orbitflow.configuration import ApprovalStore,ChangePlan,create_plan,save_plan,load_plan
from orbitflow.inventory import SqliteInventoryStore
from orbitflow.result_spool import _lease
from .authorization import Administration
from .security import audit
from .runs import now,RunConflict,RunUnavailable


class LegacyApprovals:
    def __init__(self,database,root='outputs/runs/legacy_configuration_api',authority='data/configuration'):
        self.database,self.root,self.authority=database,Path(root).absolute(),Path(authority).absolute()

    def _path(self,path):
        path=Path(path).absolute()
        if path.resolve()!=path or path.parent.parent!=self.root or path.name!='plan.json':raise RunUnavailable('Legacy plan unavailable')
        return path

    def _row(self,c,actor,identity):
        Administration._admin(c,actor)
        row=c.exec_driver_sql('SELECT * FROM legacy_configuration_plans WHERE plan_id=?',(identity,)).first()
        if row is None:raise RunUnavailable('Legacy plan unavailable')
        return dict(row._mapping)

    def create(self,actor,request):
        with self.database.engine.connect() as c:Administration._admin(c,actor)
        plan=create_plan(request,SqliteInventoryStore(self.database).contexts())
        identity=str(uuid4());path=self._path(self.root/identity/'plan.json')
        with self.database.transaction() as c:
            Administration._admin(c,actor)
            audit(c,actor,'legacy_plan_created',identity)
            path.parent.mkdir(parents=True,mode=0o700)
            save_plan(plan,path);path.chmod(0o600)
            c.exec_driver_sql('INSERT INTO legacy_configuration_plans VALUES (?,?,?,?,?)',(identity,actor,plan.digest,str(path),now()))
        return self.get(actor,identity)

    def _plan(self,actor,identity):
        with self.database.engine.connect() as c:item=self._row(c,actor,identity)
        plan=load_plan(self._path(item['path']))
        if plan.digest!=item['digest']:raise RunConflict('Legacy plan digest changed')
        return item,plan

    def get(self,actor,identity):
        item,plan=self._plan(actor,identity)
        return dict(plan_id=identity,actor_id=item['actor_id'],digest=plan.digest,created_at=item['created_at'],plan=plan.to_dict(),execution_authorized=False)

    def _store(self):
        if self.authority.resolve()!=self.authority:raise RunUnavailable('Linked authority path')
        for name in ('approval.key','approvals.sqlite3','.gitignore'):
            path=self.authority/name
            if path.resolve()!=path:raise RunUnavailable('Linked authority state')
        return ApprovalStore(self.authority)

    def _existing(self):
        store=self._store()
        if not all((self.authority/name).is_file() for name in ('approval.key','approvals.sqlite3')):raise RunUnavailable('Existing signed authority required')
        return store

    def history(self,actor,identity,limit=100,offset=0):
        _,plan=self._plan(actor,identity)
        if type(limit) is not int or not 1<=limit<=100 or type(offset) is not int or offset<0:raise ValueError('Invalid approval page')
        records=self._existing().history(plan)
        # Signing-chain links are local authority metadata, not public credentials.
        return dict(plan_id=identity,digest=plan.digest,items=[{k:v for k,v in row.items() if k!='previous'} for row in records[offset:offset+limit]],total=len(records),limit=limit,offset=offset)

    def verify(self,actor,identity):
        _,plan=self._plan(actor,identity)
        record=self._existing().verify(plan)
        return dict(plan_id=identity,digest=plan.digest,status='approved',actor=record['actor'],expires_at=record['expires_at'],execution_authorized=False)

    def decide(self,actor,identity,operation_id,digest,decision,expires_at=None):
        if str(UUID(operation_id))!=operation_id:raise ValueError('Invalid operation identity')
        if decision not in {'approved','rejected','expired'}:raise ValueError('Invalid decision')
        expiry=datetime.fromisoformat(expires_at) if expires_at is not None else None
        if decision=='approved':
            if expiry is None or expiry.tzinfo is None or expiry.utcoffset() is None:raise ValueError('Aware expiry required')
            from orbitflow.configuration.approvals import timestamp
            expires_at=timestamp(expiry)
        elif expires_at is not None:raise ValueError('Expiry only applies to approval')
        item,plan=self._plan(actor,identity)
        if digest!=plan.digest:raise RunConflict('Explicit reviewed digest required')
        fresh=False
        with self.database.transaction() as c:
            self._row(c,actor,identity)
            previous=c.exec_driver_sql('SELECT plan_id,actor_id,digest,decision,expires_at FROM legacy_approval_operations WHERE operation_id=?',(operation_id,)).first()
            binding=(identity,actor,digest,decision,expires_at)
            if previous and tuple(previous)!=binding:raise RunConflict('Approval operation binding conflict')
            if previous is None:
                c.exec_driver_sql('INSERT INTO legacy_approval_operations VALUES (?,?,?,?,?,?,?,?)',(operation_id,*binding,'pending',now()))
                audit(c,actor,'legacy_approval_requested',operation_id)
                fresh=True
        lease=self.database.path.parent/'legacy_approval_leases'/operation_id
        if lease.resolve()!=lease:raise RunUnavailable('Linked approval lease')
        lease.mkdir(parents=True,exist_ok=True,mode=0o700)
        with _lease(lease),self.database.transaction() as c:
            self._row(c,actor,identity)
            store=self._store()
            if not (self.authority/'approvals.sqlite3').exists():
                count=c.exec_driver_sql('SELECT count(*) FROM legacy_approval_operations').scalar_one()
                # Missing historical state cannot silently become a new authority.
                if not fresh or count!=1 or (self.authority/'approval.key').exists():raise RunUnavailable('Authority reconciliation required')
                self.authority.mkdir(parents=True,exist_ok=True,mode=0o700)
                self.authority.chmod(0o700)
                store.initialize()
            records=self._existing().history(plan)
            matching=[record for record in records if record.get('operation_id')==operation_id]
            signed_actor=actor
            if matching:
                record=matching[-1]
                if (record['digest'],record['status'],record['actor'],record['expires_at'])!=(digest,decision,signed_actor,expires_at):raise RunConflict('Signed operation conflict')
            else:
                state=c.exec_driver_sql('SELECT state FROM legacy_approval_operations WHERE operation_id=?',(operation_id,)).scalar_one()
                if state=='completed':raise RunUnavailable('Signed approval history missing')
                record=store.decide(plan,decision,signed_actor,expires_at=expiry,operation_id=operation_id)
            state=c.exec_driver_sql('SELECT state FROM legacy_approval_operations WHERE operation_id=?',(operation_id,)).scalar_one()
            if state!='completed':
                audit(c,actor,'legacy_approval_completed',operation_id)
                c.exec_driver_sql("UPDATE legacy_approval_operations SET state='completed' WHERE operation_id=?",(operation_id,))
        return dict(operation_id=operation_id,plan_id=identity,digest=digest,state='completed',decision=decision,expires_at=record['expires_at'])
