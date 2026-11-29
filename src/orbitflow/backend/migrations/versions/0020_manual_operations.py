"""Secret-free manual execution intents and durable lifecycle journal."""
from alembic import op
revision = '0020_manual_operations'
down_revision = '0019_observation_schema'
branch_labels = depends_on = None


def upgrade():
    c = op.get_bind()
    c.exec_driver_sql("""CREATE TABLE manual_operations (
        operation_id TEXT PRIMARY KEY, actor_id TEXT NOT NULL, summary_digest TEXT NOT NULL,
        summary TEXT NOT NULL, state TEXT NOT NULL CHECK(state IN
        ('awaiting_confirmation','running','completed','partial','unknown','cancelled')),
        cancellation_requested INTEGER NOT NULL DEFAULT 0, run_path TEXT,
        created_at TEXT NOT NULL, updated_at TEXT NOT NULL, expires_at TEXT NOT NULL)""")
    c.exec_driver_sql('CREATE TABLE manual_operation_events (event_id INTEGER PRIMARY KEY AUTOINCREMENT, operation_id TEXT NOT NULL REFERENCES manual_operations(operation_id), state TEXT NOT NULL, created_at TEXT NOT NULL)')
    c.exec_driver_sql("CREATE TRIGGER manual_operation_created AFTER INSERT ON manual_operations BEGIN INSERT INTO manual_operation_events(operation_id,state,created_at) VALUES (NEW.operation_id,NEW.state,NEW.updated_at); END")
    c.exec_driver_sql("CREATE TRIGGER manual_operation_updated AFTER UPDATE OF state ON manual_operations WHEN OLD.state!=NEW.state BEGIN INSERT INTO manual_operation_events(operation_id,state,created_at) VALUES (NEW.operation_id,NEW.state,NEW.updated_at); END")


def downgrade():
    raise RuntimeError('Restore an operator-validated backup to downgrade')
