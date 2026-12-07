"""All application databases and topology here are disposable synthetic fixtures."""
from contextlib import contextmanager
from copy import deepcopy
from pathlib import Path
import sqlite3
import pytest

from test_unms_validation import inventory


def remove_empty_unms_tables_for_historical_fixture(connection):
    """Make an actual pre-0026 fixture; never hide a production schema collision."""
    tables = ('unms_manual', 'unms_site_classifications', 'unms_history', 'unms_presence',
              'unms_classifications', 'unms_endpoints', 'unms_links', 'unms_addresses',
              'unms_interfaces', 'unms_devices', 'unms_sites', 'unms_heads', 'unms_runs', 'unms_sources')
    for table in tables:
        assert connection.exec_driver_sql('SELECT COUNT(*) FROM ' + table).scalar() == 0
        connection.exec_driver_sql('DROP TABLE ' + table)


@pytest.fixture
def synthetic_stage(tmp_path, monkeypatch):
    from orbitflow.integrations.unms import staging
    monkeypatch.setattr(staging, 'private_path', lambda path: None)
    @contextmanager
    def factory(data=None, expected=None, qualified=True):
        from orbitflow.integrations.unms.validation import Coverage, keys
        data = inventory() if data is None else data
        coverage = Coverage('https://synthetic.invalid', 'synthetic-1', 'v', 'reviewed-specific-export',
                            'reviewed-pagination', ('unknown',), keys(data)) if qualified else None
        import uuid
        root = tmp_path / ('synthetic-root-' + uuid.uuid4().hex)
        root.mkdir()
        with staging.Stage.create(root, source_id='s', origin='https://synthetic.invalid', visibility='v', expected_head=expected) as stage:
            stage.seal(data, coverage, stable=True)
            yield stage
    return factory


@pytest.fixture
def app(tmp_path):
    from orbitflow.backend.database import ApplicationDatabase
    database = ApplicationDatabase(tmp_path / 'application.db', pooled=False)
    database.initialize()
    yield database
    database.close()


def test_migration_fresh_repeat_and_0025(tmp_path):
    from orbitflow.backend.database import ApplicationDatabase
    from alembic import command
    from alembic.config import Config
    db = ApplicationDatabase(tmp_path / 'from25.db', pooled=False)
    try:
        with db.transaction() as c:
            config = Config()
            config.set_main_option('script_location', str(Path(__file__).parents[1] / 'src/orbitflow/backend/migrations'))
            config.attributes['connection'] = c
            command.upgrade(config, '0025_protected_artifacts')
        db.initialize()
        db.initialize()
        with db.engine.connect() as c:
            assert c.exec_driver_sql('SELECT version_num FROM alembic_version').scalar() == '0026_unms_inventory'
            assert c.exec_driver_sql('SELECT COUNT(*) FROM unms_sources').scalar() == 0
    finally:
        db.close()


def test_promotion_absence_reappearance_replay_and_manual_preservation(app, synthetic_stage):
    from orbitflow.integrations.unms.sync import promote
    with synthetic_stage() as stage:
        receipt = promote(app, stage)
        assert promote(app, stage) == receipt
    with app.transaction() as c:
        c.exec_driver_sql("INSERT INTO unms_manual VALUES('s','devices','[\"d\"]','operator-note',NULL)")
    empty = inventory()
    empty['devices'], empty['interfaces'] = [], {}
    with synthetic_stage(empty, receipt['run_id']) as stage:
        absent = promote(app, stage)
    with app.engine.connect() as c:
        row = c.exec_driver_sql("SELECT present,status FROM unms_presence WHERE source_id='s' AND family='devices'").one()
        assert tuple(row) == (0, 'No longer Available in UNMS')
        assert c.exec_driver_sql('SELECT note FROM unms_manual').scalar() == 'operator-note'
    with synthetic_stage(expected=absent['run_id']) as stage:
        promote(app, stage)
    with app.engine.connect() as c:
        assert tuple(c.exec_driver_sql("SELECT present,status FROM unms_presence WHERE family='devices'").one()) == (1, None)
        assert c.exec_driver_sql("SELECT COUNT(*) FROM unms_history WHERE family='devices'").scalar() == 3


def test_stale_and_unqualified_leave_no_writes(app, synthetic_stage):
    from orbitflow.integrations.unms.sync import promote, PromotionError
    with synthetic_stage(qualified=False) as stage:
        with pytest.raises(PromotionError, match='eligible'):
            promote(app, stage)
    with synthetic_stage() as first, synthetic_stage() as second:
        receipt = promote(app, first)
        with pytest.raises(PromotionError, match='stale'):
            promote(app, second)
    with app.engine.connect() as c:
        assert c.exec_driver_sql('SELECT COUNT(*) FROM unms_runs').scalar() == 1
        assert c.exec_driver_sql('SELECT run_id FROM unms_heads').scalar() == receipt['run_id']


@pytest.mark.parametrize('side', ['from', 'to'])
@pytest.mark.parametrize('embedded', [False, True])
def test_rework1_parent_rejected_without_changing_head_generations_manual_or_audit(app, synthetic_stage, side, embedded):
    from orbitflow.integrations.unms.sync import promote, PromotionError
    from test_unms_validation import rework1_parent_data
    with synthetic_stage() as initial:
        receipt = promote(app, initial)
    with app.transaction() as c:
        c.exec_driver_sql('INSERT INTO unms_manual VALUES(?,?,?,?,?)', ('s', 'devices', '["d"]', 'synthetic retained note', None))
    def snapshot():
        with app.engine.connect() as c:
            tables = sorted(c.exec_driver_sql("SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'unms_%'").scalars())
            return {table: sorted([tuple(row) for row in c.exec_driver_sql('SELECT * FROM ' + table)], key=repr)
                    for table in [*tables, 'audit_events']}
    before = snapshot()
    with synthetic_stage(rework1_parent_data(side, embedded), receipt['run_id']) as invalid:
        assert invalid.read()['validation']['coverage_qualified']
        with pytest.raises(PromotionError, match='eligible'):
            promote(app, invalid)
    assert snapshot() == before


@pytest.mark.parametrize('phase', ['source', 'entities', 'history', 'head', 'receipt'])
def test_injected_failure_rolls_back_everything(app, synthetic_stage, phase):
    from orbitflow.integrations.unms.sync import promote
    def fail(at):
        if at == phase:
            raise OSError('synthetic failure')
    with synthetic_stage() as stage:
        with pytest.raises(OSError):
            promote(app, stage, fault=fail)
    with app.engine.connect() as c:
        for table in ('unms_sources', 'unms_runs', 'unms_heads', 'unms_sites', 'unms_devices', 'unms_history', 'unms_presence'):
            assert c.exec_driver_sql('SELECT COUNT(*) FROM ' + table).scalar() == 0
