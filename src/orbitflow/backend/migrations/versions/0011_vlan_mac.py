"""Separate source metadata for validated VLAN MAC views."""
from alembic import op

revision = '0011_vlan_mac'
down_revision = '0010_mac_metadata'
branch_labels = depends_on = None


def upgrade():
    op.get_bind().exec_driver_sql('CREATE TABLE vlan_mac_metadata (device_id TEXT NOT NULL REFERENCES devices(device_id), scope TEXT NOT NULL, generation TEXT NOT NULL, run_id TEXT NOT NULL, metadata TEXT NOT NULL, PRIMARY KEY(device_id,scope))')


def downgrade():
    raise RuntimeError('Restore an operator-validated backup to downgrade')
