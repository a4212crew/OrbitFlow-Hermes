"""Normalized core-report capture envelopes and offline durable projection.

The report owns collection; this adapter neither parses vendor output nor opens
device sessions. Only new explicit envelopes authorize publication. Historical
report rows are never reverse-engineered into capability observations.
"""
from dataclasses import asdict
from datetime import datetime
import json

from orbitflow.result_spool import ResultSpool
from .projection import Capture, ProjectionService, TYPES, identity

CORE_CAPABILITIES = ('interfaces','forwarding','vlan_objects')


def core_selection(capabilities=None, scopes=None):
    """Validate a deterministic capability set and exact normalized identities.

    Missing scopes cover the complete capability. VLAN-object exact scope is the
    compact JSON pair [object_type, object_id], never a synthetic interface.
    """
    selected = list(CORE_CAPABILITIES) if capabilities is None else list(capabilities)
    if not selected or len(set(selected)) != len(selected) or any(item not in CORE_CAPABILITIES for item in selected):
        raise ValueError('Select unique supported core capabilities')
    scopes = dict(scopes or {})
    if set(scopes) - set(selected):
        raise ValueError('Scope requires selected capability')
    for capability, scope in scopes.items():
        if scope is None:
            continue
        if not isinstance(scope, str) or not 1 <= len(scope) <= 256 or any(ord(char) < 32 for char in scope):
            raise ValueError('Invalid exact observation scope')
        if capability == 'vlan_objects':
            value = json.loads(scope)
            if not isinstance(value, list) or len(value) != 2 or any(not isinstance(item,str) or not item for item in value):
                raise ValueError('Invalid VLAN object scope')
            scopes[capability] = json.dumps(value, separators=(',', ':'))
    return {'capabilities':[item for item in TYPES if item in selected],
            'scopes':{item:scopes.get(item) for item in TYPES if item in selected}}


def core_capture(device_id, capability, observed_at, records=(), *, success=True, scope=None):
    """Produce JSON-safe normalized evidence with independent success/scope."""
    if capability not in TYPES or type(success) is not bool:
        raise ValueError('Invalid core capture')
    values = tuple(records) if success else ()
    if any(type(item) is not TYPES[capability] for item in values):
        raise ValueError('Capture requires normalized model instances')
    scope = core_selection([capability], {capability:scope})['scopes'][capability]
    facts = [asdict(item) for item in values]
    if scope is not None:
        facts = [item for item in facts if identity(capability,item) == scope]
    return {'version':1,'device_id':device_id,'capability':capability,
            'observed_at':observed_at.isoformat(),'success':success,
            'complete_for_scope':success,'scope':scope,
            'records':facts}


def _record(capability, raw):
    values = {key:tuple(value) if isinstance(value,list) else value for key,value in raw.items()}
    if capability == 'interfaces':
        values['collection_time'] = datetime.fromisoformat(values['collection_time'])
    if capability == 'forwarding':
        values['service_details'] = tuple(_record('forwarding', item) for item in values.get('service_details',()))
    return TYPES[capability](**values)


def replay_core_report(spool_path, database, *, on_projection=None,authorize_projection=None):
    """Publish committed new report envelopes, bounded one target at a time.

    Requires a completed collection, independent of Excel success. Receipts make
    restart/retry idempotent without device work; failure leaves the source run
    intact. Legacy records without explicit envelopes are skipped, never backfilled.
    Returns the number of capability envelopes processed (including receipts).
    This Python API requires a trusted local run path; no HTTP artifact access.
    """
    spool = spool_path if isinstance(spool_path,ResultSpool) else ResultSpool(spool_path)
    service, count = ProjectionService(database), 0
    with spool.indexed():
        if spool.manifest['task'] != 'interface_vlan_report' or not spool.manifest['collection_complete']:
            raise ValueError('Completed core report collection required')
        for outcome in spool.records():
            payload = outcome['payload']
            envelopes = payload[4] if len(payload) > 4 else ()
            for item in envelopes:
                if item.get('version') != 1 or type(item.get('success')) is not bool or type(item.get('complete_for_scope')) is not bool:
                    raise ValueError('Invalid core capture envelope')
                capability = item['capability']
                if capability not in TYPES:
                    raise ValueError('Invalid core capability')
                scope = core_selection([capability], {capability:item.get('scope')})['scopes'][capability]
                if authorize_projection is not None:
                    authorize_projection()
                disposition = service.publish(Capture(outcome['run_id'],item['device_id'],capability,
                    datetime.fromisoformat(item['observed_at']),
                    tuple(_record(capability,raw) for raw in item['records']),
                    scope=scope, success=item['success'],complete_for_scope=item['complete_for_scope']))
                if on_projection is not None:
                    on_projection(outcome['input_position'], capability, disposition)
                count += 1
    from orbitflow.run_catalog import projection_state
    projection_state(spool,'complete')
    return count
