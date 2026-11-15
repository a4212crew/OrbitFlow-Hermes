"""Explicit SQLite inventory adapter; legacy JSON path contracts stay intact."""
import json
from pathlib import Path
from dataclasses import replace
from datetime import datetime
from uuid import uuid4

from orbitflow.backend.database import ApplicationDatabase
from orbitflow.inventory.store import _serialize, _deserialize, _serial_key


class SqliteInventoryStore:
    """Conservative physical identity with transactional cross-process writes.

    No legacy import is performed. Serial-less observations receive unresolved,
    separate identities; neither hostname nor an IP alone proves identity.
    """

    def __init__(self, database: ApplicationDatabase, *, id_factory=None, legacy_identity_path=None):
        self.database = database
        self._id_factory = id_factory or (lambda: str(uuid4()))
        # Only the conventional application layout discovers the conventional
        # legacy identity reference. Custom databases have no implicit source.
        path = database.path
        self.legacy_identity_path = (Path(legacy_identity_path) if legacy_identity_path is not None else
            path.parent.parent / 'inventory' / 'inventory.json'
            if path.name == 'orbitflow.db' and path.parent.name == 'application' else None)

    def _new_identity(self, observed, devices):
        """Reuse only an ID proven by fresh vendor/serial; never import facts.

        Historical hostname/address membership cannot establish identity. An
        ambiguous reference or conflicting ID fails closed for operator review.
        """
        key = _serial_key(observed.vendor, observed.serial_number)
        if key and self.legacy_identity_path and self.legacy_identity_path.exists():
            from .store import JsonInventoryStore
            matches = [item for item in JsonInventoryStore(self.legacy_identity_path).contexts()
                       if _serial_key(item.vendor, item.serial_number) == key]
            if len(matches) > 1:
                raise ValueError('Ambiguous historical physical identity')
            if matches:
                device_id = matches[0].device_id
                if not device_id or any(item['device_id'] == device_id for item in devices):
                    raise ValueError('Conflicting historical device identity')
                return device_id, True
        return self._id_factory(), False

    def contexts(self):
        with self.database.engine.connect() as connection:
            return tuple(_deserialize(json.loads(row[0])) for row in
                         connection.exec_driver_sql('SELECT facts FROM devices ORDER BY device_id'))

    def reconcile(self, observed):
        """Return committed latest facts and reconciliation events.

        The returned context includes preserved newer attempt metadata. It is
        not necessarily the supplied capture; callers executing against a live
        session must reject a superseded capture rather than switch endpoints.
        """
        if observed.collection_status != 'success':
            raise ValueError('Only successful identity observations can reconcile')
        with self.database.transaction() as connection:
            devices = [json.loads(row[0]) for row in connection.exec_driver_sql('SELECT facts FROM devices')]
            key = _serial_key(observed.vendor, observed.serial_number)
            matches = [item for item in devices if key and
                       _serial_key(item['vendor'], item['serial_number']) == key]
            if len(matches) > 1:
                raise ValueError('Ambiguous verified physical identity')
            captured_at = observed.last_successful_collection
            owner = connection.exec_driver_sql(
                'SELECT device_id, observed_at FROM device_addresses WHERE management_ip=?',
                (observed.management_ip,)).first()
            prior_at_ip = [item for item in devices
                           if observed.management_ip in item['observed_management_ips']]
            # Historical membership never authorizes enrichment. Require a sole
            # historical candidate AND its current assignment, the same vendor,
            # and a capture newer than the assignment and saved stable facts.
            candidate = prior_at_ip[0] if len(prior_at_ip) == 1 else None
            discovery = (candidate if key and candidate and owner
                         and owner[0] == candidate['device_id']
                         and captured_at > datetime.fromisoformat(owner[1])
                         and captured_at > datetime.fromisoformat(candidate['last_successful_collection'])
                         and candidate['vendor'].strip().casefold() == observed.vendor.strip().casefold()
                         and not candidate['serial_number'].strip() else None)
            events = []
            if matches:
                previous = matches[0]
                device_id = previous['device_id']
                ips = tuple(dict.fromkeys((*previous['observed_management_ips'], observed.management_ip)))
                if observed.management_ip not in previous['observed_management_ips']:
                    events.append('management_ip_changed')
            elif discovery:
                device_id = discovery['device_id']
                ips = tuple(dict.fromkeys((*discovery['observed_management_ips'], observed.management_ip)))
                events.append('serial_number_discovered')
            else:
                device_id, historical = self._new_identity(observed, devices)
                if historical:
                    events.append('historical_identity_reused')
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
            previous = matches[0] if matches else discovery
            saved = context
            if previous:
                latest = _deserialize(previous)
                # Physical facts and address ownership have independent clocks:
                # an older capture may add address evidence, never regress facts.
                # Equal generations keep the first committed facts/assignment.
                if captured_at <= latest.last_successful_collection:
                    saved = replace(latest, observed_management_ips=ips)
                elif latest.last_collection_attempt > observed.last_collection_attempt:
                    saved = replace(context,
                                    last_collection_attempt=latest.last_collection_attempt,
                                    collection_status=latest.collection_status,
                                    collection_error=latest.collection_error)
            connection.exec_driver_sql('INSERT INTO devices VALUES (?, ?) ON CONFLICT(device_id) DO UPDATE SET facts=excluded.facts',
                                       (device_id, json.dumps(_serialize(saved))))
            # Historical address membership is evidence, not current ownership.
            # An out-of-order capture cannot reclaim a newer address assignment.
            if owner is None or captured_at > datetime.fromisoformat(owner[1]):
                connection.exec_driver_sql(
                    'INSERT INTO device_addresses VALUES (?, ?, ?) ON CONFLICT(management_ip) '
                    'DO UPDATE SET device_id=excluded.device_id, observed_at=excluded.observed_at',
                    (observed.management_ip, device_id, captured_at.isoformat()))
            connection.exec_driver_sql('INSERT INTO inventory_attempts '
                                       '(management_ip, device_id, attempted_at, status, error_code) VALUES (?, ?, ?, ?, ?)',
                                       (observed.management_ip, device_id, observed.last_collection_attempt.isoformat(), 'success', ''))
            for category in events:
                connection.exec_driver_sql('INSERT INTO identity_events(device_id, category) VALUES (?, ?)', (device_id, category))
            return saved, tuple(events)

    def record_failure(self, management_ip, attempted_at, error):
        """Record a safe attempt against only the current proven address owner.

        Historical address references and ambiguous pre-migration state do not
        establish ownership. Unknown failures remain address-level attempts.
        Late failures never replace newer attempt metadata or assignments.
        Arbitrary exception text is deliberately discarded.
        """
        with self.database.transaction() as connection:
            owner = connection.exec_driver_sql(
                'SELECT a.device_id, a.observed_at, d.facts FROM device_addresses a '
                'JOIN devices d ON d.device_id=a.device_id WHERE a.management_ip=?',
                (management_ip,)).first()
            device_id = None
            if owner and attempted_at >= datetime.fromisoformat(owner[1]):
                device_id = owner[0]
                raw = json.loads(owner[2])
                if attempted_at >= datetime.fromisoformat(raw['last_collection_attempt']):
                    raw.update(last_collection_attempt=attempted_at.isoformat(), collection_status='failed',
                               collection_error='COLLECTION_FAILED')
                    connection.exec_driver_sql('UPDATE devices SET facts=? WHERE device_id=?', (json.dumps(raw), device_id))
            connection.exec_driver_sql('INSERT INTO inventory_attempts '
                                       '(management_ip, device_id, attempted_at, status, error_code) VALUES (?, ?, ?, ?, ?)',
                                       (management_ip, device_id, attempted_at.isoformat(), 'failed', 'COLLECTION_FAILED'))
