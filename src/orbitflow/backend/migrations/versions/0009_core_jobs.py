"""Core capability requests and per-capability durable job outcomes."""
from alembic import op

revision = '0009_core_jobs'
down_revision = '0008_device_groups'
branch_labels = depends_on = None


def upgrade():
    connection = op.get_bind()
    connection.exec_driver_sql('CREATE TABLE core_job_requests (job_id TEXT PRIMARY KEY REFERENCES inventory_jobs(job_id), selection TEXT NOT NULL, collection_complete INTEGER NOT NULL DEFAULT 0)')
    connection.exec_driver_sql('CREATE TABLE job_capability_outcomes (job_id TEXT NOT NULL REFERENCES inventory_jobs(job_id), position INTEGER NOT NULL, management_ip TEXT NOT NULL, device_id TEXT, capability TEXT NOT NULL, scope TEXT, status TEXT NOT NULL, projection_status TEXT NOT NULL, PRIMARY KEY(job_id,position,capability))')


def downgrade():
    raise RuntimeError('Restore an operator-validated backup to downgrade')
