"""Protected backup references; configuration contents stay on the filesystem."""
from alembic import op
revision='0022_backup_metadata'
down_revision='0021_compliance_assessments'
branch_labels=depends_on=None


def upgrade():
    op.get_bind().exec_driver_sql('''CREATE TABLE configuration_backups (
        backup_id TEXT PRIMARY KEY, run_id TEXT NOT NULL, position INTEGER NOT NULL,
        device_id TEXT NOT NULL REFERENCES devices(device_id), observed_at TEXT NOT NULL,
        path TEXT NOT NULL, sha256 TEXT NOT NULL, size_bytes INTEGER NOT NULL,
        UNIQUE(run_id,position))''')


def downgrade():
    raise RuntimeError('Restore an operator-validated backup to downgrade')
