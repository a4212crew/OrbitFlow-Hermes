"""Explicit address ownership and sanitized attempt history; no legacy backfill."""
from alembic import op

revision = '0002_identity_attempts'
down_revision = '0001_foundation'
branch_labels = None
depends_on = None


def upgrade():
    connection = op.get_bind()
    connection.exec_driver_sql('CREATE TABLE device_addresses (management_ip TEXT PRIMARY KEY, device_id TEXT NOT NULL REFERENCES devices(device_id), observed_at TEXT NOT NULL)')
    connection.exec_driver_sql("CREATE TABLE inventory_attempts (attempt_id INTEGER PRIMARY KEY, management_ip TEXT NOT NULL, device_id TEXT REFERENCES devices(device_id), attempted_at TEXT NOT NULL, status TEXT NOT NULL, error_code TEXT NOT NULL)")


def downgrade():
    raise RuntimeError('Restore an operator-validated database backup to downgrade')
