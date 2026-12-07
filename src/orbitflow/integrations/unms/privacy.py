"""Fail-closed path/privacy checks. No ACL or host configuration changes."""
import ctypes
from ctypes import wintypes
import os
from pathlib import Path
import re
import stat


class StageError(Exception):
    pass


def link_free(path):
    path = Path(path)
    if not path.is_absolute():
        raise StageError('absolute storage path required')
    for part in (*reversed(path.parents), path):
        info = part.lstat()
        if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & 0x400:
            raise StageError('linked or reparse storage rejected')
    return path


def _windows_descriptor(path):
    adv = ctypes.WinDLL('advapi32', use_last_error=True)
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    pointer = ctypes.c_void_p
    adv.GetNamedSecurityInfoW.argtypes = [wintypes.LPWSTR, wintypes.DWORD, wintypes.DWORD,
        pointer, pointer, pointer, pointer, ctypes.POINTER(pointer)]
    adv.GetNamedSecurityInfoW.restype = wintypes.DWORD
    adv.ConvertSecurityDescriptorToStringSecurityDescriptorW.argtypes = [pointer, wintypes.DWORD,
        wintypes.DWORD, ctypes.POINTER(wintypes.LPWSTR), pointer]
    adv.ConvertSecurityDescriptorToStringSecurityDescriptorW.restype = wintypes.BOOL
    adv.OpenProcessToken.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)]
    adv.OpenProcessToken.restype = wintypes.BOOL
    adv.GetTokenInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, pointer, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
    adv.GetTokenInformation.restype = wintypes.BOOL
    adv.ConvertSidToStringSidW.argtypes = [pointer, ctypes.POINTER(wintypes.LPWSTR)]
    adv.ConvertSidToStringSidW.restype = wintypes.BOOL
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.LocalFree.argtypes = [pointer]
    kernel.LocalFree.restype = pointer
    token = wintypes.HANDLE()
    descriptor = pointer()
    text = wintypes.LPWSTR()
    sid_text = wintypes.LPWSTR()
    try:
        if not adv.OpenProcessToken(kernel.GetCurrentProcess(), 8, ctypes.byref(token)):
            raise OSError()
        needed = wintypes.DWORD()
        adv.GetTokenInformation(token, 1, None, 0, ctypes.byref(needed))
        buffer = ctypes.create_string_buffer(needed.value)
        if not adv.GetTokenInformation(token, 1, buffer, needed, ctypes.byref(needed)):
            raise OSError()
        sid_pointer = ctypes.cast(buffer, ctypes.POINTER(pointer))[0]
        if not adv.ConvertSidToStringSidW(sid_pointer, ctypes.byref(sid_text)):
            raise OSError()
        if adv.GetNamedSecurityInfoW(str(path), 1, 5, None, None, None, None, ctypes.byref(descriptor)):
            raise OSError()
        if not adv.ConvertSecurityDescriptorToStringSecurityDescriptorW(descriptor, 1, 5, ctypes.byref(text), None):
            raise OSError()
        return text.value, sid_text.value
    finally:
        for item in (descriptor, text, sid_text):
            if item:
                kernel.LocalFree(ctypes.cast(item, pointer))
        if token:
            kernel.CloseHandle(token)


def check_sddl(descriptor, user_sid):
    # Reject NULL/missing DACL and conditional/object/callback grants. An
    # explicit empty DACL is secure but cannot support collection; reject too.
    if 'D:' not in descriptor or 'NO_ACCESS_CONTROL' in descriptor:
        raise StageError('private storage unqualified')
    dacl = descriptor.split('D:', 1)[1].split('S:', 1)[0]
    aces = re.findall(r'\(([^()]*)\)', dacl)
    if not aces:
        raise StageError('private storage unqualified')
    allowed = {user_sid, 'SY', 'BA', 'S-1-5-18', 'S-1-5-32-544'}
    for ace in aces:
        fields = ace.split(';')
        if len(fields) != 6 or fields[0] not in {'A', 'D'}:
            raise StageError('private storage unqualified')
        if fields[0] == 'A' and fields[5] not in allowed:
            raise StageError('private storage unqualified')


def private_path(path):
    try:
        path = link_free(path)
        info = path.lstat()
        if os.name == 'nt':
            descriptor, sid = _windows_descriptor(path)
            check_sddl(descriptor, sid)
        elif os.name == 'posix':
            if info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) & 0o077:
                raise StageError('private storage unqualified')
        else:
            raise StageError('private storage unsupported')
        return path
    except StageError:
        raise
    except Exception:
        raise StageError('private storage qualification failed') from None
