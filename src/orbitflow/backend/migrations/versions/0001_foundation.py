"""Initial empty backend foundation. No historical backfill.

Revision ID: 0001_foundation
Revises: none
"""
from alembic import op

revision = '0001_foundation'
down_revision = None
branch_labels = None
depends_on = None


DDL = (
    "CREATE TABLE IF NOT EXISTS schema_version (version INTEGER PRIMARY KEY)",
    "CREATE TABLE IF NOT EXISTS devices (device_id TEXT PRIMARY KEY, facts TEXT NOT NULL)",
    "CREATE TABLE IF NOT EXISTS identity_events (event_id INTEGER PRIMARY KEY, device_id TEXT NOT NULL, category TEXT NOT NULL)",
    "CREATE TABLE IF NOT EXISTS observations (device_id TEXT NOT NULL REFERENCES devices(device_id), capability TEXT NOT NULL, scope TEXT NOT NULL, generation TEXT NOT NULL, run_id TEXT NOT NULL, facts TEXT NOT NULL, PRIMARY KEY(device_id, capability, scope))",
    "CREATE TABLE IF NOT EXISTS observation_attempts (device_id TEXT NOT NULL REFERENCES devices(device_id), capability TEXT NOT NULL, scope TEXT NOT NULL, attempted_at TEXT NOT NULL, status TEXT NOT NULL, PRIMARY KEY(device_id, capability, scope))",
    "CREATE TABLE IF NOT EXISTS projection_checkpoints (run_id TEXT NOT NULL, device_id TEXT NOT NULL, capability TEXT NOT NULL, scope TEXT NOT NULL, generation TEXT NOT NULL, disposition TEXT NOT NULL, PRIMARY KEY(run_id, device_id, capability, scope, generation))",
    "CREATE TABLE IF NOT EXISTS users (user_id TEXT PRIMARY KEY, username TEXT NOT NULL UNIQUE, password_hash TEXT NOT NULL, role TEXT NOT NULL CHECK(role IN ('admin','operator','viewer')), disabled INTEGER NOT NULL DEFAULT 0)",
    "CREATE TABLE IF NOT EXISTS login_attempts (account_key TEXT PRIMARY KEY, window_start REAL NOT NULL, attempts INTEGER NOT NULL)",
    "CREATE TABLE IF NOT EXISTS sessions (token_hash TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(user_id), csrf_hash TEXT NOT NULL, expires_at REAL NOT NULL)",
    "CREATE TABLE IF NOT EXISTS audit_events (event_id INTEGER PRIMARY KEY, occurred_at TEXT NOT NULL, actor_id TEXT NOT NULL, action TEXT NOT NULL, resource_id TEXT NOT NULL, result TEXT NOT NULL)",
)


def upgrade():
    connection = op.get_bind()
    for statement in DDL:
        connection.exec_driver_sql(statement)
    connection.exec_driver_sql('INSERT OR IGNORE INTO schema_version VALUES (?)', (1,))


def downgrade():
    # No destructive implicit downgrade of observed state or protected audit.
    raise RuntimeError('Restore an operator-validated database backup to downgrade')
