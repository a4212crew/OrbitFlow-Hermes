"""Central retained backend-run catalog and replay lifecycle."""
from alembic import op

revision = '0012_retained_runs'
down_revision = '0011_vlan_mac'
branch_labels = depends_on = None


def upgrade():
    connection=op.get_bind()
    connection.exec_driver_sql('CREATE TABLE retained_runs (run_id TEXT PRIMARY KEY, source_job_id TEXT NOT NULL UNIQUE REFERENCES inventory_jobs(job_id), task TEXT NOT NULL, path TEXT NOT NULL UNIQUE, state TEXT NOT NULL, projection_state TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL)')
    connection.exec_driver_sql('CREATE INDEX retained_runs_history ON retained_runs(created_at,run_id)')


def downgrade():
    raise RuntimeError('Restore an operator-validated backup to downgrade')
