"""Durable read-only inventory queue, consumed by one managed worker.

Claims commit before networking. Interrupted work is never silently replayed.
Only authorized workbook addresses are persisted; credentials are loaded at work
execution time and remain in the existing transport's runtime credential objects.
"""
import json
from ipaddress import ip_address
from datetime import datetime, timezone
from uuid import uuid4

from orbitflow.inventory.sqlite_store import SqliteInventoryStore
from orbitflow.inventory_refresh import refresh_inventory_from_excel
from .security import audit


class InventoryJobs:
    def __init__(self, database, workbook, *, run_root='outputs/runs/inventory_refresh', log_root='outputs/logs'):
        self.database, self.workbook = database, workbook
        self.run_root, self.log_root = run_root, log_root

    def submit(self, actor_id, addresses):
        requested = list(addresses)
        for address in requested:
            ip_address(address)
        from .workbook import WorkbookTargets
        available = WorkbookTargets(self.database, self.workbook).addresses()
        if (not requested or len(requested) > 1500 or len(set(requested)) != len(requested)
                or any(available.count(ip) != 1 for ip in requested)):
            raise ValueError('Select unique authorized workbook targets')
        job_id = str(uuid4())
        with self.database.transaction() as connection:
            connection.exec_driver_sql('INSERT INTO inventory_jobs (job_id, actor_id, targets, state, run_path, created_at) VALUES (?, ?, ?, ?, NULL, ?)',
                (job_id, actor_id, json.dumps(requested), 'queued', datetime.now(timezone.utc).isoformat()))
            audit(connection, actor_id, 'inventory_refresh_queued', job_id)
        return job_id

    def get(self, job_id):
        with self.database.engine.connect() as connection:
            row = connection.exec_driver_sql('SELECT job_id, state, run_path, error_category FROM inventory_jobs WHERE job_id=?', (job_id,)).first()
        if row is None:
            return None
        result = dict(row._mapping)
        with self.database.engine.connect() as connection:
            result['outcomes'] = [dict(item._mapping) for item in connection.exec_driver_sql(
                'SELECT position, management_ip, status, stage, error_category, attempted_at FROM inventory_job_outcomes WHERE job_id=? ORDER BY position', (job_id,))]
        result['succeeded'] = sum(item['status'] == 'refreshed' for item in result['outcomes'])
        result['failed'] = len(result['outcomes']) - result['succeeded']
        return result

    def recover(self):
        """At exclusive worker startup mark previously claimed jobs interrupted."""
        with self.database.transaction() as connection:
            rows = connection.exec_driver_sql("SELECT job_id FROM inventory_jobs WHERE state='running'").all()
            for row in rows:
                connection.exec_driver_sql("UPDATE inventory_jobs SET state='interrupted' WHERE job_id=?", (row[0],))
                audit(connection, 'worker', 'inventory_refresh_interrupted', row[0])

    def run_next(self, transport_config, *, execution_config=None):
        """Claim one queued job; use shared workers and transport, without Excel export.

        Caller owns the single worker lifecycle and readiness gating. Failures
        contain no arbitrary exception text. Per-target outcomes are retained in r.db and projected as they finish.
        """
        with self.database.transaction() as connection:
            row = connection.exec_driver_sql("SELECT job_id, targets FROM inventory_jobs WHERE state='queued' ORDER BY created_at, job_id LIMIT 1").first()
            if row is None:
                return None
            job_id, targets = row
            connection.exec_driver_sql("UPDATE inventory_jobs SET state='running' WHERE job_id=?", (job_id,))
            audit(connection, 'worker', 'inventory_refresh_started', job_id)
        state, path, category = 'failed', None, None
        def retain(spool_path):
            nonlocal path
            path = spool_path
            with self.database.transaction() as connection:
                connection.exec_driver_sql('UPDATE inventory_jobs SET run_path=? WHERE job_id=?', (str(path), job_id))
        def record_attempt(attempt):
            position, address, _, status, stage, _, attempted_at, _ = attempt
            # Public categories are fixed; arbitrary exception class/text stays private.
            safe_category = 'device_failure' if status == 'failed' else None
            with self.database.transaction() as connection:
                connection.exec_driver_sql('INSERT INTO inventory_job_outcomes VALUES (?, ?, ?, ?, ?, ?, ?)',
                    (job_id, position, address, status, stage, safe_category, str(attempted_at)))
        try:
            requested = json.loads(targets)
            from .workbook import WorkbookTargets
            available = WorkbookTargets(self.database, self.workbook).addresses()
            if any(available.count(ip) != 1 for ip in requested):
                raise ValueError('Target authorization changed')
            path = refresh_inventory_from_excel(self.workbook, transport_config,
                inventory_path=self.database.path, export_path=self.database.path.parent / 'unused-export.xlsx',
                inventory_store=SqliteInventoryStore(self.database), export=False,
                target_addresses=requested, on_spool_created=retain, on_attempt=record_attempt,
                spool_root=self.run_root, log_root=self.log_root, execution_config=execution_config)
            result = self.get(job_id)
            failed, succeeded = result['failed'], result['succeeded']
            if failed + succeeded != len(requested):
                raise ValueError('Incomplete recorded outcomes')
            state = 'partial' if failed and succeeded else ('failed' if failed else 'completed')
        except Exception:
            state, category = 'failed', 'refresh_failed'
        with self.database.transaction() as connection:
            connection.exec_driver_sql('UPDATE inventory_jobs SET state=?, run_path=?, error_category=? WHERE job_id=?',
                                       (state, str(path) if path else None, category, job_id))
            audit(connection, 'worker', 'inventory_refresh_finished', job_id, state)
        return self.get(job_id)
