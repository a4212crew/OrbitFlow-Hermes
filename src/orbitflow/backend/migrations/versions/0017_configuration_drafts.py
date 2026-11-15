"""Validated immutable input draft versions, separate from review authority."""
from alembic import op
revision='0017_configuration_drafts'
down_revision='0016_configuration_operations'
branch_labels=depends_on=None


def upgrade():
    c=op.get_bind()
    c.exec_driver_sql('CREATE INDEX configuration_operations_queue ON configuration_operations(state,created_at,operation_id)')
    c.exec_driver_sql('CREATE INDEX configuration_operation_event_lookup ON configuration_operation_events(operation_id,event_id)')
    c.exec_driver_sql('CREATE INDEX inventory_jobs_queue ON inventory_jobs(state,created_at,job_id)')
    c.exec_driver_sql('CREATE TABLE configuration_drafts (draft_id TEXT PRIMARY KEY,actor_id TEXT NOT NULL,version INTEGER NOT NULL,created_at TEXT NOT NULL,updated_at TEXT NOT NULL)')
    c.exec_driver_sql('CREATE TABLE configuration_draft_versions (draft_id TEXT NOT NULL REFERENCES configuration_drafts(draft_id),version INTEGER NOT NULL,request_digest TEXT NOT NULL,path TEXT NOT NULL UNIQUE,PRIMARY KEY(draft_id,version))')


def downgrade():
    raise RuntimeError('Restore an operator-validated backup to downgrade')
