"""Actor-scoped durable inventory submission receipts; no raw client keys."""
from alembic import op

revision = '0007_submission_keys'
down_revision = '0006_job_events'
branch_labels = depends_on = None


def upgrade():
    op.get_bind().exec_driver_sql('CREATE TABLE inventory_submission_keys (actor_id TEXT NOT NULL, key_digest TEXT NOT NULL, job_id TEXT NOT NULL REFERENCES inventory_jobs(job_id), PRIMARY KEY(actor_id, key_digest))')


def downgrade():
    raise RuntimeError('Restore an operator-validated backup to downgrade')
