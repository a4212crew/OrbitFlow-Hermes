"""Fixed bounded read-only queries; never initialize/migrate an application DB."""
import csv
import io
import json
from pathlib import Path
import sqlite3
import time

from .privacy import private_path
from .validation import canonical

KINDS = ('sites', 'devices', 'interfaces', 'links', 'run-summary')
MAX_QUERY_BYTES = 8 * 1024 * 1024


class QueryError(Exception):
    pass


def query(database, source, kind, *, limit=100, offset=0, site=None, device=None):
    if kind not in KINDS or type(limit) is not int or not 1 <= limit <= 500 or type(offset) is not int or not 0 <= offset <= 1000000:
        raise QueryError('invalid bounded query')
    connection = None
    try:
        path = Path(database).absolute()
        private_path(path)
        connection = sqlite3.connect(path.as_uri() + '?mode=ro', uri=True, timeout=5)
        connection.row_factory = sqlite3.Row
        connection.execute('PRAGMA query_only=ON')
        connection.execute('PRAGMA busy_timeout=5000')
        deadline = time.monotonic() + 5
        connection.set_progress_handler(lambda: int(time.monotonic() >= deadline), 1000)
        remaining = MAX_QUERY_BYTES
        def bounded(cursor):
            nonlocal remaining
            result = []
            for item in cursor:
                row = dict(item)
                remaining -= len(canonical(row).encode('utf-8'))
                if remaining < 0 or time.monotonic() >= deadline:
                    raise QueryError('query output/time budget exceeded')
                result.append(row)
            return result
        connection.execute('BEGIN')
        head = connection.execute('SELECT run_id FROM unms_heads WHERE source_id=?', (source,)).fetchone()
        head = None if head is None else head[0]
        if kind == 'run-summary':
            rows = bounded(connection.execute('SELECT run_id,digest,manifest,receipt,committed_at FROM unms_runs WHERE source_id=? ORDER BY committed_at DESC,run_id LIMIT ? OFFSET ?', (source, limit, offset)))
            for row in rows:
                row['manifest'], row['receipt'] = json.loads(row['manifest']), json.loads(row['receipt'])
        else:
            # Filters address authoritative inventory rather than inner-link
            # joins, preserving unlinked/offline/unused/empty source entities.
            sql = 'SELECT p.*,m.note,m.physical_device_id FROM unms_presence p LEFT JOIN unms_manual m USING(source_id,family,identity) WHERE p.source_id=? AND p.family=?'
            args = [source, kind]
            if device is not None:
                if kind in {'devices', 'interfaces'}:
                    sql += " AND json_extract(p.identity,'$[0]')=?"
                elif kind == 'links':
                    sql += " AND EXISTS(SELECT 1 FROM unms_endpoints e WHERE e.source_id=p.source_id AND e.run_id=p.last_run AND e.link_id=json_extract(p.identity,'$[0]') AND e.device_id=?)"
                else:
                    raise QueryError('device filter unsupported for this kind')
                args.append(device)
            if site is not None:
                if kind == 'sites':
                    sql += " AND json_extract(p.identity,'$[0]')=?"
                elif kind == 'devices':
                    sql += " AND json_extract(p.payload,'$.identification.site.id')=?"
                elif kind == 'interfaces':
                    sql += " AND EXISTS(SELECT 1 FROM unms_devices d WHERE d.source_id=p.source_id AND d.run_id=p.last_run AND d.device_id=json_extract(p.identity,'$[0]') AND d.site_id=?)"
                elif kind == 'links':
                    sql += " AND EXISTS(SELECT 1 FROM unms_endpoints e LEFT JOIN unms_devices d ON d.source_id=e.source_id AND d.run_id=e.run_id AND d.device_id=e.device_id WHERE e.source_id=p.source_id AND e.run_id=p.last_run AND e.link_id=json_extract(p.identity,'$[0]') AND COALESCE(d.site_id,e.site_id)=?)"
                args.append(site)
            sql += ' ORDER BY p.identity LIMIT ? OFFSET ?'
            args.extend((limit, offset))
            rows = bounded(connection.execute(sql, tuple(args)))
            for row in rows:
                row['payload'] = json.loads(row['payload'])
                identity = json.loads(row['identity'])
                row['provenance'] = {'endpoint': {'sites': 'sites', 'devices': 'devices', 'interfaces': 'devices/{id}/interfaces', 'links': 'data-links'}[kind],
                                     'observed_at': row['last_seen'], 'fact_run': row['last_run']}
                if kind == 'sites':
                    classification = connection.execute('SELECT payload FROM unms_site_classifications WHERE source_id=? AND run_id=? AND site_id=?', (source, row['last_run'], identity[0])).fetchone()
                    row['classification'] = None if classification is None else json.loads(classification[0])
                if kind in {'devices', 'interfaces'}:
                    address_sql = 'SELECT interface_id,field_path,value,role,observed_at FROM unms_addresses WHERE source_id=? AND run_id=? AND device_id=?'
                    address_args = [source, row['last_run'], identity[0]]
                    if kind == 'interfaces':
                        address_sql += ' AND interface_id=?'
                        address_args.append(identity[1])
                    address_sql += ' ORDER BY field_path,ordinal'
                    row['addresses'] = bounded(connection.execute(address_sql, address_args))
                if kind == 'links':
                    row['endpoints'] = [dict(r) for r in connection.execute('SELECT e.side,e.site_id,e.device_id,e.interface_id,d.site_id AS authoritative_site_id,s.name AS site_name,d.name AS device_name,d.equipment_class,json_extract(d.payload,\'$.identification.type\') AS raw_device_type,i.display_name AS interface_name,i.description,i.raw_type AS raw_interface_type FROM unms_endpoints e LEFT JOIN unms_devices d ON (d.source_id=e.source_id AND d.run_id=e.run_id AND d.device_id=e.device_id) LEFT JOIN unms_sites s ON (s.source_id=e.source_id AND s.run_id=e.run_id AND s.site_id=COALESCE(d.site_id,e.site_id)) LEFT JOIN unms_interfaces i ON (i.source_id=e.source_id AND i.run_id=e.run_id AND i.device_id=e.device_id AND i.interface_id=e.interface_id) WHERE e.source_id=? AND e.run_id=? AND e.link_id=? ORDER BY e.side', (source, row['last_run'], identity[0]))]
                    for item in row['endpoints']:
                        item['addresses'] = bounded(connection.execute('SELECT interface_id,field_path,value,role,observed_at FROM unms_addresses WHERE source_id=? AND run_id=? AND device_id=? ORDER BY field_path,ordinal', (source, row['last_run'], item['device_id'])))
                    row['classifications'] = [json.loads(r[0]) for r in connection.execute('SELECT payload FROM unms_classifications WHERE source_id=? AND run_id=? AND link_id=? ORDER BY orientation', (source, row['last_run'], identity[0]))]
        result = {'source_id': source, 'source_head': head, 'kind': kind, 'limit': limit, 'offset': offset, 'rows': rows}
        if len(canonical(result).encode('utf-8')) > MAX_QUERY_BYTES:
            raise QueryError('query output budget exceeded')
        return result
    except QueryError:
        raise
    except Exception:
        raise QueryError('read-only query unavailable') from None
    finally:
        if connection is not None:
            connection.close()


def render(result, format='json'):
    if format == 'json':
        return canonical(result)
    if format != 'csv':
        raise QueryError('unsupported query format')
    stream = io.StringIO(newline='')
    rows = result['rows']
    fields = sorted({key for row in rows for key in row})
    writer = csv.DictWriter(stream, fieldnames=['source_head', *fields], lineterminator='\n')
    writer.writeheader()
    for row in rows:
        writer.writerow({'source_head': result['source_head'], **{key: canonical(value) if isinstance(value, (dict, list)) else value for key, value in row.items()}})
    return stream.getvalue()
