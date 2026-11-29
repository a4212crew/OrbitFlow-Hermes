"""Policy/evidence-keyed compliance history with replay receipts."""
from alembic import op
revision = '0021_compliance_assessments'
down_revision = '0020_manual_operations'
branch_labels = depends_on = None


def upgrade():
    c = op.get_bind()
    c.exec_driver_sql('''CREATE TABLE compliance_assessments (
        assessment_id TEXT PRIMARY KEY, run_id TEXT NOT NULL, position INTEGER NOT NULL,
        device_id TEXT NOT NULL REFERENCES devices(device_id), policy_id TEXT NOT NULL,
        policy_digest TEXT NOT NULL, evidence_digest TEXT NOT NULL, observed_at TEXT NOT NULL,
        disposition TEXT NOT NULL CHECK(disposition IN ('published','superseded','failed','incomplete')),
        findings TEXT NOT NULL, UNIQUE(run_id,position,policy_digest))''')
    c.exec_driver_sql('CREATE INDEX compliance_device_policy ON compliance_assessments(device_id,policy_id,policy_digest,observed_at,run_id)')


def downgrade():
    raise RuntimeError('Restore an operator-validated backup to downgrade')
