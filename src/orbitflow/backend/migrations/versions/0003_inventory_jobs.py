"""Durable inventory jobs; sanitized target references only."""
from alembic import op
revision = '0003_inventory_jobs'
down_revision = '0002_identity_attempts'
branch_labels = depends_on = None


def upgrade():
    op.get_bind().exec_driver_sql("CREATE TABLE inventory_jobs (job_id TEXT PRIMARY KEY, actor_id TEXT NOT NULL, targets TEXT NOT NULL, state TEXT NOT NULL CHECK(state IN ('queued','running','completed','failed','interrupted')), run_path TEXT, created_at TEXT NOT NULL)")


def downgrade():
    raise RuntimeError('Restore an operator-validated backup to downgrade')
