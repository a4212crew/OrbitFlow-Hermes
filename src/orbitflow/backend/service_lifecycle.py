"""Single-host managed API ownership; also held by offline installation maintenance."""
from contextlib import contextmanager
import os
import sys


@contextmanager
def api_ownership(database):
    if sys.platform!='linux':raise RuntimeError('Managed API ownership requires Linux')
    import fcntl
    path=database.path.with_name(database.path.name+'.api.lock')
    fd=os.open(path,os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,'a+b') as file:
        try:fcntl.flock(file,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:raise RuntimeError('Managed API is already running') from None
        try:yield
        finally:fcntl.flock(file,fcntl.LOCK_UN)
