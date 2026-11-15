"""Output-neutral correlated worker diagnostics using the shared safe formatter."""
from orbitflow.logging import module_logger
from .security import audit


def record(database,event,job_id,*,workflow,actor_id='worker',state=None,exception=None,log_root='outputs/logs'):
    """Call only while owning managed worker/manual execution ownership.

    Mandatory authorization/lifecycle audit remains in its owning transaction.
    A diagnostic failure never changes a committed job outcome or replays work.
    """
    try:
        with module_logger('jobs','jobs',log_root=log_root) as (logger,_):
            logger.info('Backend job lifecycle',extra=dict(event=event,job_id=job_id,
                workflow=workflow,actor_id=actor_id,outcome=state or '-',run_diagnostic=True),
                exc_info=(type(exception),exception,exception.__traceback__) if exception is not None else None)
        return True
    except Exception:
        try:
            with database.transaction() as c:audit(c,actor_id,'job_diagnostic_unavailable',job_id,'failed')
        except Exception:pass
        return False
