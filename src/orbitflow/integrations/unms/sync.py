"""Single-main-transaction publication of a frozen, qualified source generation."""
from datetime import datetime, timezone
import json

from .classification import classify, classify_sites, equipment, endpoint
from .validation import canonical

ABSENT = 'No longer Available in UNMS'


class PromotionError(Exception):
    pass


def promote(database, stage, *, fault=None):
    # Stage read/revalidation/classification finish before the application writer
    # reservation. No attached database or cross-WAL atomicity assumption.
    frozen = stage.read()
    if not frozen['validation']['eligible']:
        raise PromotionError('stage not eligible for promotion')
    data = frozen['data']
    classifications = classify(data['devices'], data['links'])
    site_classifications = classify_sites(data['sites'], data['devices'], data['links'], oriented=classifications)
    source, run = frozen['source_id'], frozen['run_id']
    observed = frozen['finished_at']
    manifest = {k: v for k, v in frozen.items() if k != 'data'}
    receipt = {'source_id': source, 'run_id': run, 'digest': frozen['digest']}
    hook = fault or (lambda phase: None)
    facts = []
    for family in ('sites', 'devices', 'links'):
        for row in data[family]:
            identity = [row['id'] if family == 'links' else row['identification']['id']]
            facts.append((family, canonical(identity), canonical(row)))
    for device, rows in data['interfaces'].items():
        for row in rows:
            facts.append(('interfaces', canonical([device, row['identification']['name']]), canonical(row)))
    with database.transaction() as c:
        def execute(sql, parameters=()):
            return c.exec_driver_sql(sql, parameters)
        existing = execute('SELECT digest,receipt FROM unms_runs WHERE run_id=?', (run,)).first()
        if existing is not None:
            if existing[0] != frozen['digest']:
                raise PromotionError('run id digest conflict')
            return json.loads(existing[1])
        age = (datetime.now(timezone.utc) - datetime.fromisoformat(frozen['started_at'])).total_seconds()
        if not 0 <= age <= 5400:
            raise PromotionError('stage freshness expired')
        head = execute('SELECT run_id FROM unms_heads WHERE source_id=?', (source,)).scalar()
        if head != frozen['expected_head']:
            raise PromotionError('stale source head')
        source_row = execute('SELECT origin,visibility FROM unms_sources WHERE source_id=?', (source,)).first()
        if source_row is not None and tuple(source_row) != (frozen['origin'], frozen['visibility']):
            raise PromotionError('source configuration changed; review required')
        if source_row is None:
            execute('INSERT INTO unms_sources VALUES(?,?,?)', (source, frozen['origin'], frozen['visibility']))
        hook('source')
        execute('INSERT INTO unms_runs VALUES(?,?,?,?,?,?)',
                (run, source, frozen['digest'], canonical(manifest), canonical(receipt), observed))
        for row in data['sites']:
            ident = row['identification']
            parent = ident.get('parent')
            execute('INSERT INTO unms_sites VALUES(?,?,?,?,?,?)',
                    (source, run, ident['id'], None if parent is None else parent['id'], ident.get('name'), canonical(row)))
        for row in data['devices']:
            ident = row['identification']
            site = ident.get('site')
            execute('INSERT INTO unms_devices VALUES(?,?,?,?,?,?,?)',
                    (source, run, ident['id'], None if site is None else site['id'], ident.get('displayName'), equipment(row), canonical(row)))
            addresses = [('ipAddress', row.get('ipAddress'), 'controller-management')]
            for index, value in enumerate(row.get('ipAddressList') or []):
                addresses.append((f'ipAddressList[{index}]', value, 'alternate-unspecified'))
            for field, value, role in addresses:
                if value is not None:
                    execute('INSERT INTO unms_addresses VALUES(?,?,?,?,?,?,?,?,?)',
                        (source, run, ident['id'], None, field, 0, canonical(value), role, observed))
        for device, interfaces in data['interfaces'].items():
            for row in interfaces:
                ident = row['identification']
                execute('INSERT INTO unms_interfaces VALUES(?,?,?,?,?,?,?,?)',
                        (source, run, device, ident['name'], ident.get('displayName'), ident.get('description'),
                         canonical(ident.get('type')), canonical(row)))
                for index, address in enumerate(row.get('addresses') or []):
                    execute('INSERT INTO unms_addresses VALUES(?,?,?,?,?,?,?,?,?)',
                        (source, run, device, ident['name'], 'addresses', index, canonical(address), 'interface-unspecified', observed))
        for row in data['links']:
            execute('INSERT INTO unms_links VALUES(?,?,?,?,?,?,?)',
                    (source, run, row['id'], canonical(row.get('type')), canonical(row.get('state')), canonical(row.get('origin')), canonical(row)))
            for side in ('from', 'to'):
                value = row.get(side)
                device, port = endpoint(row, side)
                site = None if value is None else (value.get('site') or {}).get('identification', {}).get('id')
                execute('INSERT INTO unms_endpoints VALUES(?,?,?,?,?,?,?,?)', (source, run, row['id'], side, site, device, port, canonical(value)))
        orientations = {}
        for row in classifications:
            orientation = orientations.get(row['link_id'], 0)
            orientations[row['link_id']] = orientation + 1
            execute('INSERT INTO unms_classifications VALUES(?,?,?,?,?)', (source, run, row['link_id'], orientation, canonical(row)))
        for row in site_classifications:
            execute('INSERT INTO unms_site_classifications VALUES(?,?,?,?)', (source, run, row['site_id'], canonical(row)))
        hook('entities')
        previous = {(r[0], r[1]): r for r in execute('SELECT family,identity,first_seen,last_seen,last_run,present,status,payload FROM unms_presence WHERE source_id=?', (source,))}
        for family, identity, payload in facts:
            prior = previous.pop((family, identity), None)
            event = 'first-seen' if prior is None else ('reappeared' if not prior[5] else 'observed')
            first = observed if prior is None else prior[2]
            execute('INSERT INTO unms_presence VALUES(?,?,?,?,?,?,1,NULL,?) ON CONFLICT(source_id,family,identity) DO UPDATE SET last_seen=excluded.last_seen,last_run=excluded.last_run,present=1,status=NULL,payload=excluded.payload',
                    (source, family, identity, first, observed, run, payload))
            execute('INSERT INTO unms_history VALUES(?,?,?,?,?,?)', (source, run, family, identity, event, payload))
        for (family, identity), prior in previous.items():
            if prior[5]:
                execute('UPDATE unms_presence SET present=0,status=? WHERE source_id=? AND family=? AND identity=?', (ABSENT, source, family, identity))
                execute('INSERT INTO unms_history VALUES(?,?,?,?,?,?)', (source, run, family, identity, 'absent', prior[7]))
        hook('history')
        execute('INSERT INTO unms_heads VALUES(?,?) ON CONFLICT(source_id) DO UPDATE SET run_id=excluded.run_id', (source, run))
        hook('head')
        # The receipt and audit/history are in the same durable transaction as
        # the head. A crash after commit is recovered by run/digest replay.
        from orbitflow.backend.security import audit
        audit(c, 'local_unms', 'unms_generation_promoted', run)
        hook('receipt')
    return receipt
