"""Durable read-only observation requests bound to immutable draft versions."""
from alembic import op
revision='0018_configuration_observation_jobs'
down_revision='0017_configuration_drafts'
branch_labels=depends_on=None


def upgrade():
    c=op.get_bind()
    c.exec_driver_sql("CREATE TABLE configuration_observation_jobs (job_id TEXT PRIMARY KEY,draft_id TEXT NOT NULL REFERENCES configuration_drafts(draft_id),version INTEGER NOT NULL,requested INTEGER NOT NULL,actor_id TEXT NOT NULL,state TEXT NOT NULL CHECK(state IN ('queued','running','completed','partial','failed','interrupted','cancelled')),run_path TEXT,cancellation_requested INTEGER NOT NULL DEFAULT 0,created_at TEXT NOT NULL,updated_at TEXT NOT NULL,FOREIGN KEY(draft_id,version) REFERENCES configuration_draft_versions(draft_id,version))")
    c.exec_driver_sql('CREATE INDEX configuration_observation_queue ON configuration_observation_jobs(state,created_at,job_id)')
    c.exec_driver_sql('CREATE TABLE configuration_observation_keys (actor_id TEXT NOT NULL,key_digest TEXT NOT NULL,job_id TEXT NOT NULL REFERENCES configuration_observation_jobs(job_id),PRIMARY KEY(actor_id,key_digest))')
    c.exec_driver_sql('CREATE TABLE configuration_observation_outcomes (job_id TEXT NOT NULL REFERENCES configuration_observation_jobs(job_id),position INTEGER NOT NULL,management_ip TEXT NOT NULL,status TEXT NOT NULL,PRIMARY KEY(job_id,position))')
    create_events(c)


def create_events(c):
    c.exec_driver_sql('CREATE TABLE configuration_observation_events (event_id INTEGER PRIMARY KEY AUTOINCREMENT,job_id TEXT NOT NULL REFERENCES configuration_observation_jobs(job_id),kind TEXT NOT NULL,state TEXT NOT NULL,completed INTEGER NOT NULL,succeeded INTEGER NOT NULL,created_at TEXT NOT NULL)')
    c.exec_driver_sql('CREATE INDEX configuration_observation_event_lookup ON configuration_observation_events(job_id,event_id)')
    for name,operation,kind in [('created','INSERT','accepted'),('state','UPDATE OF state','state')]:
        c.exec_driver_sql(f"""CREATE TRIGGER configuration_observation_event_{name} AFTER {operation} ON configuration_observation_jobs BEGIN
        INSERT INTO configuration_observation_events(job_id,kind,state,completed,succeeded,created_at)
        SELECT NEW.job_id,'{kind}',NEW.state,(SELECT count(*) FROM configuration_observation_outcomes WHERE job_id=NEW.job_id),
        (SELECT count(*) FROM configuration_observation_outcomes WHERE job_id=NEW.job_id AND status='success'),NEW.updated_at; END""")
    c.exec_driver_sql("""CREATE TRIGGER configuration_observation_event_outcome AFTER INSERT ON configuration_observation_outcomes BEGIN
    INSERT INTO configuration_observation_events(job_id,kind,state,completed,succeeded,created_at)
    SELECT NEW.job_id,'outcome',state,(SELECT count(*) FROM configuration_observation_outcomes WHERE job_id=NEW.job_id),
    (SELECT count(*) FROM configuration_observation_outcomes WHERE job_id=NEW.job_id AND status='success'),strftime('%Y-%m-%dT%H:%M:%fZ','now')
    FROM configuration_observation_jobs WHERE job_id=NEW.job_id; END""")


def downgrade():
    raise RuntimeError('Restore an operator-validated backup to downgrade')
