"""Producer-owned protected roots and audited immutable artifact snapshots."""
from alembic import op
revision='0025_protected_artifacts'
down_revision='0024_backup_attempts'
branch_labels=depends_on=None


def upgrade():
    c=op.get_bind()
    c.exec_driver_sql('CREATE TABLE protected_artifact_roots (run_id TEXT NOT NULL REFERENCES retained_runs(run_id),kind TEXT NOT NULL,path TEXT NOT NULL UNIQUE,PRIMARY KEY(run_id,kind))')
    c.exec_driver_sql('CREATE TABLE protected_artifacts (artifact_id TEXT PRIMARY KEY,run_id TEXT NOT NULL,kind TEXT NOT NULL,name TEXT NOT NULL,sha256 TEXT NOT NULL,size_bytes INTEGER NOT NULL,available INTEGER NOT NULL,FOREIGN KEY(run_id,kind) REFERENCES protected_artifact_roots(run_id,kind),UNIQUE(run_id,kind,name))')


def downgrade():
    raise RuntimeError('Restore an operator-validated backup to downgrade')
