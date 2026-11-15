"""Protected immutable plan metadata and versioned non-executing review intent."""
from alembic import op
revision='0014_configuration_plans'
down_revision='0013_run_retention'
branch_labels=depends_on=None


def upgrade():
    c=op.get_bind()
    c.exec_driver_sql('CREATE TABLE configuration_plans (plan_id TEXT PRIMARY KEY,actor_id TEXT NOT NULL,digest TEXT NOT NULL,path TEXT NOT NULL UNIQUE,source_run_id TEXT REFERENCES retained_runs(run_id),version INTEGER NOT NULL DEFAULT 0,created_at TEXT NOT NULL)')
    c.exec_driver_sql('CREATE TABLE configuration_reviews (plan_id TEXT NOT NULL REFERENCES configuration_plans(plan_id),version INTEGER NOT NULL,actor_id TEXT NOT NULL,decisions TEXT NOT NULL,digest TEXT NOT NULL,created_at TEXT NOT NULL,PRIMARY KEY(plan_id,version))')


def downgrade():
    raise RuntimeError('Restore an operator-validated backup to downgrade')
