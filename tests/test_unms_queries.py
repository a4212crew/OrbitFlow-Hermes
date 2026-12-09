import json
import pytest
from test_unms_sync import synthetic_stage, app


def test_query_absent_offline_empty_unused_and_csv(app, synthetic_stage, monkeypatch):
    from orbitflow.integrations.unms import queries
    from orbitflow.integrations.unms.sync import promote
    monkeypatch.setattr(queries, 'private_path', lambda path: None)
    with synthetic_stage() as stage:
        receipt = promote(app, stage)
    sites = queries.query(app.path, 's', 'sites')
    assert sites['source_head'] == receipt['run_id']
    assert len(sites['rows']) == 2
    assert sites['rows'][0]['classification']['classification'] == 'unresolved'
    ports = queries.query(app.path, 's', 'interfaces')
    assert ports['rows'][0]['payload']['identification']['description'] == 'unused'
    devices = queries.query(app.path, 's', 'devices')
    assert devices['rows'][0]['payload']['overview']['status'] == 'disconnected'
    assert devices['rows'][0]['addresses'][0]['role'] == 'controller-management'
    assert 'identity' in queries.render(devices, 'csv').splitlines()[0]


def test_link_query_authoritative_endpoint_names_addresses_and_filters(app, synthetic_stage, monkeypatch):
    from orbitflow.integrations.unms import queries
    from orbitflow.integrations.unms.sync import promote
    from test_unms_validation import inventory
    from test_unms_classification import link
    monkeypatch.setattr(queries, 'private_path', lambda path: None)
    data = inventory()
    data['links'] = [link('marker', 'd', 'd', 'eth0', 'eth0')]
    with synthetic_stage(data) as stage:
        promote(app, stage)
    result = queries.query(app.path, 's', 'links', site='s', device='d')
    assert len(result['rows']) == 1
    endpoint = result['rows'][0]['endpoints'][0]
    assert endpoint['device_name'] == 'BCS-D'
    assert endpoint['authoritative_site_id'] == 's'
    assert endpoint['addresses'][0]['field_path'] == 'ipAddress'
    assert len(result['rows'][0]['classifications']) == 1
    assert len(queries.query(app.path, 's', 'interfaces', site='s')['rows']) == 1


def test_query_output_byte_budget_fails_without_partial_export(app, synthetic_stage, monkeypatch):
    from orbitflow.integrations.unms import queries
    from orbitflow.integrations.unms.sync import promote
    from test_unms_validation import inventory
    monkeypatch.setattr(queries, 'private_path', lambda path: None)
    monkeypatch.setattr(queries, 'MAX_QUERY_BYTES', 256)
    with synthetic_stage() as stage:
        promote(app, stage)
    with pytest.raises(queries.QueryError, match='budget'):
        queries.query(app.path, 's', 'devices')


def test_query_no_create_or_migrate_and_bounded(tmp_path, monkeypatch):
    from orbitflow.integrations.unms import queries
    monkeypatch.setattr(queries, 'private_path', lambda path: None)
    missing = tmp_path / 'missing.db'
    with pytest.raises(queries.QueryError):
        queries.query(missing, 's', 'sites')
    assert not missing.exists()
    with pytest.raises(queries.QueryError):
        queries.query(missing, 's', 'arbitrary SQL')
    with pytest.raises(queries.QueryError):
        queries.query(missing, 's', 'sites', limit=100000)


def test_cli_preview_and_query_do_not_construct_database(tmp_path, monkeypatch, capsys):
    from orbitflow.integrations.unms.cli import main
    from orbitflow.backend import database
    def forbidden(*a, **k):
        raise AssertionError('ApplicationDatabase called')
    monkeypatch.setattr(database, 'ApplicationDatabase', forbidden)
    assert main(['query', '--database', str(tmp_path / 'absent.db'), '--source', 's', '--kind', 'sites']) == 1
    assert main(['preview', '--stage', str(tmp_path / 'stage.sqlite')]) == 1
    assert not list(tmp_path.iterdir())
    assert 'error' in capsys.readouterr().out
