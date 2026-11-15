"""Durable predefined execution preparation, confirmation and recovery journal."""
from alembic import op
revision='0016_configuration_operations'
down_revision='0015_job_cancellation'
branch_labels=depends_on=None


def upgrade():
    c=op.get_bind()
    c.exec_driver_sql("CREATE TABLE configuration_operations (operation_id TEXT PRIMARY KEY,plan_id TEXT NOT NULL REFERENCES configuration_plans(plan_id),review_version INTEGER NOT NULL,actor_id TEXT NOT NULL,plan_digest TEXT NOT NULL,settings TEXT NOT NULL,state TEXT NOT NULL CHECK(state IN ('preparing','awaiting_confirmation','queued','running','completed','unknown','cancelled','preparation_failed')),reference TEXT,summary_digest TEXT,run_path TEXT,cancellation_requested INTEGER NOT NULL DEFAULT 0,started_at TEXT,created_at TEXT NOT NULL,updated_at TEXT NOT NULL,UNIQUE(plan_id,review_version,actor_id,settings))")
    c.exec_driver_sql('CREATE TABLE configuration_operation_events (event_id INTEGER PRIMARY KEY AUTOINCREMENT,operation_id TEXT NOT NULL REFERENCES configuration_operations(operation_id),state TEXT NOT NULL,created_at TEXT NOT NULL)')
    c.exec_driver_sql("CREATE TRIGGER configuration_operation_created AFTER INSERT ON configuration_operations BEGIN INSERT INTO configuration_operation_events(operation_id,state,created_at) VALUES (NEW.operation_id,NEW.state,NEW.updated_at); END")
    c.exec_driver_sql("CREATE TRIGGER configuration_operation_updated AFTER UPDATE OF state ON configuration_operations WHEN OLD.state!=NEW.state BEGIN INSERT INTO configuration_operation_events(operation_id,state,created_at) VALUES (NEW.operation_id,NEW.state,NEW.updated_at); END")


def downgrade():
    raise RuntimeError('Restore an operator-validated backup to downgrade')
