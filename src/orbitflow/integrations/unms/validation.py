"""Specific independent coverage evidence plus per-run closure/stability gates."""
from copy import deepcopy
from dataclasses import dataclass
import hashlib
import json

ADAPTER_VERSION = 'unms-v2.1-r1'


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False)


def digest(value):
    return hashlib.sha256(canonical(value).encode('utf-8')).hexdigest()


@dataclass(frozen=True)
class Coverage:
    origin: str
    controller_version: str
    visibility_fingerprint: str
    independent_evidence: str
    filter_pagination_evidence: str
    interface_families: tuple[str, ...]
    expected_keys: dict
    adapter_version: str = ADAPTER_VERSION


def keys(data):
    return {'sites': sorted(row['identification']['id'] for row in data['sites']),
            'devices': sorted(row['identification']['id'] for row in data['devices']),
            'interfaces': sorted(canonical([device, row['identification']['name']])
                for device, rows in data['interfaces'].items() for row in rows),
            'links': sorted(row['id'] for row in data['links'])}


def structural_projection(data):
    """Copy a collected inventory, excluding only four named observations.

    Never feed this comparison view into staging: sealed data/digests retain
    every collected observation from the final pass. Exclusions are contextual,
    not a recursive wildcard for keys named status, state, updated or time.
    """
    result = deepcopy(data)

    def record(row, family):
        if not isinstance(row, dict):
            return
        if family == 'sites':
            identification = row.get('identification')
            if isinstance(identification, dict):
                identification.pop('updated', None)
        elif family == 'devices':
            overview = row.get('overview')
            if isinstance(overview, dict):
                overview.pop('status', None)
                if not overview:
                    row.pop('overview', None)
        elif family == 'interfaces':
            row.pop('status', None)
        elif family == 'links':
            row.pop('state', None)
            for side in ('from', 'to'):
                endpoint = row.get(side)
                if isinstance(endpoint, dict):
                    for key, kind in (('site', 'sites'), ('device', 'devices'), ('interface', 'interfaces')):
                        record(endpoint.get(key), kind)

    for family in ('sites', 'devices', 'links'):
        for row in result.get(family, []):
            record(row, family)
    for interfaces in result.get('interfaces', {}).values():
        for row in interfaces:
            record(row, 'interfaces')
    return result


def stable(first, second):
    return canonical(structural_projection(first)) == canonical(structural_projection(second))


def validate(data, coverage, authorized_origin, visibility_fingerprint):
    findings = []
    try:
        keysets = keys(data)
        if any(len(rows) != len(set(rows)) for rows in keysets.values()):
            findings.append('duplicate-identities')
        sites = set(keysets['sites'])
        devices = set(keysets['devices'])
        if set(data['interfaces']) != devices:
            findings.append('incomplete-interface-coverage')
        parents = {}
        for site in data['sites']:
            identification = site['identification']
            parent = identification.get('parent')
            if parent is not None:
                parent = parent['id']
                if parent not in sites:
                    findings.append('broken-site-parent')
                parents[identification['id']] = parent
        for start in parents:
            visited = set()
            current = start
            while current in parents:
                if current in visited:
                    findings.append('site-parent-cycle')
                    break
                visited.add(current)
                current = parents[current]
        device_sites = {}
        for device in data['devices']:
            site = device['identification'].get('site')
            device_sites[device['identification']['id']] = None if site is None else site['id']
            if site is not None and site['id'] not in sites:
                findings.append('broken-device-site')
        interface_keys = {(d, row['identification']['name']) for d, rows in data['interfaces'].items() for row in rows}
        for link in data['links']:
            for side in ('from', 'to'):
                if side not in link:
                    findings.append('missing-link-endpoint')
                    continue
                endpoint = link[side]
                if endpoint is None:
                    continue
                if not isinstance(endpoint, dict) or 'device' not in endpoint:
                    findings.append('invalid-link-endpoint')
                    continue
                device = endpoint.get('device')
                site = endpoint.get('site')
                interface = endpoint.get('interface')
                device_id = None if device is None else device['identification']['id']
                if device is not None and device_id not in devices:
                    findings.append('broken-link-device')
                # Site names may be stale display evidence, but a non-null ID
                # claiming a different existing parent is a blocking conflict.
                # Unknown authority/endpoint components do not invent a parent.
                authoritative_site = device_sites.get(device_id)
                referenced_sites = []
                if site is not None:
                    referenced_sites.append((site['identification']['id'], 'broken-link-site'))
                embedded_site = None if device is None else device['identification'].get('site')
                if embedded_site is not None:
                    referenced_sites.append((embedded_site['id'], 'broken-link-device-site'))
                for site_id, broken_finding in referenced_sites:
                    if site_id not in sites:
                        findings.append(broken_finding)
                    elif authoritative_site is not None and site_id != authoritative_site:
                        findings.append('wrong-parent-link-site')
                if interface is not None and (device_id, interface['identification']['name']) not in interface_keys:
                    findings.append('broken-link-interface')
        families = {str(row['identification'].get('type') or 'unknown') for row in data['devices']}
        qualified = bool(coverage and coverage.origin == authorized_origin
            and coverage.controller_version == data['version']['version']
            and coverage.visibility_fingerprint == visibility_fingerprint
            and coverage.independent_evidence and coverage.filter_pagination_evidence
            and coverage.adapter_version == ADAPTER_VERSION
            and families <= set(coverage.interface_families)
            and coverage.expected_keys == keysets)
    except (KeyError, TypeError, ValueError):
        findings.append('invalid-structural-schema')
        qualified = False
        keysets = {}
    return {'eligible': qualified and not findings, 'coverage_qualified': qualified,
            'references_closed': not findings, 'findings': sorted(set(findings)),
            'keys': keysets, 'adapter_version': ADAPTER_VERSION,
            'live_completeness': 'NOT VERIFIED'}
