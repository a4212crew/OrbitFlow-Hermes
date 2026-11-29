"""Explicit saved-device group membership and account scope grants."""
from alembic import op

revision = '0008_device_groups'
down_revision = '0007_submission_keys'
branch_labels = depends_on = None


def upgrade():
    connection = op.get_bind()
    connection.exec_driver_sql('CREATE TABLE device_groups (group_id TEXT PRIMARY KEY, name TEXT NOT NULL UNIQUE)')
    connection.exec_driver_sql('CREATE TABLE group_users (group_id TEXT NOT NULL REFERENCES device_groups(group_id), user_id TEXT NOT NULL REFERENCES users(user_id), PRIMARY KEY(group_id,user_id))')
    connection.exec_driver_sql('CREATE INDEX group_users_account ON group_users(user_id,group_id)')
    connection.exec_driver_sql('CREATE TABLE group_devices (group_id TEXT NOT NULL REFERENCES device_groups(group_id), device_id TEXT NOT NULL REFERENCES devices(device_id), PRIMARY KEY(group_id,device_id))')
    connection.exec_driver_sql('CREATE INDEX group_devices_device ON group_devices(device_id,group_id)')


def downgrade():
    raise RuntimeError('Restore an operator-validated backup to downgrade')
