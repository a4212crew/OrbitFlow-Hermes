"""Exact policy-version compliance publication from explicit retained envelopes.

Only normalized finding fields and evidence hashes enter application SQLite.
Raw vendor snippets remain in the existing protected retained source. Independent
policy contents never overlay one another; failed/incomplete/stale assessments do
not replace the last successful assessment. History remains queryable.
"""
from dataclasses import asdict
from datetime import datetime
import hashlib
import json
import re
from uuid import uuid5, NAMESPACE_URL

from orbitflow.result_spool import ResultSpool
from .projection import timestamp

STATUSES = frozenset({'compliant','non_compliant','not_applicable','unable_to_assess'})
FIELDS = ('policy_id','rule_id','interface','status','configuration_health','missing_vlans','missing_objects','reason')


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode()).hexdigest()


def compliance_capture(context, policy, findings, observed_at, *, success=True):
    """Wrap authoritative engine findings without reparsing vendor evidence."""
    return dict(version=1,device_id=context.device_id,policy_id=policy.policy_id,
        policy_digest=digest(asdict(policy)),evidence_digest=digest(findings),observed_at=timestamp(observed_at),
        success=success,complete_for_scope=success,
        findings=[{key:finding.get(key) for key in FIELDS} for finding in findings])


class ComplianceProjection:
    def __init__(self, database):
        self.database = database

    def publish(self, run_id, position, item):
        if set(item) != {'version','device_id','policy_id','policy_digest','evidence_digest','observed_at','success','complete_for_scope','findings'} or item['version'] != 1:
            raise ValueError('Invalid compliance envelope')
        if type(position) is not int or position < 1 or type(item['success']) is not bool or type(item['complete_for_scope']) is not bool:
            raise ValueError('Invalid compliance outcome')
        if any(not isinstance(item[key],str) or not re.fullmatch('[0-9a-f]{64}',item[key]) for key in ('policy_digest','evidence_digest')):
            raise ValueError('Invalid compliance provenance')
        if not isinstance(item['policy_id'],str) or not re.fullmatch(r'[A-Za-z0-9_.:/-]{1,128}',item['policy_id']):
            raise ValueError('Invalid policy identity')
        generation = timestamp(datetime.fromisoformat(item['observed_at']))
        findings = item['findings']
        if not isinstance(findings,list) or len(findings)>100000:
            raise ValueError('Invalid findings')
        for finding in findings:
            if set(finding)!=set(FIELDS) or finding['policy_id']!=item['policy_id'] or finding['status'] not in STATUSES or finding['configuration_health'] not in {'healthy','wrong_configuration','unable_to_assess'}:
                raise ValueError('Invalid normalized compliance finding')
        with self.database.transaction() as c:
            prior = c.exec_driver_sql('SELECT disposition FROM compliance_assessments WHERE run_id=? AND position=? AND policy_digest=?', (run_id,position,item['policy_digest'])).first()
            if prior:
                return prior[0]
            device = c.exec_driver_sql('SELECT facts FROM devices WHERE device_id=?',(item['device_id'],)).first()
            facts = json.loads(device[0]) if device else {}
            if not facts.get('vendor','').strip() or not facts.get('serial_number','').strip():
                raise ValueError('Unverified compliance device')
            previous = c.exec_driver_sql("SELECT observed_at,run_id FROM compliance_assessments WHERE device_id=? AND policy_id=? AND policy_digest=? AND disposition='published' ORDER BY observed_at DESC,run_id DESC LIMIT 1",(item['device_id'],item['policy_id'],item['policy_digest'])).first()
            disposition = 'failed' if not item['success'] else 'incomplete' if not item['complete_for_scope'] else 'superseded' if previous and (generation,run_id)<=tuple(previous) else 'published'
            identity = str(uuid5(NAMESPACE_URL,json.dumps([run_id,position,item['policy_digest']])))
            c.exec_driver_sql('INSERT INTO compliance_assessments VALUES (?,?,?,?,?,?,?,?,?,?)',
                (identity,run_id,position,item['device_id'],item['policy_id'],item['policy_digest'],item['evidence_digest'],generation,disposition,json.dumps(findings)))
        return disposition

    def saved(self, device_id, policy_id, policy_digest):
        if not re.fullmatch('[0-9a-f]{64}',policy_digest):
            raise ValueError('Invalid policy digest')
        with self.database.engine.connect() as c:
            c.exec_driver_sql('BEGIN')
            params=(device_id,policy_id,policy_digest)
            latest=c.exec_driver_sql("SELECT * FROM compliance_assessments WHERE device_id=? AND policy_id=? AND policy_digest=? AND disposition='published' ORDER BY observed_at DESC,run_id DESC LIMIT 1",params).first()
            attempt=c.exec_driver_sql('SELECT observed_at,run_id,disposition FROM compliance_assessments WHERE device_id=? AND policy_id=? AND policy_digest=? ORDER BY observed_at DESC,run_id DESC LIMIT 1',params).first()
        return dict(data_available=latest is not None,policy_id=policy_id,policy_digest=policy_digest,
            assessment=self._public(latest) if latest else None,
            latest_attempt=dict(observed_at=attempt[0],source_run_id=attempt[1],status=attempt[2]) if attempt else None)

    @staticmethod
    def _public(row):
        item=dict(row._mapping)
        item['source_run_id']=item.pop('run_id')
        item['findings']=json.loads(item['findings'])
        return item

    def history(self, device_id, limit=100, offset=0):
        if type(limit) is not int or not 1<=limit<=100 or type(offset) is not int or offset<0:
            raise ValueError('Invalid assessment page')
        with self.database.engine.connect() as c:
            c.exec_driver_sql('BEGIN')
            total=c.exec_driver_sql('SELECT count(*) FROM compliance_assessments WHERE device_id=?',(device_id,)).scalar_one()
            rows=c.exec_driver_sql('SELECT * FROM compliance_assessments WHERE device_id=? ORDER BY observed_at DESC,run_id DESC,position LIMIT ? OFFSET ?',(device_id,limit,offset)).all()
        return dict(items=[self._public(row) for row in rows],total=total,limit=limit,offset=offset)


def replay_compliance_run(path, database, *, on_projection=None, authorize_projection=None):
    """Offline, idempotent publication; legacy source without envelopes is skipped."""
    spool=path if isinstance(path,ResultSpool) else ResultSpool(path)
    count=0
    with spool.indexed():
        if spool.manifest.get('task')!='vlan_compliance' or spool.manifest.get('collection_complete') is not True:
            raise ValueError('Complete compliance source required')
        for record in spool.records():
            item=record['payload'].get('capture')
            if item is None:continue
            if authorize_projection is not None:authorize_projection()
            findings=record['payload']['findings']
            if item['evidence_digest']!=digest(findings) or item['findings']!=[{key:finding.get(key) for key in FIELDS} for finding in findings]:
                raise ValueError('Compliance evidence digest mismatch')
            if any(f['device']['device_id']!=item['device_id'] or f['device']['management_ip']!=record['target'] for f in findings):
                raise ValueError('Compliance target mismatch')
            result=ComplianceProjection(database).publish(record['run_id'],record['input_position'],item)
            if on_projection is not None:on_projection(record['input_position'],'compliance',result)
            count+=1
    from orbitflow.run_catalog import projection_state
    projection_state(spool,'complete')
    return count
