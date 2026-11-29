"""Durable raw MAC and separate proof-based VLAN MAC publication."""
from dataclasses import asdict
from datetime import datetime

from orbitflow.capabilities.mac import MacEntry, normalize_mac
from orbitflow.result_spool import ResultSpool
from .observation_models import MacGroup,VlanMacGroup
from .mac_scopes import mac_selection
from .projection import Capture, ProjectionService


def mac_capture(device_id, observed_at, snapshot=None, *, mac=None,vlan=None,observations=None):
    """Capture independent table success and complete-for-scope VLAN proof.

    Unknown mapping for any relevant entry makes VLAN coverage incomplete. Only
    existing normalized enrichment supplies VLAN membership; raw domain values
    are never interpreted here. A MAC filter limits coverage to that MAC only.
    """
    selection=mac_selection(mac,vlan)
    capability=selection['capabilities'][0]
    scope=selection['scopes'][capability]
    selected_mac=selection['mac']
    groups = {}
    complete=snapshot is not None
    selected=[]
    if snapshot is not None:
        if vlan is None:
            selected=[entry for entry in snapshot.entries if selected_mac is None or entry.mac==selected_mac]
        else:
            from orbitflow.capabilities.mac_forwarding import EnrichedMac
            complete=observations is not None and len(observations)==len(snapshot.entries)
            if complete:
                for entry,item in zip(snapshot.entries,observations):
                    if not isinstance(item,EnrichedMac) or item.entry!=entry or any(type(tag) is not int or not 1<=tag<=4094 for tag in item.vlans):
                        raise ValueError('Invalid normalized MAC VLAN association')
                    if selected_mac is None or entry.mac==selected_mac:
                        complete=complete and bool(item.vlans)
                        if vlan in item.vlans:
                            selected.append(entry)
        for entry in selected:
                groups.setdefault(entry.mac,[]).append(entry)
    records = [MacGroup(key,tuple(values)) if vlan is None else VlanMacGroup(key,tuple(values),vlan) for key,values in sorted(groups.items())]
    metadata = None if snapshot is None else {
        'table_total':snapshot.total,'selection_total':sum(len(item.entries) for item in records),
        'scoped_totals':snapshot.scoped_totals,'source':snapshot.source}
    return {'version':2,'device_id':device_id,'observed_at':observed_at.isoformat(),'capability':capability,
            'scope':scope,'success':snapshot is not None,'complete_for_scope':complete,
            'records':[asdict(item) for item in records],'metadata':metadata}


def replay_mac_run(spool_path, database, *, on_projection=None,authorize_projection=None):
    """Replay completed new MAC envelopes without collection or Excel generation.

    Older report rows without explicit envelopes are skipped, never backfilled.
    Version-1 full/exact-MAC envelopes remain readable. Projection receipts/order
    handle retry, failure preservation, authoritative empty and overlapping scope.
    Returns envelopes processed. Requires a trusted local run path.
    """
    spool=spool_path if isinstance(spool_path,ResultSpool) else ResultSpool(spool_path)
    service,count=ProjectionService(database),0
    with spool.indexed():
        if spool.manifest['task'] != 'mac_table' or not spool.manifest['collection_complete']:
            raise ValueError('Completed MAC collection required')
        for record in spool.records():
            item=record['payload'][5] if len(record['payload'])>5 else None
            if item is None:
                continue
            if item.get('version') not in {1,2} or type(item.get('success')) is not bool:
                raise ValueError('Invalid MAC envelope')
            capability=item.get('capability','mac')
            if capability not in {'mac','mac_vlan'} or type(item.get('complete_for_scope',item['success'])) is not bool:
                raise ValueError('Invalid MAC capability envelope')
            values=tuple(MacGroup(raw['mac'],tuple(MacEntry(**entry) for entry in raw['entries'])) if capability=='mac' else
                VlanMacGroup(raw['mac'],tuple(MacEntry(**entry) for entry in raw['entries']),raw['vlan']) for raw in item['records'])
            if authorize_projection is not None:
                authorize_projection()
            disposition=service.publish(Capture(record['run_id'],item['device_id'],capability,datetime.fromisoformat(item['observed_at']),
                values,scope=item['scope'],success=item['success'],complete_for_scope=item.get('complete_for_scope',item['success']),metadata=item['metadata']))
            if on_projection is not None:
                on_projection(record['input_position'],capability,disposition)
            count+=1
    from orbitflow.run_catalog import projection_state
    projection_state(spool,'complete')
    return count
