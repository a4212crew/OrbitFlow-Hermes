"""Pure, bounded device-relative interpretation of conventions v1.2.0.

Structural design labels are not live protocol or forwarding observations.
"""
from collections import defaultdict, deque
import re
import time

CONVENTIONS_VERSION = '1.2.0'


def equipment(device):
    identification = device.get('identification') or {}
    name = identification.get('displayName') or ''
    matches = set(re.findall(r'(?<![A-Z0-9])(SRTR|RTR|RT|BCS|BAS|REC|OLT)(?=$|[^A-Z])', name.upper()))
    kinds = {'SRTR': 'CPE Router', 'RTR': 'MPLS Router', 'RT': 'MPLS Router',
             'BCS': 'Switch', 'BAS': 'Switch', 'REC': 'Rectifier', 'OLT': 'OLT'}
    values = {kinds[m] for m in matches}
    if len(values) == 1:
        return values.pop()
    if values:
        return 'Unknown'
    raw = str(identification.get('type') or '').lower()
    if raw in {'airmax', 'airfiber', 'radio', 'wireless'}:
        return 'Radio'
    return 'Unknown'


def endpoint(link, side):
    value = link.get(side) or {}
    device_id = ((value.get('device') or {}).get('identification') or {}).get('id')
    interface_id = ((value.get('interface') or {}).get('identification') or {}).get('name')
    return device_id, interface_id


def marker(link):
    a, b = endpoint(link, 'from'), endpoint(link, 'to')
    return a[0] is not None and a[1] is not None and a == b


def classify(devices, links, *, max_expansions=1000000, max_seconds=45):
    by_id = {d['identification']['id']: d for d in devices}
    kinds = {key: equipment(d) for key, d in by_id.items()}
    graph = defaultdict(list)
    roots = {endpoint(l, 'from')[0] for l in links if marker(l)
             and kinds.get(endpoint(l, 'from')[0]) == 'MPLS Router'}
    for link in links:
        if marker(link):
            continue
        a, b = endpoint(link, 'from')[0], endpoint(link, 'to')[0]
        graph[a].append((b, link['id']))
        graph[b].append((a, link['id']))
    deadline = time.monotonic() + max_seconds
    expansions = 0

    def reach(origin, neighbor, qualifying, *, transparent_only=False):
        nonlocal expansions
        queue = deque([(neighbor, ())])
        visited = {origin}
        missing = False
        witnesses = []
        while queue:
            if expansions >= max_expansions or time.monotonic() >= deadline:
                return witnesses, False
            current, path = queue.popleft()
            if current in visited:
                continue
            visited.add(current)
            expansions += 1
            if current not in by_id:
                missing = True
                continue
            if qualifying(current):
                witnesses.append({'device': current, 'links': list(path)})
                continue
            if transparent_only and kinds[current] not in {'Switch', 'Radio'}:
                continue
            for other, edge in graph[current]:
                if other not in visited:
                    queue.append((other, (*path, edge)))
        return witnesses, not missing

    rows = []
    for link in links:
        sides = [('from', 'to')] if marker(link) else [('from', 'to'), ('to', 'from')]
        for local_side, remote_side in sides:
            local, port = endpoint(link, local_side)
            remote, remote_port = endpoint(link, remote_side)
            lk, rk = kinds.get(local, 'Unknown'), kinds.get(remote, 'Unknown')
            category = 'Unknown'
            direction = 'unresolved'
            physical = 'Layer 2' if 'Switch' in {lk, rk} else None
            logical = None
            witnesses = []
            complete = False
            if marker(link):
                category, direction, complete = 'Uplink-Core', 'ULK', True
            else:
                if rk == 'Rectifier':
                    category, physical = 'DLK-Layer 2 Access', 'Layer 2'
                elif rk == 'OLT':
                    category, physical = 'DLK-Layer 2', 'Layer 2'
                elif lk == 'Switch':
                    category = 'ULK' if rk == 'MPLS Router' else 'Others'
                if lk in {'Switch', 'MPLS Router'}:
                    qualify = (lambda key: kinds[key] == 'MPLS Router') if lk == 'Switch' else (lambda key: key in roots)
                    witnesses, complete = reach(local, remote, qualify)
                    direction = 'ULK' if witnesses else ('DLK' if complete else 'unresolved')
                if lk == 'MPLS Router':
                    adjacent, _ = reach(local, remote, lambda key: kinds[key] == 'MPLS Router', transparent_only=True)
                    local_site = (by_id[local]['identification'].get('site') or {}).get('id')
                    intersite = [w for w in adjacent if local_site is not None and
                        (by_id[w['device']]['identification'].get('site') or {}).get('id') not in {None, local_site}]
                    if intersite:
                        logical = 'Layer 3'
                    if category == 'Unknown' and direction != 'unresolved':
                        category = direction
            findings = []
            if local is not None and local == remote and not marker(link):
                category, direction, complete = 'Unknown', 'unresolved', False
                witnesses = []
                findings.append('same-device-different-interface')
            else:
                witnesses = [{**w, 'links': [link['id'], *w['links']]} for w in witnesses]
            rows.append({'link_id': link['id'], 'findings': findings, 'local_device': local, 'local_interface': port,
                         'remote_device': remote, 'remote_interface': remote_port,
                         'equipment_class': lk, 'remote_equipment_class': rk, 'category': category,
                         'direction': direction, 'physical_layer_design': physical,
                         'logical_layer_design': logical, 'service_binding': None,
                         'health': link.get('state'), 'search_complete': complete,
                         'witnesses': witnesses, 'conventions_version': CONVENTIONS_VERSION,
                         'operational_verification': 'NOT VERIFIED'})
    return rows


def classify_sites(sites, devices, links, *, oriented=None):
    oriented = classify(devices, links) if oriented is None else oriented
    by_id = {d['identification']['id']: d for d in devices}
    kinds = {key: equipment(value) for key, value in by_id.items()}
    roots = {endpoint(link, 'from')[0] for link in links if marker(link)
             and kinds.get(endpoint(link, 'from')[0]) == 'MPLS Router'}
    result = []
    for site in sites:
        key = site['identification']['id']
        members = {d for d, value in by_id.items() if (value['identification'].get('site') or {}).get('id') == key}
        routers = members & {d for d, kind in kinds.items() if kind == 'MPLS Router'}
        local = [row for row in oriented if row['local_device'] in members]
        root_ids = sorted(routers & roots)
        witnesses = [w for row in local for w in row['witnesses'] if w['device'] not in members]
        classification = 'unresolved'
        if root_ids:
            classification = 'root site with MPLS router'
        elif routers and any(row['direction'] == 'ULK' and row['local_device'] in routers for row in local):
            classification = 'downlink site with MPLS router'
        elif not routers and any(kinds.get(row['local_device']) == 'Switch' and row['witnesses'] for row in local):
            classification = 'downlink Layer-2 switch site without MPLS router'
        result.append({'site_id': key, 'classification': classification, 'root_device_ids': root_ids,
                       'witnesses': witnesses, 'findings': ['multiple-MPLS-routers'] if len(routers) > 1 else [],
                       'conventions_version': CONVENTIONS_VERSION, 'operational_verification': 'NOT VERIFIED'})
    return result
