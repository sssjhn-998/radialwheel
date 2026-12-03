"""Replace prior instances from this deployment, preserving the new launcher."""

import ctypes as C
from ctypes import wintypes as W
import os
from pathlib import Path
from native import kernel, bind


class ProcessEntry(C.Structure):
    _fields_ = [
        ("size", W.DWORD),
        ("usage", W.DWORD),
        ("pid", W.DWORD),
        ("heap", C.c_size_t),
        ("module", W.DWORD),
        ("threads", W.DWORD),
        ("parent", W.DWORD),
        ("priority", W.LONG),
        ("flags", W.DWORD),
        ("name", W.WCHAR * 260),
    ]


bind(kernel, "CreateToolhelp32Snapshot", W.HANDLE, [W.DWORD, W.DWORD])
bind(kernel, "Process32FirstW", W.BOOL, [W.HANDLE, C.POINTER(ProcessEntry)])
bind(kernel, "Process32NextW", W.BOOL, [W.HANDLE, C.POINTER(ProcessEntry)])
bind(kernel, "TerminateProcess", W.BOOL, [W.HANDLE, W.UINT])
bind(kernel, "WaitForSingleObject", W.DWORD, [W.HANDLE, W.DWORD])
bind(kernel, "ProcessIdToSessionId", W.BOOL, [W.DWORD, C.POINTER(W.DWORD)])
bind(kernel, "ReleaseMutex", W.BOOL, [W.HANDLE])


def normalized(path):
    return os.path.normcase(os.path.abspath(path))


def deployment_paths(executable):
    exe = Path(executable).resolve()
    root = exe.parent.parent if exe.parent.name.lower() == "dist" else exe.parent
    return {normalized(exe), normalized(root / exe.name), normalized(root / "dist" / exe.name)}


def process_snapshot():
    snapshot = kernel.CreateToolhelp32Snapshot(2, 0)
    if snapshot in (None, C.c_void_p(-1).value):
        raise C.WinError(C.get_last_error())
    result = []
    try:
        entry = ProcessEntry(size=C.sizeof(ProcessEntry))
        found = kernel.Process32FirstW(snapshot, C.byref(entry))
        while found:
            result.append({"pid": entry.pid, "parent": entry.parent, "name": entry.name})
            found = kernel.Process32NextW(snapshot, C.byref(entry))
        return result
    finally:
        kernel.CloseHandle(snapshot)


def prior_candidates(entries, pid, name):
    parents = {entry["pid"]: entry["parent"] for entry in entries}
    protected = set()
    while pid and pid not in protected:
        protected.add(pid)
        pid = parents.get(pid, 0)
    return [
        entry
        for entry in entries
        if entry["pid"] not in protected
        if entry["name"].casefold() == name.casefold()
    ]


def terminate_previous(executable):
    allowed = deployment_paths(executable)
    session = W.DWORD()
    if not kernel.ProcessIdToSessionId(os.getpid(), C.byref(session)):
        raise C.WinError(C.get_last_error())
    stopped = []
    for entry in prior_candidates(process_snapshot(), os.getpid(), Path(executable).name):
        other_session = W.DWORD()
        if (
            not kernel.ProcessIdToSessionId(entry["pid"], C.byref(other_session))
            or other_session.value != session.value
        ):
            continue
        handle = kernel.OpenProcess(1052673, False, entry["pid"])
        if not handle:
            continue
        try:
            path = C.create_unicode_buffer(32768)
            size = W.DWORD(len(path))
            if (
                not kernel.QueryFullProcessImageNameW(handle, 0, path, C.byref(size))
                or normalized(path.value) not in allowed
            ):
                continue
            if kernel.WaitForSingleObject(handle, 0) == 0:
                continue
            if not kernel.TerminateProcess(handle, 0):
                raise C.WinError(C.get_last_error())
            if kernel.WaitForSingleObject(handle, 3000) != 0:
                raise RuntimeError("旧轮盘进程未能结束，请稍后重试。")
            stopped.append(entry["pid"])
        finally:
            kernel.CloseHandle(handle)
    return stopped
