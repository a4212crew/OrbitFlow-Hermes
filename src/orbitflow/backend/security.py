"""Local account/session primitives. Secrets are only stored as salted hashes."""
import hashlib
import hmac
import secrets
import time
from datetime import datetime, timezone
from uuid import uuid4


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def hash_password(password):
    if not 12 <= len(password) <= 1024:
        raise ValueError('Password must contain 12 to 1024 characters')
    salt = secrets.token_hex(16)
    value = hashlib.pbkdf2_hmac('sha256', password.encode(), bytes.fromhex(salt), 600_000).hex()
    return f'pbkdf2_sha256$600000${salt}${value}'


def verify_password(password, encoded):
    _, rounds, salt, expected = encoded.split('$')
    actual = hashlib.pbkdf2_hmac('sha256', password.encode(), bytes.fromhex(salt), int(rounds)).hex()
    return hmac.compare_digest(actual, expected)


def audit(connection, actor_id, action, resource_id, result='success'):
    """Call inside the protected mutation's transaction; failure rolls it back."""
    connection.exec_driver_sql(
        'INSERT INTO audit_events(occurred_at, actor_id, action, resource_id, result) VALUES (?, ?, ?, ?, ?)',
        (datetime.now(timezone.utc).isoformat(), actor_id, action, resource_id, result))


def bootstrap(database, username, password):
    """Create the first admin locally, once. No network/bootstrap HTTP route."""
    if not username.isascii() or not username.replace('_', '').replace('-', '').isalnum() or len(username) > 64:
        raise ValueError('Invalid account name')
    password_hash = hash_password(password)
    user_id = str(uuid4())
    with database.transaction() as connection:
        if connection.exec_driver_sql('SELECT count(*) FROM users').scalar_one():
            raise ValueError('Bootstrap already completed')
        connection.exec_driver_sql('INSERT INTO users(user_id, username, password_hash, role) VALUES (?, ?, ?, ?)',
                                   (user_id, username, password_hash, 'admin'))
        audit(connection, user_id, 'bootstrap', user_id)
    return user_id


class Accounts:
    def __init__(self, database):
        self.database = database
        # Equal expensive verification for unknown names, never a hard-coded credential.
        self.dummy_hash = hash_password(secrets.token_urlsafe(32))

    def login(self, username, password):
        with self.database.transaction() as connection:
            key, now = digest(username), time.time()
            attempt = connection.exec_driver_sql('SELECT window_start, attempts FROM login_attempts WHERE account_key=?', (key,)).first()
            count = attempt[1] if attempt and now - attempt[0] < 60 else 0
            start = attempt[0] if count else now
            if count >= 5:
                audit(connection, '-', 'login_throttled', '-', 'rejected')
                return None
            connection.exec_driver_sql('INSERT INTO login_attempts VALUES (?, ?, ?) ON CONFLICT(account_key) DO UPDATE SET window_start=excluded.window_start, attempts=excluded.attempts', (key, start, count + 1))
            row = connection.exec_driver_sql('SELECT user_id, password_hash, disabled FROM users WHERE username=?', (username,)).first()
            valid = verify_password(password, row[1] if row else self.dummy_hash)
            if not row or not valid or row[2]:
                audit(connection, '-', 'login', '-', 'rejected')
                return None
            token, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
            connection.exec_driver_sql('INSERT INTO sessions VALUES (?, ?, ?, ?)',
                                       (digest(token), row[0], digest(csrf), time.time() + 28800))
            audit(connection, row[0], 'login', row[0])
            return token, csrf

    def resolve(self, token):
        with self.database.engine.connect() as connection:
            row = connection.exec_driver_sql(
                'SELECT u.user_id, u.role, s.csrf_hash FROM sessions s JOIN users u ON s.user_id=u.user_id '
                'WHERE s.token_hash=? AND s.expires_at>? AND u.disabled=0', (digest(token), time.time())).first()
            return tuple(row) if row else None

    def logout(self, token, actor_id):
        with self.database.transaction() as connection:
            connection.exec_driver_sql('DELETE FROM sessions WHERE token_hash=?', (digest(token),))
            audit(connection, actor_id, 'logout', actor_id)
