"""Pure normalized MAC/VLAN selection identities; no vendor interpretation."""
import json
from orbitflow.capabilities.mac import MacService, normalize_mac


def vlan_scope(vlan, mac=None):
    if type(vlan) is not int or not 1 <= vlan <= 4094:
        raise ValueError('Invalid VLAN scope')
    return json.dumps([vlan,normalize_mac(mac) if mac is not None else None],separators=(',',':'))


def parse_vlan_scope(scope):
    if not isinstance(scope,str):
        raise ValueError('Explicit VLAN scope required')
    value=json.loads(scope)
    if not isinstance(value,list) or len(value)!=2 or vlan_scope(*value)!=scope:
        raise ValueError('Noncanonical VLAN scope')
    return tuple(value)


def mac_selection(mac=None,vlan=None,xr_location='0/RP0/CPU0'):
    mac=normalize_mac(mac) if mac is not None else None
    MacService(xr_location=xr_location)
    capability='mac' if vlan is None else 'mac_vlan'
    scope=mac if vlan is None else vlan_scope(vlan,mac)
    return {'kind':'mac','mac':mac,'vlan':vlan,'xr_location':xr_location,
            'capabilities':[capability],'scopes':{capability:scope}}
