"""Atomic publication of explicit, complete-for-scope normalized captures.

This service never infers collection success from report success and never parses
vendor output. Callers must supply durable run provenance and verified device ID.
Explicit retained envelopes connect collection producers and offline replay.
"""
import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone

from orbitflow.models import InterfaceRecord, InterfaceVlanObservation, VlanObject
from .observation_models import MacGroup,VlanMacGroup
from .mac_scopes import parse_vlan_scope
from orbitflow.capabilities.mac import normalize_mac

TYPES = {'interfaces': InterfaceRecord, 'forwarding': InterfaceVlanObservation, 'vlan_objects': VlanObject, 'mac':MacGroup,'mac_vlan':VlanMacGroup}


def identity(capability, item):
    if capability == 'mac_vlan':
        return json.dumps([item['vlan'],item['mac']],separators=(',',':'))
    if capability == 'mac':
        return item['mac']
    if capability == 'interfaces':
        return item['port_name']
    if capability == 'forwarding':
        return item['interface_name']
    # Structured identity avoids collisions between a named domain and VLAN.
    return json.dumps([item['object_type'], item['object_id']], separators=(',', ':'))


def timestamp(value):
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError('Capture time must be timezone aware')
    return value.astimezone(timezone.utc).isoformat(timespec='microseconds')


@dataclass(frozen=True)
class Capture:
    """A capability outcome; scope None covers the complete capability.

    A string scope is the exact identity returned by ``identity``. Empty successful
    complete captures are authoritative deletions for that scope only.
    """
    run_id: str
    device_id: str
    capability: str
    observed_at: datetime
    records: tuple = ()
    scope: str | None = None
    success: bool = True
    complete_for_scope: bool = True
    metadata: dict | None = None


class ProjectionService:
    def __init__(self, database):
        self.database = database

    def publish(self, capture):
        if capture.capability not in TYPES or not capture.run_id or not capture.device_id:
            raise ValueError('Unsupported capture')
        generation = timestamp(capture.observed_at)
        if capture.capability in {'mac','mac_vlan'}:
            if capture.capability == 'mac_vlan':
                selected_vlan,selected_mac=parse_vlan_scope(capture.scope)
            elif capture.scope is not None and normalize_mac(capture.scope) != capture.scope:
                raise ValueError('MAC scope must be normalized')
            if capture.success:
                metadata = capture.metadata
                if (not isinstance(metadata,dict) or set(metadata) != {'table_total','selection_total','scoped_totals','source'}
                        or any(type(metadata[key]) is not int or metadata[key] < 0 for key in ('table_total','selection_total'))
                        or not isinstance(metadata['source'],str)):
                    raise ValueError('Invalid MAC source metadata')
                for label,total in metadata['scoped_totals']:
                    if not isinstance(label,str) or type(total) is not int or total < 0:
                        raise ValueError('Invalid MAC scoped total')
        scope = json.dumps(capture.scope)
        facts = []
        seen = set()
        for record in capture.records:
            if type(record) is not TYPES[capture.capability]:
                raise ValueError('Capture requires normalized model instances')
            raw = asdict(record)
            if capture.capability in {'mac','mac_vlan'}:
                if normalize_mac(record.mac) != record.mac or any(entry.mac != record.mac for entry in record.entries):
                    raise ValueError('Invalid MAC group association')
                if capture.capability == 'mac_vlan' and (type(raw['vlan']) is not int or raw['vlan']!=selected_vlan or (selected_mac is not None and raw['mac']!=selected_mac)):
                    raise ValueError('Out-of-scope VLAN MAC record')
            if capture.capability == 'interfaces':
                raw['collection_time'] = timestamp(record.collection_time)
            if capture.capability == 'vlan_objects':
                raw['bridge_domain_id'] = raw.pop('domain_id')
            key = identity(capture.capability, raw)
            if not key or key in seen or (capture.capability!='mac_vlan' and capture.scope is not None and key != capture.scope):
                raise ValueError('Duplicate or out-of-scope record')
            seen.add(key)
            facts.append(raw)
        params = (capture.run_id, capture.device_id, capture.capability, scope, generation)
        with self.database.transaction() as connection:
            receipt = connection.exec_driver_sql(
                'SELECT disposition FROM projection_checkpoints WHERE run_id=? AND device_id=? AND capability=? AND scope=? AND generation=?', params).first()
            if receipt:
                return receipt[0]
            device = connection.exec_driver_sql('SELECT facts FROM devices WHERE device_id=?', (capture.device_id,)).first()
            facts_identity = json.loads(device[0]) if device else {}
            if not facts_identity.get('vendor', '').strip() or not facts_identity.get('serial_number', '').strip():
                raise ValueError('Unverified device')
            previous = connection.exec_driver_sql(
                'SELECT generation, run_id FROM observations WHERE device_id=? AND capability=? AND scope=?',
                (capture.device_id, capture.capability, scope)).first()
            disposition = 'failed' if not capture.success else 'incomplete' if not capture.complete_for_scope else 'published'
            if disposition == 'published' and previous and (generation, capture.run_id) <= tuple(previous):
                disposition = 'superseded'
            connection.exec_driver_sql(
                'INSERT INTO observation_attempts VALUES (?, ?, ?, ?, ?) ON CONFLICT(device_id, capability, scope) DO UPDATE '
                'SET attempted_at=excluded.attempted_at, status=excluded.status WHERE excluded.attempted_at > observation_attempts.attempted_at',
                (capture.device_id, capture.capability, scope, generation, disposition))
            if disposition == 'published':
                connection.exec_driver_sql(
                    'INSERT INTO observations VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(device_id, capability, scope) DO UPDATE '
                    'SET generation=excluded.generation, run_id=excluded.run_id, facts=excluded.facts',
                    (capture.device_id, capture.capability, scope, generation, capture.run_id, json.dumps(facts)))
                if capture.capability in {'mac','mac_vlan'}:
                    if sum(len(item['entries']) for item in facts) != capture.metadata['selection_total']:
                        raise ValueError('Invalid MAC selection total')
                    table='mac_snapshot_metadata' if capture.capability=='mac' else 'vlan_mac_metadata'
                    connection.exec_driver_sql(f'INSERT INTO {table} VALUES (?,?,?,?,?) ON CONFLICT(device_id,scope) DO UPDATE SET generation=excluded.generation,run_id=excluded.run_id,metadata=excluded.metadata',
                        (capture.device_id,scope,generation,capture.run_id,json.dumps(capture.metadata)))
            connection.exec_driver_sql('INSERT INTO projection_checkpoints VALUES (?, ?, ?, ?, ?, ?)', (*params, disposition))
            return disposition

    def saved(self, device_id, capability, *, vlan=None):
        """Overlay exact scoped captures and full captures in capture order.

        A newer full capture clears older exact scopes, including their absent
        records. A newer exact scope cannot erase unrelated full-capture facts.
        Each returned record retains its own provenance.
        """
        if capability not in TYPES:
            raise ValueError('Unsupported capability')
        clause,params='',(device_id,capability)
        if vlan is not None:
            from .mac_scopes import vlan_scope
            vlan_scope(vlan)
            if capability!='mac_vlan':
                raise ValueError('VLAN selector requires mapped MAC view')
            clause=' AND scope LIKE ?'
            params=(*params,'"['+str(vlan)+',%')
        with self.database.engine.connect() as connection:
            # Facts, attempts and source totals must describe one read snapshot.
            # A deferred BEGIN keeps saved reads off the SQLite writer lock.
            connection.exec_driver_sql('BEGIN')
            rows = connection.exec_driver_sql(
                'SELECT scope, generation, run_id, facts FROM observations WHERE device_id=? AND capability=?'+clause+' ORDER BY generation, run_id, scope', params).all()
            attempts = connection.exec_driver_sql(
                'SELECT scope, attempted_at, status FROM observation_attempts WHERE device_id=? AND capability=?'+clause+' ORDER BY attempted_at, scope', params).all()
            metadata = []
            if capability in {'mac','mac_vlan'}:
                table='mac_snapshot_metadata' if capability=='mac' else 'vlan_mac_metadata'
                metadata = [{'scope':json.loads(row[0]),'observed_at':row[1],'source_run_id':row[2],**json.loads(row[3])} for row in
                    connection.exec_driver_sql(f'SELECT scope,generation,run_id,metadata FROM {table} WHERE device_id=?'+clause+' ORDER BY generation,run_id,scope',(device_id,*params[2:]))]
        items = {}
        for encoded_scope, generation, run_id, facts in rows:
            scope = json.loads(encoded_scope)
            if capability=='mac_vlan':
                selected_vlan,selected_mac=parse_vlan_scope(scope)
                items={key:item for key,item in items.items() if not (item['vlan']==selected_vlan and (selected_mac is None or item['mac']==selected_mac))}
            elif scope is None:
                items.clear()
            else:
                items.pop(scope, None)
            for raw in json.loads(facts):
                items[identity(capability, raw)] = {**raw, 'source_run_id': run_id, 'observed_at': generation}
        result = {'data_available': bool(rows), 'items': [items[key] for key in sorted(items)],
                'scopes': [{'scope': json.loads(row[0]), 'observed_at': row[1], 'source_run_id': row[2], 'complete_for_scope': True} for row in rows],
                'attempts': [{'scope': json.loads(row[0]), 'attempted_at': row[1], 'status': row[2]} for row in attempts]}
        if capability in {'mac','mac_vlan'}:
            result['metadata'] = metadata
        return result
