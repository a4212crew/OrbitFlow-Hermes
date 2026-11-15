"""Shared inventory selection for CLI, console and supported Python workflows.

New defaults use application SQLite. Explicit legacy JSON paths keep their
original format and behavior; neither selection imports historical observations.
"""
from pathlib import Path

DEFAULT_INVENTORY_PATH = 'data/application/orbitflow.db'


def open_inventory_store(path=DEFAULT_INVENTORY_PATH, *, writable=True):
    """Select SQLite for .db/.sqlite/.sqlite3, otherwise preserve legacy JSON.

    Writable SQLite initializes/migrates the empty application schema before any
    device work. Offline readers require an existing database and do not migrate.
    CLI stores use unpooled connections, closed after every operation, so short
    workflow calls do not leak database handles (including on Windows).
    """
    from .store import JsonInventoryStore
    if Path(path).suffix.lower() not in {'.db', '.sqlite', '.sqlite3'}:
        return JsonInventoryStore(path)
    from orbitflow.backend.database import ApplicationDatabase
    from .sqlite_store import SqliteInventoryStore
    if not writable and not Path(path).is_file():
        raise FileNotFoundError('Saved inventory database is unavailable')
    database = ApplicationDatabase(path, pooled=False)
    if writable:
        database.initialize()
    return SqliteInventoryStore(database)
