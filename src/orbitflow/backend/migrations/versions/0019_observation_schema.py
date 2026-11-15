"""Normalize early development observation schemas without deleting job history."""
from importlib import import_module
from alembic import op
revision='0019_observation_schema'
down_revision='0018_configuration_observation_jobs'
branch_labels=depends_on=None


def upgrade():
    c=op.get_bind()
    columns={row[1] for row in c.exec_driver_sql('PRAGMA table_info(configuration_observation_jobs)')}
    if 'requested' not in columns and c.exec_driver_sql('SELECT count(*) FROM configuration_observation_jobs').scalar_one():
        raise RuntimeError('Early observation jobs lack target counts; preserve state for explicit operator reconciliation')
    c.exec_driver_sql('PRAGMA defer_foreign_keys=ON')
    triggers=c.exec_driver_sql("SELECT name,sql FROM sqlite_master WHERE type='trigger' AND tbl_name IN ('configuration_observation_jobs','configuration_observation_outcomes')").all()
    allowed={'configuration_observation_event_created','configuration_observation_event_state','configuration_observation_event_outcome'}
    if any(name not in allowed for name,_ in triggers):raise RuntimeError('Unknown observation trigger requires review')
    for name,_ in triggers:c.exec_driver_sql('DROP TRIGGER '+name)
    requested='requested' if 'requested' in columns else '0 AS requested'
    c.exec_driver_sql('CREATE TEMP TABLE saved_observation_jobs AS SELECT job_id,draft_id,version,'+requested+',actor_id,state,run_path,cancellation_requested,created_at,updated_at FROM configuration_observation_jobs')
    c.exec_driver_sql("CREATE TABLE configuration_observation_jobs_new (job_id TEXT PRIMARY KEY,draft_id TEXT NOT NULL REFERENCES configuration_drafts(draft_id),version INTEGER NOT NULL,requested INTEGER NOT NULL,actor_id TEXT NOT NULL,state TEXT NOT NULL CHECK(state IN ('queued','running','completed','partial','failed','interrupted','cancelled')),run_path TEXT,cancellation_requested INTEGER NOT NULL DEFAULT 0,created_at TEXT NOT NULL,updated_at TEXT NOT NULL,FOREIGN KEY(draft_id,version) REFERENCES configuration_draft_versions(draft_id,version))")
    c.exec_driver_sql('DROP TABLE configuration_observation_jobs')
    c.exec_driver_sql('ALTER TABLE configuration_observation_jobs_new RENAME TO configuration_observation_jobs')
    c.exec_driver_sql('INSERT INTO configuration_observation_jobs SELECT * FROM saved_observation_jobs')
    c.exec_driver_sql('DROP TABLE saved_observation_jobs')
    c.exec_driver_sql('CREATE INDEX configuration_observation_queue ON configuration_observation_jobs(state,created_at,job_id)')
    if not c.exec_driver_sql("SELECT 1 FROM sqlite_master WHERE type='table' AND name='configuration_observation_events'").first():
        import_module('orbitflow.backend.migrations.versions.0018_configuration_observation_jobs').create_events(c)
    else:
        if {name for name,_ in triggers}!=allowed:raise RuntimeError('Incomplete observation event schema requires review')
        for _,sql in triggers:c.exec_driver_sql(sql)
    if c.exec_driver_sql('PRAGMA foreign_key_check').first():raise RuntimeError('Observation schema references failed validation')


def downgrade():
    raise RuntimeError('Restore an operator-validated backup to downgrade')
