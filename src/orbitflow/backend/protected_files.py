"""Bounded validated private delivery snapshots; original files never stream live.

POSIX ownership is checked against the service UID. Windows uses portable path,
regular-file/link and descriptor identity checks; native ACL qualification remains
owner-managed. No device execution or independent worker pool belongs here.
"""
import hashlib
import os
from pathlib import Path
import stat
import tempfile

from .runs import RunUnavailable

MAX_CAPTURE_BYTES = 128 * 1024 * 1024
BLOCK_BYTES = 65536


def signature(info):
    return (info.st_dev, info.st_ino, info.st_mode, info.st_nlink,
            info.st_size, info.st_mtime_ns, info.st_ctime_ns,
            getattr(info, 'st_uid', None), getattr(info, 'st_birthtime_ns', None))


def _cross_api_signature(info):
    if os.name != 'nt':
        return signature(info)
    # Windows pathname stat can report creation time as ctime while fstat
    # reports ChangeTime. Compare compatible fields only across APIs; each
    # API's full signature (including ctime) must still remain stable below.
    return (info.st_dev, info.st_ino, info.st_mode, info.st_nlink,
            info.st_size, info.st_mtime_ns, getattr(info, 'st_uid', None),
            getattr(info, 'st_birthtime_ns', None))


def bounded_digest(file, limit=MAX_CAPTURE_BYTES):
    """Read at most limit+1 bytes; growing input cannot extend the work forever."""
    value = hashlib.sha256()
    size = 0
    while size <= limit:
        chunk = file.read(min(BLOCK_BYTES, limit + 1 - size))
        if not chunk:
            return value.hexdigest(), size
        size += len(chunk)
        if size > limit:
            raise RunUnavailable('Protected file exceeds byte limit')
        value.update(chunk)
    raise RunUnavailable('Protected file exceeds byte limit')


def _read(file, count):
    return file.read(count)


def snapshot(path, *, limit=MAX_CAPTURE_BYTES, expected=None, digest_callback=None):
    """Validate source through bounded I/O, returning an owned immutable byte view.

    Callers enforce their producer/root binding before this function. All source
    ancestors and the leaf must be link-free before and after validation. A file
    descriptor and its pathname must retain identical metadata throughout copying
    and hashing. Delivery uses the private copy, so later source mutations cannot
    alter bytes transmitted after successful audit. Caller must close the result.
    """
    path = Path(path)
    if not path.is_absolute() or path.resolve() != path:
        raise RunUnavailable('Linked protected file')
    flags = (os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0)
             | getattr(os, 'O_NONBLOCK', 0) | getattr(os, 'O_BINARY', 0))
    descriptor = os.open(path, flags)
    try:
        source = os.fdopen(descriptor, 'rb')
    except BaseException:
        os.close(descriptor)
        raise
    copy = None
    try:
        before = os.fstat(source.fileno())
        path_before = path.stat(follow_symlinks=False)
        if (not stat.S_ISREG(before.st_mode) or before.st_nlink != 1
                or not 0 <= before.st_size <= limit
                or (os.name == 'posix' and before.st_uid != os.geteuid())
                or _cross_api_signature(path_before) != _cross_api_signature(before)):
            raise RunUnavailable('Unsafe protected file')
        root = Path('outputs/runs/artifact_delivery').absolute()
        if root.resolve() != root:
            raise RunUnavailable('Linked delivery storage')
        root.mkdir(parents=True, exist_ok=True, mode=0o700)
        if root.resolve() != root:
            raise RunUnavailable('Linked delivery storage')
        copy = tempfile.TemporaryFile(mode='w+b', dir=root)
        remaining = before.st_size
        while remaining:
            block = _read(source, min(BLOCK_BYTES, remaining))
            if not block or len(block) > remaining:
                raise RunUnavailable('Protected file changed during validation')
            copy.write(block)
            remaining -= len(block)
        if _read(source, 1):
            raise RunUnavailable('Protected file grew during validation')
        copy.seek(0)
        checksum, size = (digest_callback(copy) if digest_callback else bounded_digest(copy, limit))
        if size != before.st_size or (expected is not None and (checksum, size) != expected):
            raise RunUnavailable('Protected file integrity mismatch')
        after = os.fstat(source.fileno())
        path_after = path.stat(follow_symlinks=False)
        if (path.resolve() != path or signature(after) != signature(before)
                or signature(path_after) != signature(path_before)
                or _cross_api_signature(path_after) != _cross_api_signature(after)):
            raise RunUnavailable('Protected file changed during validation')
        copy.seek(0)
        result = copy
        copy = None
        return result, checksum, size
    finally:
        source.close()
        if copy is not None:
            copy.close()
