"""Shared application-run retention hooks; no device or payload interpretation."""
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
import logging

APP_TASKS=frozenset({'inventory_refresh','interface_vlan_report','mac_table','vlan_compliance',
    'configuration_backup','configuration_observation_v2','configuration_execution',
    'manual_configuration','inventory_validation'})
PROTECTED_TASKS=frozenset({'configuration_backup','configuration_observation_v2','configuration_execution','manual_configuration'})
_scope=ContextVar('run_catalog_scope',default=None)
_removal=ContextVar('selected_run_removal',default=None)


@contextmanager
def catalog_scope(database,*,backend=False):
    token=_scope.set((database,backend))
    try:yield
    finally:_scope.reset(token)


@contextmanager
def selected_removal(path,operation_id):
    """Internal owner capability; HTTP callers can only confirm audited selections."""
    token=_removal.set((str(Path(path).absolute()),operation_id))
    try:yield
    finally:_removal.reset(token)


def removal_operation(path,*,cataloged=True):
    absolute=str(Path(path).absolute())
    current=_removal.get()
    if current is not None and current[0]==absolute:
        return current[1]
    if not cataloged:
        # Pre-0013 catalog sources have no manifest marker. Check owning
        # application metadata so the historical cutoff helper cannot bypass
        # its registered source's mandatory selected-cleanup audit.
        db=_database()
        if db is not None:
            from sqlalchemy.exc import SQLAlchemyError
            try:
                with db.engine.connect() as connection:
                    cataloged=connection.exec_driver_sql('SELECT 1 FROM retained_runs WHERE path=?',(absolute,)).first() is not None
            except SQLAlchemyError:
                raise ValueError('Cannot establish retained run cleanup authority') from None
    if cataloged:
        raise ValueError('Registered retained run requires audited selected cleanup')
    return None


def _database(*,initialize=False):
    scope=_scope.get()
    if scope is not None:
        return scope[0]
    from orbitflow.backend.database import ApplicationDatabase
    path=Path('data/application/orbitflow.db')
    if not initialize and not path.is_file():
        return None
    db=ApplicationDatabase(path,pooled=False)
    if initialize:db.initialize()
    return db


def register_created(spool):
    if spool.manifest['task'] not in APP_TASKS or (_scope.get() is not None and _scope.get()[1]):
        return
    from orbitflow.backend.runs import RunRegistry
    db=_database(initialize=True)
    with db.transaction() as connection:
        RunRegistry(db,(spool.path.parent,)).register_cli(connection,spool)


def state_changed(spool):
    """A lost secondary checkpoint never turns published output into a failure."""
    if not spool.manifest.get('cataloged') or spool.manifest['status'] in {'created','collecting','consuming'}:
        return
    try:
        from orbitflow.backend.runs import RunRegistry
        db=_database()
        if db is None:
            raise ValueError('Catalog unavailable in this recovery environment')
        with db.transaction() as connection:
            RunRegistry(db,(spool.path.parent,)).sync(connection,spool.path)
    except Exception as exc:
        logging.getLogger('orbitflow.processing').warning('Run catalog checkpoint unavailable; retained evidence requires reconciliation',extra={'error_category':type(exc).__name__})


def projection_state(spool,state):
    if not spool.manifest.get('cataloged'):
        return
    db=_database()
    if db is None:
        raise ValueError('Run catalog unavailable')
    with db.transaction() as connection:
        connection.exec_driver_sql('UPDATE retained_runs SET projection_state=? WHERE path=? AND source_job_id IS NULL',(state,str(spool.path)))


def artifact_root(spool,kind,path):
    """Record a producer's associated protected directory in its catalog owner."""
    database=_database()
    if database is not None:
        from orbitflow.backend.protected_artifacts import register_root
        register_root(database,spool,kind,path)
