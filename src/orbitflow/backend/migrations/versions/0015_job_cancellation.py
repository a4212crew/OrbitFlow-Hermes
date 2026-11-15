"""Durable cooperative cancellation, preserving job children and event history."""
from alembic import op
revision='0015_job_cancellation'
down_revision='0014_configuration_plans'
branch_labels=depends_on=None


def upgrade():
    c=op.get_bind()
    # Insert restored parent rows after rename so deferred FK counters resolve.
    c.exec_driver_sql('PRAGMA defer_foreign_keys=ON')
    triggers=c.exec_driver_sql("SELECT name,sql FROM sqlite_master WHERE type='trigger' AND (tbl_name='inventory_jobs' OR tbl_name='inventory_job_outcomes')").all()
    for name,_ in triggers:
        if name not in {'inventory_job_event_created','inventory_job_event_state','inventory_job_event_outcome'}:raise RuntimeError('Unknown job trigger; migration requires review')
        c.exec_driver_sql('DROP TRIGGER '+name)
    c.exec_driver_sql('CREATE TEMP TABLE saved_jobs AS SELECT * FROM inventory_jobs')
    c.exec_driver_sql("CREATE TABLE inventory_jobs_new (job_id TEXT PRIMARY KEY,actor_id TEXT NOT NULL,targets TEXT NOT NULL,state TEXT NOT NULL CHECK(state IN ('queued','running','completed','partial','failed','interrupted','cancelled')),run_path TEXT,created_at TEXT NOT NULL,error_category TEXT)")
    c.exec_driver_sql('DROP TABLE inventory_jobs')
    c.exec_driver_sql('ALTER TABLE inventory_jobs_new RENAME TO inventory_jobs')
    c.exec_driver_sql('INSERT INTO inventory_jobs SELECT * FROM saved_jobs')
    c.exec_driver_sql('DROP TABLE saved_jobs')
    for _,sql in triggers:c.exec_driver_sql(sql)
    c.exec_driver_sql('CREATE TABLE job_cancellations (job_id TEXT PRIMARY KEY REFERENCES inventory_jobs(job_id),actor_id TEXT NOT NULL,requested_at TEXT NOT NULL)')


def downgrade():
    raise RuntimeError('Restore an operator-validated backup to downgrade')
