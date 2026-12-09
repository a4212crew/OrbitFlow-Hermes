from copy import deepcopy
import pytest


def inventory():
    return {'version': {'version': 'synthetic-1'},
        'sites': [{'identification': {'id': 'empty', 'name': 'Empty'}}, {'identification': {'id': 's'}}],
        'devices': [{'identification': {'id': 'd', 'displayName': 'BCS-D', 'site': {'id': 's'}},
            'overview': {'status': 'disconnected'}, 'ipAddress': '192.0.2.1', 'ipAddressList': ['192.0.2.2']}],
        'interfaces': {'d': [{'identification': {'name': 'eth0', 'description': 'unused'}}]},
        'links': []}


def rework1_inventory():
    data = inventory()
    data['sites'][1]['identification'].update(name='Site', updated='refresh-1')
    data['interfaces']['d'][0]['status'] = {'rxBytes': 1, 'operational': 'down'}
    data['links'] = [{'id': 'l', 'type': 'ethernet', 'origin': 'manual', 'state': 'down',
        'from': {'site': deepcopy(data['sites'][1]), 'device': deepcopy(data['devices'][0]),
                 'interface': deepcopy(data['interfaces']['d'][0])}, 'to': None}]
    return data


@pytest.mark.parametrize('path,value', [
    (('devices', 0, 'overview', 'status'), 'connected'),
    (('interfaces', 'd', 0, 'status'), {'rxBytes': 999, 'operational': 'up'}),
    (('links', 0, 'state'), 'active'),
    (('sites', 1, 'identification', 'updated'), 'refresh-2'),
    (('links', 0, 'from', 'site', 'identification', 'updated'), 'refresh-2'),
    (('links', 0, 'from', 'device', 'overview', 'status'), 'connected'),
    (('links', 0, 'from', 'interface', 'status'), {'rxBytes': 999}),
])
def test_rework1_only_explicit_observations_are_excluded(path, value):
    from orbitflow.integrations.unms.validation import stable
    first = rework1_inventory()
    second = deepcopy(first)
    target = second
    for part in path[:-1]:
        target = target[part]
    target[path[-1]] = value
    originals = deepcopy((first, second))
    assert stable(first, second)
    assert (first, second) == originals


@pytest.mark.parametrize('path,value', [
    (('version', 'version'), 'synthetic-2'),
    (('sites', 1, 'identification', 'id'), 'other-site'),
    (('sites', 1, 'identification', 'name'), 'renamed-site'),
    (('sites', 1, 'identification', 'status'), 'suspended'),
    (('devices', 0, 'identification', 'id'), 'other-device'),
    (('devices', 0, 'identification', 'site', 'id'), 'empty'),
    (('devices', 0, 'identification', 'displayName'), 'BAS-RENAMED'),
    (('devices', 0, 'identification', 'category'), 'new-category'),
    (('devices', 0, 'identification', 'type'), 'new-type'),
    (('devices', 0, 'ipAddress'), '192.0.2.99'),
    (('devices', 0, 'ipAddressList'), ['192.0.2.100']),
    (('interfaces', 'd', 0, 'identification', 'name'), 'eth1'),
    (('interfaces', 'd', 0, 'identification', 'description'), 'changed'),
    (('interfaces', 'd', 0, 'addresses'), ['192.0.2.3']),
    (('links', 0, 'type'), 'wireless'),
    (('links', 0, 'origin'), 'controller'),
    (('links', 0, 'to'), {'device': None}),
    (('links', 0, 'from', 'device', 'identification', 'id'), 'other-device'),
    (('links', 0, 'from', 'device', 'identification', 'site', 'id'), 'empty'),
    (('links', 0, 'from', 'interface', 'identification', 'description'), 'changed'),
    (('links', 0, 'from', 'site', 'identification', 'status'), 'suspended'),
])
def test_rework1_structural_fields_still_cause_drift(path, value):
    from orbitflow.integrations.unms.validation import stable
    first = rework1_inventory()
    second = deepcopy(first)
    target = second
    for part in path[:-1]:
        target = target[part]
    target[path[-1]] = value
    originals = deepcopy((first, second))
    assert not stable(first, second)
    assert (first, second) == originals


def rework1_parent_data(side, embedded=False):
    data = rework1_inventory()
    endpoint = data['links'][0]['from']
    data['links'][0]['from'], data['links'][0]['to'] = None, None
    data['links'][0][side] = endpoint
    if embedded:
        endpoint['device']['identification']['site']['id'] = 'empty'
    else:
        endpoint['site']['identification']['id'] = 'empty'
    return data


def rework1_qualified(data):
    from orbitflow.integrations.unms.validation import Coverage, keys
    return Coverage('https://synthetic.invalid', 'synthetic-1', 'v',
                    'synthetic-export', 'synthetic-pagination-review', ('unknown',), keys(data))


@pytest.mark.parametrize('side', ['from', 'to'])
@pytest.mark.parametrize('embedded', [False, True])
def test_rework1_parent_existing_wrong_site_blocks_qualified_validation(side, embedded):
    from orbitflow.integrations.unms.validation import validate
    data = rework1_parent_data(side, embedded)
    result = validate(data, rework1_qualified(data), 'https://synthetic.invalid', 'v')
    assert result['coverage_qualified']
    assert not result['eligible'] and not result['references_closed']
    assert 'wrong-parent-link-site' in result['findings']


@pytest.mark.parametrize('unknown', ['null-endpoint', 'null-device', 'absent-endpoint-site',
    'null-endpoint-site', 'absent-embedded-site', 'null-embedded-site',
    'absent-authoritative-site', 'null-authoritative-site'])
def test_rework1_parent_unknowns_are_not_fabricated_contradictions(unknown):
    from orbitflow.integrations.unms.validation import validate
    data = rework1_inventory()
    endpoint = data['links'][0]['from']
    if unknown == 'null-endpoint':
        data['links'][0]['from'] = None
    elif unknown == 'null-device':
        endpoint['device'] = None
        endpoint['interface'] = None
    elif unknown == 'absent-endpoint-site':
        endpoint.pop('site')
    elif unknown == 'null-endpoint-site':
        endpoint['site'] = None
    elif unknown == 'absent-embedded-site':
        endpoint['device']['identification'].pop('site')
    elif unknown == 'null-embedded-site':
        endpoint['device']['identification']['site'] = None
    elif unknown == 'absent-authoritative-site':
        data['devices'][0]['identification'].pop('site')
    elif unknown == 'null-authoritative-site':
        data['devices'][0]['identification']['site'] = None
    result = validate(data, rework1_qualified(data), 'https://synthetic.invalid', 'v')
    assert result['eligible'] and result['references_closed']
    assert not result['findings']


@pytest.mark.parametrize('embedded', [False, True])
def test_rework1_parent_supplied_missing_site_is_broken_not_unknown(embedded):
    from orbitflow.integrations.unms.validation import validate
    data = rework1_parent_data('from', embedded)
    endpoint = data['links'][0]['from']
    if embedded:
        endpoint['device']['identification']['site']['id'] = 'nonexistent'
    else:
        endpoint['site']['identification']['id'] = 'nonexistent'
    result = validate(data, rework1_qualified(data), 'https://synthetic.invalid', 'v')
    assert not result['eligible'] and not result['references_closed']
    assert ('broken-link-device-site' if embedded else 'broken-link-site') in result['findings']


def test_qualification_is_specific_and_requires_evidence():
    from orbitflow.integrations.unms.validation import Coverage, validate
    data = inventory()
    unqualified = validate(data, None, 'https://synthetic.invalid', 'visibility-1')
    assert not unqualified['eligible']
    coverage = Coverage('https://synthetic.invalid', 'synthetic-1', 'visibility-1',
        'owner-export-123', 'unfiltered-array-endpoints-reviewed', ('unknown',),
        {'sites': ['empty', 's'], 'devices': ['d'], 'interfaces': ['["d","eth0"]'], 'links': []})
    assert validate(data, coverage, 'https://synthetic.invalid', 'visibility-1')['eligible']
    assert not validate(data, coverage, 'https://synthetic.invalid', 'changed-scope')['eligible']
    reduced = deepcopy(data)
    reduced['devices'] = []
    reduced['interfaces'] = {}
    assert not validate(reduced, coverage, 'https://synthetic.invalid', 'visibility-1')['eligible']


def test_reference_null_unknown_vs_broken():
    from orbitflow.integrations.unms.validation import validate
    data = inventory()
    data['links'] = [{'id': 'l', 'from': None, 'to': None}]
    assert validate(data, None, 'https://synthetic.invalid', 'v')['references_closed']
    data['links'][0]['from'] = {'device': {'identification': {'id': 'missing'}}}
    assert not validate(data, None, 'https://synthetic.invalid', 'v')['references_closed']


def test_two_pass_drift_checks_fields_not_only_counts():
    from orbitflow.integrations.unms.validation import stable
    a = inventory()
    b = deepcopy(a)
    b['devices'][0]['identification']['displayName'] = 'BCS-Changed'
    assert not stable(a, b)
    assert stable(a, deepcopy(a))


def test_interface_coverage_and_parent_cycles_fail():
    from orbitflow.integrations.unms.validation import validate
    data = inventory()
    data['interfaces'] = {}
    assert not validate(data, None, 'https://synthetic.invalid', 'v')['references_closed']
    data = inventory()
    data['sites'][0]['identification']['parent'] = {'id': 's'}
    data['sites'][1]['identification']['parent'] = {'id': 'empty'}
    assert not validate(data, None, 'https://synthetic.invalid', 'v')['references_closed']
