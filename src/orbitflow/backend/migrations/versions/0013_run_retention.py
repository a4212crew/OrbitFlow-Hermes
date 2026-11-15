"""CLI provenance, protected retention and durable cleanup/export journals."""
from alembic import op

revision='0013_run_retention'
down_revision='0012_retained_runs'
branch_labels=depends_on=None


def upgrade():
    c=op.get_bind()
    c.exec_driver_sql('CREATE TABLE retained_runs_new (run_id TEXT PRIMARY KEY, source_job_id TEXT UNIQUE REFERENCES inventory_jobs(job_id), task TEXT NOT NULL, path TEXT NOT NULL UNIQUE, state TEXT NOT NULL, projection_state TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, source_run_id TEXT NOT NULL, origin TEXT NOT NULL, protected INTEGER NOT NULL, deleted_at TEXT, cleanup_operation_id TEXT)')
    c.exec_driver_sql("INSERT INTO retained_runs_new SELECT *,run_id,'backend',0,NULL,NULL FROM retained_runs")
    c.exec_driver_sql('DROP TABLE retained_runs')
    c.exec_driver_sql('ALTER TABLE retained_runs_new RENAME TO retained_runs')
    c.exec_driver_sql('CREATE INDEX retained_runs_history ON retained_runs(created_at,run_id)')
    c.exec_driver_sql('CREATE TABLE run_dependencies (run_id TEXT NOT NULL REFERENCES retained_runs(run_id), dependency_id TEXT NOT NULL, PRIMARY KEY(run_id,dependency_id))')
    c.exec_driver_sql('CREATE TABLE run_cleanup_operations (operation_id TEXT PRIMARY KEY,actor_id TEXT NOT NULL,selection TEXT NOT NULL,digest TEXT NOT NULL,expires_at REAL NOT NULL,state TEXT NOT NULL)')
    c.exec_driver_sql('CREATE TABLE run_cleanup_results (operation_id TEXT NOT NULL REFERENCES run_cleanup_operations(operation_id),run_id TEXT NOT NULL REFERENCES retained_runs(run_id),status TEXT NOT NULL,reason TEXT NOT NULL,PRIMARY KEY(operation_id,run_id))')
    c.exec_driver_sql('CREATE TABLE run_exports (export_id TEXT PRIMARY KEY,run_id TEXT NOT NULL REFERENCES retained_runs(run_id),actor_id TEXT NOT NULL,path TEXT NOT NULL UNIQUE,state TEXT NOT NULL,digest TEXT,size_bytes INTEGER,created_at TEXT NOT NULL)')


def downgrade():
    raise RuntimeError('Restore an operator-validated backup to downgrade')
