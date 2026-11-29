"""Immutable v1 plans and cross-store signed approval receipts."""
from alembic import op
revision='0023_legacy_approvals'
down_revision='0022_backup_metadata'
branch_labels=depends_on=None


def upgrade():
    c=op.get_bind()
    c.exec_driver_sql('CREATE TABLE legacy_configuration_plans (plan_id TEXT PRIMARY KEY,actor_id TEXT NOT NULL,digest TEXT NOT NULL,path TEXT NOT NULL,created_at TEXT NOT NULL)')
    c.exec_driver_sql("CREATE TABLE legacy_approval_operations (operation_id TEXT PRIMARY KEY,plan_id TEXT NOT NULL REFERENCES legacy_configuration_plans(plan_id),actor_id TEXT NOT NULL,digest TEXT NOT NULL,decision TEXT NOT NULL,expires_at TEXT,state TEXT NOT NULL CHECK(state IN ('pending','completed')),created_at TEXT NOT NULL)")


def downgrade():
    raise RuntimeError('Restore an operator-validated backup to downgrade')
