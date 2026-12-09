"""All topology in this module is synthetic convention evidence."""
import pytest


def device(identifier, name, site='s'):
    return {'identification': {'id': identifier, 'displayName': name, 'site': {'id': site}}}


def end(identifier, port='p'):
    return {'device': {'identification': {'id': identifier}}, 'interface': {'identification': {'name': port}}}


def link(identifier, a, b, ap='p', bp='p'):
    return {'id': identifier, 'from': end(a, ap), 'to': end(b, bp), 'state': 'disconnected'}


def test_different_interface_selflink_is_unresolved_not_core():
    from orbitflow.integrations.unms.classification import classify
    rows = classify([device('r', 'RTR-A')], [link('x', 'r', 'r', 'a', 'b')])
    assert len(rows) == 2
    assert all(row['category'] != 'Uplink-Core' and row['direction'] == 'unresolved' for row in rows)
    assert all('same-device-different-interface' in row['findings'] for row in rows)


def test_first_edge_is_preserved_in_each_witness():
    from orbitflow.integrations.unms.classification import classify
    rows = classify([device('s', 'BCS-A'), device('r', 'RTR-A')], [link('direct', 's', 'r')])
    assert rows[0]['witnesses'][0]['links'] == ['direct']


def test_site_classification_multiple_routers_empty_and_switch_root_not_mpls():
    from orbitflow.integrations.unms.classification import classify_sites
    devices = [device('r', 'RTR-A', 'root'), device('r2', 'RTR-B', 'root'),
               device('d', 'RTR-D', 'down'), device('s', 'BCS-X', 'l2'), device('m', 'BCS-M', 'marker')]
    links = [link('core', 'r', 'r'), link('dr', 'd', 'r'), link('sr', 's', 'r'), link('sm', 'm', 'm')]
    sites = [{'identification': {'id': s}} for s in ('root', 'down', 'l2', 'marker', 'empty')]
    result = {r['site_id']: r for r in classify_sites(sites, devices, links)}
    assert result['root']['classification'] == 'root site with MPLS router'
    assert 'multiple-MPLS-routers' in result['root']['findings']
    assert result['down']['classification'] == 'downlink site with MPLS router'
    assert result['l2']['classification'] == 'downlink Layer-2 switch site without MPLS router'
    assert result['marker']['classification'] == 'unresolved'
    assert result['empty']['classification'] == 'unresolved'


def test_independent_switch_category_branch_and_marker():
    from orbitflow.integrations.unms.classification import classify
    devices = [device('a', 'BCS-A'), device('b', 'BAS-B'), device('r', 'RTR-R')]
    links = [link('ab', 'a', 'b'), link('br', 'b', 'r'), link('core', 'r', 'r')]
    rows = classify(devices, links)
    a = next(row for row in rows if row['link_id'] == 'ab' and row['local_device'] == 'a')
    assert (a['category'], a['direction'], a['physical_layer_design']) == ('Others', 'ULK', 'Layer 2')
    assert a['health'] == 'disconnected'
    assert a['operational_verification'] == 'NOT VERIFIED'
    marker = [row for row in rows if row['link_id'] == 'core']
    assert len(marker) == 1
    assert marker[0]['category'] == 'Uplink-Core'
    assert marker[0]['direction'] == 'ULK'


@pytest.mark.parametrize('name,category', [('REC-X', 'DLK-Layer 2 Access'), ('OLT-X', 'DLK-Layer 2')])
def test_endpoint_relative_access_override(name, category):
    from orbitflow.integrations.unms.classification import classify
    rows = classify([device('a', 'RTR-A'), device('b', name)], [link('x', 'a', 'b')])
    assert rows[0]['category'] == category
    assert rows[0]['physical_layer_design'] == 'Layer 2'
    assert rows[1]['category'] != category


def test_origin_excluded_and_bounded_search():
    from orbitflow.integrations.unms.classification import classify
    devices = [device('r', 'RTR-A'), device('leaf', 'BAS-B'), device('root', 'RTR-C')]
    links = [link('access', 'r', 'leaf'), link('up', 'r', 'root'), link('core', 'root', 'root')]
    rows = classify(devices, links)
    access = next(row for row in rows if row['link_id'] == 'access' and row['local_device'] == 'r')
    assert access['direction'] == 'DLK'
    assert access['physical_layer_design'] == 'Layer 2'
    limited = classify(devices, links, max_expansions=0)
    assert next(row for row in limited if row['link_id'] == 'access')['direction'] == 'unresolved'


def test_unknown_endpoint_not_exhausted_and_specific_names():
    from orbitflow.integrations.unms.classification import classify, equipment
    assert equipment(device('s', 'SRTR-X')) == 'CPE Router'
    assert equipment(device('s', 'SOMERTRTEXT')) == 'Unknown'
    row = classify([device('a', 'BCS-A')], [link('x', 'a', None)])[0]
    assert row['direction'] == 'unresolved'
    assert row['physical_layer_design'] == 'Layer 2'


def test_radio_router_reciprocal_logical_layer_and_intermediate_root():
    from orbitflow.integrations.unms.classification import classify
    radio = device('wire', 'antenna')
    radio['identification']['type'] = 'airMax'
    devices = [device('a', 'RTR-A', 'a'), radio, device('b', 'RTR-B', 'b'), device('c', 'RTR-C', 'c')]
    links = [link('aw', 'a', 'wire'), link('wb', 'wire', 'b'), link('bc', 'b', 'c'), link('core', 'c', 'c')]
    rows = classify(devices, links)
    assert next(r for r in rows if r['link_id'] == 'aw' and r['local_device'] == 'a')['logical_layer_design'] == 'Layer 3'
    assert next(r for r in rows if r['link_id'] == 'wb' and r['local_device'] == 'b')['logical_layer_design'] == 'Layer 3'
    assert next(r for r in rows if r['link_id'] == 'aw' and r['local_device'] == 'a')['direction'] == 'ULK'
