"""Source totals/command provenance for normalized saved MAC captures."""
from alembic import op

revision = '0010_mac_metadata'
down_revision = '0009_core_jobs'
branch_labels = depends_on = None


def upgrade():
    op.get_bind().exec_driver_sql('CREATE TABLE mac_snapshot_metadata (device_id TEXT NOT NULL REFERENCES devices(device_id), scope TEXT NOT NULL, generation TEXT NOT NULL, run_id TEXT NOT NULL, metadata TEXT NOT NULL, PRIMARY KEY(device_id,scope))')


def downgrade():
    raise RuntimeError('Restore an operator-validated backup to downgrade')
