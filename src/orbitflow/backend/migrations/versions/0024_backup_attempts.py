"""Explicit verified-device backup attempt history and replay receipts."""
from alembic import op
revision='0024_backup_attempts'
down_revision='0023_legacy_approvals'
branch_labels=depends_on=None


def upgrade():
    op.get_bind().exec_driver_sql("""CREATE TABLE configuration_backup_attempts (
        run_id TEXT NOT NULL,position INTEGER NOT NULL,device_id TEXT NOT NULL REFERENCES devices(device_id),
        observed_at TEXT NOT NULL,status TEXT NOT NULL CHECK(status IN ('success','failed')),
        stage TEXT NOT NULL,PRIMARY KEY(run_id,position))""")


def downgrade():
    raise RuntimeError('Restore an operator-validated backup to downgrade')
