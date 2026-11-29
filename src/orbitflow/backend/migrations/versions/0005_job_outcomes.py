"""Durable safe inventory job outcomes and partial batch status."""
from alembic import op
revision = '0005_job_outcomes'
down_revision = '0004_workbook'
branch_labels = depends_on = None


def upgrade():
    connection = op.get_bind()
    connection.exec_driver_sql("CREATE TABLE inventory_jobs_new (job_id TEXT PRIMARY KEY, actor_id TEXT NOT NULL, targets TEXT NOT NULL, state TEXT NOT NULL CHECK(state IN ('queued','running','completed','partial','failed','interrupted')), run_path TEXT, created_at TEXT NOT NULL, error_category TEXT)")
    connection.exec_driver_sql('INSERT INTO inventory_jobs_new SELECT *, NULL FROM inventory_jobs')
    connection.exec_driver_sql('DROP TABLE inventory_jobs')
    connection.exec_driver_sql('ALTER TABLE inventory_jobs_new RENAME TO inventory_jobs')
    connection.exec_driver_sql('CREATE TABLE inventory_job_outcomes (job_id TEXT NOT NULL REFERENCES inventory_jobs(job_id), position INTEGER NOT NULL, management_ip TEXT NOT NULL, status TEXT NOT NULL, stage TEXT NOT NULL, error_category TEXT, attempted_at TEXT NOT NULL, PRIMARY KEY(job_id, position))')


def downgrade():
    raise RuntimeError('Restore an operator-validated backup to downgrade')
