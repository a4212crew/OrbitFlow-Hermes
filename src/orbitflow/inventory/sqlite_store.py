"""Explicit SQLite inventory adapter; legacy JSON path contracts stay intact."""
import json
from dataclasses import replace
from uuid import uuid4

from orbitflow.backend.database import ApplicationDatabase
from orbitflow.inventory.store import _serialize, _deserialize, _serial_key


class SqliteInventoryStore:
    """Conservative physical identity with transactional cross-process writes.

    No legacy import is performed. Serial-less observations receive unresolved,
    separate identities; neither hostname nor an IP alone proves identity.
    """

    def __init__(self, database: ApplicationDatabase, *, id_factory=None):
        self.database = database
        self._id_factory = id_factory or (lambda: str(uuid4()))

    def contexts(self):
        with self.database.engine.connect() as connection:
            return tuple(_deserialize(json.loads(row[0])) for row in
                         connection.exec_driver_sql('SELECT facts FROM devices ORDER BY device_id'))

    def reconcile(self, observed):
        if observed.collection_status != 'success':
            raise ValueError('Only successful identity observations can reconcile')
        with self.database.transaction() as connection:
            devices = [json.loads(row[0]) for row in connection.exec_driver_sql('SELECT facts FROM devices')]
            key = _serial_key(observed.vendor, observed.serial_number)
            matches = [item for item in devices if key and
                       _serial_key(item['vendor'], item['serial_number']) == key]
            if len(matches) > 1:
                raise ValueError('Ambiguous verified physical identity')
            events = []
            if matches:
                previous = matches[0]
                device_id = previous['device_id']
                ips = tuple(dict.fromkeys((*previous['observed_management_ips'], observed.management_ip)))
                if observed.management_ip not in previous['observed_management_ips']:
                    events.append('management_ip_changed')
            else:
                device_id = self._id_factory()
                ips = (observed.management_ip,)
                if key and any(observed.management_ip in item['observed_management_ips'] and
                               item['serial_number'] and _serial_key(item['vendor'], item['serial_number']) != key
                               for item in devices):
                    events.append('likely_replacement_or_ip_reassignment')
                if observed.serial_number and any(item['hostname'] == observed.hostname and
                                                  item['serial_number'] != observed.serial_number for item in devices):
                    events.append('hostname_collision')
                if not key:
                    events.append('unresolved_identity')
            context = replace(observed, device_id=device_id, observed_management_ips=ips)
            connection.exec_driver_sql('INSERT INTO devices VALUES (?, ?) ON CONFLICT(device_id) DO UPDATE SET facts=excluded.facts',
                                       (device_id, json.dumps(_serialize(context))))
            for category in events:
                connection.exec_driver_sql('INSERT INTO identity_events(device_id, category) VALUES (?, ?)', (device_id, category))
            return context, tuple(events)

    def record_failure(self, management_ip, attempted_at, error):
        # Public error text is never trusted as safe persisted diagnostic data.
        with self.database.transaction() as connection:
            rows = connection.exec_driver_sql('SELECT device_id, facts FROM devices').all()
            for device_id, facts in rows:
                raw = json.loads(facts)
                if management_ip in raw['observed_management_ips']:
                    raw.update(last_collection_attempt=attempted_at.isoformat(), collection_status='failed',
                               collection_error='COLLECTION_FAILED')
                    connection.exec_driver_sql('UPDATE devices SET facts=? WHERE device_id=?', (json.dumps(raw), device_id))
