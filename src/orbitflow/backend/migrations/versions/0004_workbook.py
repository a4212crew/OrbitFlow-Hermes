"""Credential-free workbook publication journal."""
from alembic import op
revision = '0004_workbook'
down_revision = '0003_inventory_jobs'
branch_labels = depends_on = None


def upgrade():
    op.get_bind().exec_driver_sql("CREATE TABLE workbook_operations (operation_id TEXT PRIMARY KEY, workbook_key TEXT NOT NULL, before_hash TEXT NOT NULL, after_hash TEXT NOT NULL, state TEXT NOT NULL CHECK(state IN ('prepared','completed','aborted')))")


def downgrade():
    raise RuntimeError('Restore an operator-validated backup to downgrade')
