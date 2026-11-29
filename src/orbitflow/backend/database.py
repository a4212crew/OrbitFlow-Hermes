"""Application database ownership and transactional schema initialization.

No observations are imported from legacy inventory or run files. Each operation
owns a connection; SQLite serializes writers across threads and processes.
"""
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.engine import URL
from sqlalchemy.pool import NullPool

SCHEMA_VERSION = 1


class ApplicationDatabase:
    """Explicitly initialized SQLite database, with WAL and bounded lock waiting."""

    def __init__(self, path='data/application/orbitflow.db', *, pooled=True):
        self.path = Path(path).resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.engine = create_engine(URL.create('sqlite', database=str(self.path)), echo=False,
                                    hide_parameters=True, connect_args={'timeout': 30},
                                    **({} if pooled else {'poolclass': NullPool}))

        @event.listens_for(self.engine, 'connect')
        def configure(connection, _):
            connection.execute('PRAGMA foreign_keys=ON')
            connection.execute('PRAGMA busy_timeout=30000')
            connection.execute('PRAGMA synchronous=FULL')

    def initialize(self):
        """Create an empty versioned schema; reject unsupported schema versions."""
        with self.engine.connect() as connection:
            connection.exec_driver_sql('PRAGMA journal_mode=WAL')
            connection.commit()
        with self.transaction() as connection:
            connection.exec_driver_sql('CREATE TABLE IF NOT EXISTS schema_version (version INTEGER PRIMARY KEY)')
            versions = connection.exec_driver_sql('SELECT version FROM schema_version').scalars().all()
            if versions and versions != [SCHEMA_VERSION]:
                raise ValueError('Unsupported application schema version')
            from alembic import command
            from alembic.config import Config
            config = Config()
            config.set_main_option('script_location', str(Path(__file__).parent / 'migrations'))
            config.attributes['connection'] = connection
            command.upgrade(config, 'head')

    @contextmanager
    def transaction(self):
        """Acquire the writer reservation before reading data to be changed."""
        with self.engine.connect() as connection:
            connection.exec_driver_sql('BEGIN IMMEDIATE')
            try:
                yield connection
                connection.commit()
            except BaseException:
                connection.rollback()
                raise

    def close(self):
        self.engine.dispose()
