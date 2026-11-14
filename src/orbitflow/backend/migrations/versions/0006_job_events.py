"""Durable reconnectable inventory job lifecycle events."""
from alembic import op
revision = '0006_job_events'
down_revision = '0005_job_outcomes'
branch_labels = depends_on = None


def upgrade():
    connection = op.get_bind()
    connection.exec_driver_sql('CREATE TABLE inventory_job_events (event_id INTEGER PRIMARY KEY AUTOINCREMENT, job_id TEXT NOT NULL REFERENCES inventory_jobs(job_id), kind TEXT NOT NULL, state TEXT NOT NULL, completed INTEGER NOT NULL, succeeded INTEGER NOT NULL, created_at TEXT NOT NULL)')
    connection.exec_driver_sql('CREATE INDEX inventory_job_events_lookup ON inventory_job_events(job_id, event_id)')
    # Existing jobs gain a truthful migration checkpoint, without inventing history.
    connection.exec_driver_sql("INSERT INTO inventory_job_events(job_id,kind,state,completed,succeeded,created_at) SELECT j.job_id,'checkpoint',j.state,(SELECT count(*) FROM inventory_job_outcomes o WHERE o.job_id=j.job_id),(SELECT count(*) FROM inventory_job_outcomes o WHERE o.job_id=j.job_id AND o.status='refreshed'),strftime('%Y-%m-%dT%H:%M:%fZ','now') FROM inventory_jobs j")
    for name, operation, kind in [('created', 'INSERT', 'accepted'), ('state', 'UPDATE OF state', 'state')]:
        connection.exec_driver_sql(f"""CREATE TRIGGER inventory_job_event_{name} AFTER {operation} ON inventory_jobs BEGIN
        INSERT INTO inventory_job_events(job_id,kind,state,completed,succeeded,created_at)
        SELECT NEW.job_id,'{kind}',NEW.state,
        (SELECT count(*) FROM inventory_job_outcomes WHERE job_id=NEW.job_id),
        (SELECT count(*) FROM inventory_job_outcomes WHERE job_id=NEW.job_id AND status='refreshed'),
        strftime('%Y-%m-%dT%H:%M:%fZ','now'); END""")
    connection.exec_driver_sql("""CREATE TRIGGER inventory_job_event_outcome AFTER INSERT ON inventory_job_outcomes BEGIN
    INSERT INTO inventory_job_events(job_id,kind,state,completed,succeeded,created_at)
    SELECT NEW.job_id,'outcome',state,
    (SELECT count(*) FROM inventory_job_outcomes WHERE job_id=NEW.job_id),
    (SELECT count(*) FROM inventory_job_outcomes WHERE job_id=NEW.job_id AND status='refreshed'),
    strftime('%Y-%m-%dT%H:%M:%fZ','now') FROM inventory_jobs WHERE job_id=NEW.job_id; END""")


def downgrade():
    raise RuntimeError('Restore an operator-validated backup to downgrade')
