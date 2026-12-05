"""Serialized workbook administration with durable intent and atomic publication.

The workbook remains the sole credential authority. SQLite records only hashes,
operation IDs and sanitized audit events. A pending intent is reconciled before
another edit; an unrecognized external edit fails closed for operator review.
"""
from contextlib import contextmanager
from hashlib import sha256
from ipaddress import ip_address
import os
from pathlib import Path
import tempfile
from uuid import uuid4

from openpyxl import Workbook, load_workbook
from orbitflow.targets import load_targets, REQUIRED_COLUMNS
from .security import audit


@contextmanager
def workbook_lock(path):
    """Cross-process advisory lock shared by backend workbook readers/writers."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.with_name(path.name + '.lock').open('a+b') as handle:
        if os.name == 'nt':
            import msvcrt
            handle.seek(0)
            handle.write(b'0')
            handle.flush()
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl
            fcntl.flock(handle, fcntl.LOCK_EX)
        try:
            yield
        finally:
            if os.name == 'nt':
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(handle, fcntl.LOCK_UN)


class PublicationUnknown(ValueError):
    """Workbook may be published; reconcile the durable journal before retrying."""


class WorkbookTargets:
    def __init__(self, database, path, *, authorize_actor=None):
        self.database, self.path = database, Path(path)
        self.authorize_actor = authorize_actor
        self.key = sha256(str(self.path.resolve()).encode()).hexdigest()

    def _hash(self):
        return sha256(self.path.read_bytes()).hexdigest() if self.path.exists() else 'absent'

    def _recover(self):
        with self.database.transaction() as connection:
            pending = connection.exec_driver_sql("SELECT operation_id, before_hash, after_hash FROM workbook_operations WHERE state='prepared' AND workbook_key=?", (self.key,)).all()
            current = self._hash()
            for operation_id, before, after in pending:
                if current not in {before, after}:
                    raise PublicationUnknown('Workbook publication needs operator reconciliation')
                state = 'completed' if current == after else 'aborted'
                connection.exec_driver_sql('UPDATE workbook_operations SET state=? WHERE operation_id=?', (state, operation_id))
                audit(connection, 'recovery', 'target_workbook_recovered', operation_id, state)

    def addresses(self):
        with workbook_lock(self.path):
            self._recover()
            return [row['management_ip'] for row in self._validated()] if self.path.exists() else []

    def _validated(self, path=None):
        rows = load_targets(path or self.path, allow_empty=True)
        addresses = [row['management_ip'] for row in rows]
        if len(addresses) != len(set(addresses)):
            raise ValueError('Ambiguous duplicate workbook target')
        for address in addresses:
            ip_address(address)
        return rows

    def delete(self, actor_id, address):
        """Remove target authority only; preserve observed facts and run evidence.

        Deleting an absent target is idempotent but still audited. A missing
        workbook has empty membership and is not created by deletion.
        """
        ip_address(address)
        self._edit(actor_id, address, delete=True)

    def put(self, actor_id, address, username, password, secret=None):
        """Upsert one validated target; preserve other sheets/columns and literal cells.

        Credentials must be supplied explicitly, never returned. Audit intent is
        committed before replacement. Failure after replacement leaves a durable
        prepared operation that the next locked call reconciles by content hash.
        """
        ip_address(address)
        if (not username.strip() or not password.strip()
                or any(len(value) > 1024 for value in (username, password, secret or ''))):
            raise ValueError('Required credentials are empty')
        self._edit(actor_id, address, username, password, secret)

    def _edit(self, actor_id, address, username=None, password=None, secret=None, *, delete=False):
        with workbook_lock(self.path):
            self._recover()
            if self.path.exists():
                self._validated()
            elif delete:
                with self.database.transaction() as connection:
                    if self.authorize_actor is not None:self.authorize_actor(connection,actor_id)
                    audit(connection, actor_id, 'target_delete_absent', address)
                return

            before = self._hash()
            book = load_workbook(self.path) if self.path.exists() else Workbook()
            if before == 'absent':
                book.active.append(list(REQUIRED_COLUMNS))
            temporary = None
            replaced = False
            try:
                sheet = book.active
                headers = {str(cell.value).strip().casefold(): cell.column for cell in sheet[1] if cell.value is not None}
                if len(headers) != sum(cell.value is not None for cell in sheet[1]):
                    raise ValueError('Duplicate workbook headers')
                if secret is not None and 'secret' not in headers:
                    headers['secret'] = sheet.max_column + 1
                    sheet.cell(1, headers['secret'], 'secret')
                selected = next((row for row in range(2, sheet.max_row + 1)
                    if str(sheet.cell(row, headers['management_ip']).value).strip() == address), sheet.max_row + 1)
                if delete:
                    if selected <= sheet.max_row:
                        sheet.delete_rows(selected)
                else:
                    values = dict(zip(REQUIRED_COLUMNS, (address, username, password)))
                    if secret is not None:
                        values['secret'] = secret
                    for name, value in values.items():
                        cell = sheet.cell(selected, headers[name], value)
                        cell.data_type = 's'
                fd, name = tempfile.mkstemp(prefix='.targets-', suffix='.xlsx', dir=self.path.parent)
                os.close(fd)
                temporary = Path(name)
                book.save(temporary)
                self._validated(temporary)
                with temporary.open('r+b') as handle:
                    os.fsync(handle.fileno())
                after = sha256(temporary.read_bytes()).hexdigest()
                operation_id = str(uuid4())
                with self.database.transaction() as connection:
                    if self.authorize_actor is not None:self.authorize_actor(connection,actor_id)
                    connection.exec_driver_sql('INSERT INTO workbook_operations VALUES (?, ?, ?, ?, ?)',
                        (operation_id, self.key, before, after, 'prepared'))
                    audit(connection, actor_id, 'target_workbook_prepared', operation_id)
                    audit(connection, actor_id, 'target_delete' if delete else 'target_upsert', address)
                with self.database.transaction() as connection:
                    if self.authorize_actor is not None:self.authorize_actor(connection,actor_id)
                    if self._hash() != before:
                        raise ValueError('Workbook changed outside administration lock')
                    os.replace(temporary, self.path)
                    replaced = True
                    if os.name != 'nt':
                        fd = os.open(self.path.parent, os.O_RDONLY)
                        try:
                            os.fsync(fd)
                        finally:
                            os.close(fd)
                    connection.exec_driver_sql("UPDATE workbook_operations SET state='completed' WHERE operation_id=?", (operation_id,))
                    audit(connection, actor_id, 'target_workbook_published', operation_id)
            except Exception as exc:
                if replaced:
                    raise PublicationUnknown('Workbook publication requires reconciliation') from exc
                raise
            finally:
                book.close()
                if temporary is not None:
                    temporary.unlink(missing_ok=True)
