"""Opt-in cooperative dispatch cancellation; never interrupt an active device."""
from contextvars import ContextVar
from contextlib import contextmanager

_check=ContextVar('device_cancellation_check',default=None)


class ExecutionCancelled(BaseException):
    """Dispatch stopped after active workers drained and released resources."""


def requested():
    check=_check.get()
    return bool(check and check())


@contextmanager
def cancellation_scope(check):
    token=_check.set(check)
    try:yield
    finally:_check.reset(token)
