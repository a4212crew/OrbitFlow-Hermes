"""Live database authorization and transactional account/device-group administration.

Roles are a closed permission set: admin administers all resources, operator
reads scoped observations and queues scoped refreshes, viewer reads scoped state.
Group membership never grants administration or configuration execution authority.
"""
from uuid import uuid4

from .security import audit, hash_password


class AdministrationConflict(ValueError):
    """An administration request would remove the last enabled administrator."""


class AccessPolicy:
    def __init__(self, database):
        self.database = database

    def allows(self, actor_id, *, device_id=None, management_ip=None, refresh=False):
        """Check current roles/groups and current address ownership, never history."""
        with self.database.engine.connect() as connection:
            actor = connection.exec_driver_sql('SELECT role,disabled FROM users WHERE user_id=?', (actor_id,)).first()
            if actor is None or actor[1] or (refresh and actor[0] not in {'admin', 'operator'}):
                return False
            if actor[0] == 'admin':
                return True
            if management_ip is not None:
                owner = connection.exec_driver_sql('SELECT device_id FROM device_addresses WHERE management_ip=?', (management_ip,)).first()
                if owner is None:
                    return False
                device_id = owner[0]
            return connection.exec_driver_sql('SELECT 1 FROM group_users u JOIN group_devices d ON u.group_id=d.group_id WHERE u.user_id=? AND d.device_id=? LIMIT 1',
                                              (actor_id, device_id)).first() is not None

    def job_allowed(self, actor_id, job_id):
        """An operator can inspect only owned jobs with currently authorized targets."""
        import json
        with self.database.engine.connect() as connection:
            row = connection.exec_driver_sql('SELECT actor_id,targets FROM inventory_jobs WHERE job_id=?', (job_id,)).first()
            actor = connection.exec_driver_sql('SELECT role,disabled FROM users WHERE user_id=?', (actor_id,)).first()
        if actor is None or actor[1] or row is None:
            return False
        if actor[0] == 'admin':
            return True
        return row[0] == actor_id and all(self.allows(actor_id, management_ip=ip, refresh=True) for ip in json.loads(row[1]))


class Administration:
    def __init__(self, database):
        self.database = database

    @staticmethod
    def _admin(connection, actor_id):
        row = connection.exec_driver_sql('SELECT role,disabled FROM users WHERE user_id=?', (actor_id,)).first()
        if row is None or row[0] != 'admin' or row[1]:
            raise PermissionError('Administrator permission required')

    def users(self):
        with self.database.engine.connect() as connection:
            return [dict(row._mapping) for row in connection.exec_driver_sql('SELECT user_id,username,role,disabled FROM users ORDER BY username')]

    def page(self,actor_id,kind,limit=100,offset=0):
        if kind not in {'users','groups'} or type(limit) is not int or not 1<=limit<=500 or type(offset) is not int or not 0<=offset<=2147483647:
            raise ValueError('Invalid administration page')
        with self.database.engine.connect() as c:
            c.exec_driver_sql('BEGIN')
            self._admin(c,actor_id)
            table='users' if kind=='users' else 'device_groups'
            total=c.exec_driver_sql('SELECT count(*) FROM '+table).scalar_one()
            if kind=='users':
                rows=c.exec_driver_sql('SELECT user_id,username,role,disabled FROM users ORDER BY username,user_id LIMIT ? OFFSET ?',(limit,offset)).all()
                items=[dict(row._mapping) for row in rows]
            else:
                rows=c.exec_driver_sql('SELECT group_id,name FROM device_groups ORDER BY name,group_id LIMIT ? OFFSET ?',(limit,offset)).all()
                items=[]
                for group_id,name in rows:
                    users=list(c.exec_driver_sql('SELECT user_id FROM group_users WHERE group_id=? ORDER BY user_id',(group_id,)).scalars())
                    devices=list(c.exec_driver_sql('SELECT device_id FROM group_devices WHERE group_id=? ORDER BY device_id',(group_id,)).scalars())
                    items.append(dict(group_id=group_id,name=name,user_ids=users,device_ids=devices))
        return dict(items=items,total=total,limit=limit,offset=offset)

    def put_user(self, actor_id, username, role, disabled=False, password=None):
        """Create/update an account and audit atomically; invalidate changed sessions.

        Existing password hashes are never returned. Last enabled admin survives
        concurrent disable/demotion. Password change requires a fresh login.
        """
        if (not username.isascii() or not username.replace('_', '').replace('-', '').isalnum()
                or not 1 <= len(username) <= 64 or role not in {'admin','operator','viewer'} or type(disabled) is not bool):
            raise ValueError('Invalid account')
        password_hash = hash_password(password) if password is not None else None
        with self.database.transaction() as connection:
            self._admin(connection, actor_id)
            previous = connection.exec_driver_sql('SELECT user_id,role,disabled FROM users WHERE username=?', (username,)).first()
            if previous is None:
                if password_hash is None:
                    raise ValueError('New account requires a password')
                user_id = str(uuid4())
                connection.exec_driver_sql('INSERT INTO users VALUES (?,?,?,?,?)', (user_id,username,password_hash,role,int(disabled)))
            else:
                user_id = previous[0]
                if previous[1] == 'admin' and not previous[2] and (role != 'admin' or disabled):
                    if connection.exec_driver_sql("SELECT count(*) FROM users WHERE role='admin' AND disabled=0").scalar_one() <= 1:
                        raise AdministrationConflict('At least one enabled administrator is required')
                connection.exec_driver_sql('UPDATE users SET role=?,disabled=? WHERE user_id=?', (role,int(disabled),user_id))
                if password_hash is not None:
                    connection.exec_driver_sql('UPDATE users SET password_hash=? WHERE user_id=?', (password_hash,user_id))
                if password_hash is not None or role != previous[1] or disabled != bool(previous[2]):
                    connection.exec_driver_sql('DELETE FROM sessions WHERE user_id=?', (user_id,))
            audit(connection, actor_id, 'account_updated', user_id)
        return {'user_id':user_id,'username':username,'role':role,'disabled':disabled}

    def groups(self):
        with self.database.engine.connect() as connection:
            connection.exec_driver_sql('BEGIN')
            result = []
            for row in connection.exec_driver_sql('SELECT group_id,name FROM device_groups ORDER BY name'):
                group = dict(row._mapping)
                for key, table, column in [('user_ids','group_users','user_id'),('device_ids','group_devices','device_id')]:
                    group[key] = list(connection.exec_driver_sql(f'SELECT {column} FROM {table} WHERE group_id=? ORDER BY {column}', (group['group_id'],)).scalars())
                result.append(group)
            return result

    def put_group(self, actor_id, name, user_ids, device_ids):
        """Replace explicit grants, auditing even empty revocation in one transaction."""
        if not name.isascii() or not name.replace('_','').replace('-','').isalnum() or not 1 <= len(name) <= 64:
            raise ValueError('Invalid group name')
        if len(user_ids) > 1000 or len(device_ids) > 1500 or len(set(user_ids)) != len(user_ids) or len(set(device_ids)) != len(device_ids):
            raise ValueError('Invalid group members')
        with self.database.transaction() as connection:
            self._admin(connection, actor_id)
            for table, column, values in [('users','user_id',user_ids),('devices','device_id',device_ids)]:
                for value in values:
                    if connection.exec_driver_sql(f'SELECT 1 FROM {table} WHERE {column}=?', (value,)).first() is None:
                        raise ValueError('Unknown group member')
            group_id = connection.exec_driver_sql('SELECT group_id FROM device_groups WHERE name=?', (name,)).scalar_one_or_none()
            if group_id is None:
                group_id = str(uuid4())
                connection.exec_driver_sql('INSERT INTO device_groups VALUES (?,?)', (group_id,name))
            for table, column, values in [('group_users','user_id',user_ids),('group_devices','device_id',device_ids)]:
                connection.exec_driver_sql(f'DELETE FROM {table} WHERE group_id=?', (group_id,))
                for value in values:
                    connection.exec_driver_sql(f'INSERT INTO {table} VALUES (?,?)', (group_id,value))
            audit(connection, actor_id, 'device_group_updated', group_id)
        return {'group_id':group_id,'name':name,'user_ids':sorted(user_ids),'device_ids':sorted(device_ids)}
