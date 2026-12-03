"""Restore an existing WeChat window before launching another client."""

import ctypes as C
from ctypes import wintypes as W
import os
import base64
import subprocess
from pathlib import Path
from PySide6.QtCore import QFileInfo
from native import user, kernel, bind

ENUMPROC = C.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
bind(user, "EnumWindows", W.BOOL, [ENUMPROC, W.LPARAM])
bind(user, "GetWindow", W.HWND, [W.HWND, W.UINT])
bind(user, "GetWindowTextW", C.c_int, [W.HWND, W.LPWSTR, C.c_int])
bind(user, "GetWindowLongPtrW", C.c_ssize_t, [W.HWND, C.c_int])
bind(user, "ShowWindowAsync", W.BOOL, [W.HWND, C.c_int])
bind(user, "SetForegroundWindow", W.BOOL, [W.HWND])
bind(user, "IsIconic", W.BOOL, [W.HWND])
bind(user, "AllowSetForegroundWindow", W.BOOL, [W.DWORD])


class WindowPlacement(C.Structure):
    _fields_ = [
        ("length", W.UINT),
        ("flags", W.UINT),
        ("show", W.UINT),
        ("minimum", W.POINT),
        ("maximum", W.POINT),
        ("normal", W.RECT),
    ]


bind(user, "GetWindowPlacement", W.BOOL, [W.HWND, C.POINTER(WindowPlacement)])


def window_rect(hwnd):
    rect = W.RECT()
    user.GetWindowRect(hwnd, C.byref(rect))
    if user.IsIconic(hwnd):
        placement = WindowPlacement(length=C.sizeof(WindowPlacement))
        if user.GetWindowPlacement(hwnd, C.byref(placement)):
            return placement.normal
    return rect


def invoke_wechat_tray(hwnd):
    script = "$wheelWindow = [IntPtr]::new(" + str(int(hwnd)) + ")" + chr(10)
    script += Path(__file__).with_name("wechat_tray.ps1").read_text(encoding="utf-8-sig")
    encoded = base64.b64encode(script.encode("utf-16le")).decode("ascii")
    powershell = (
        Path(os.environ.get("SystemRoot", "C:/Windows"))
        / "System32/WindowsPowerShell/v1.0/powershell.exe"
    )
    try:
        result = subprocess.run(
            [str(powershell), "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded],
            capture_output=True,
            creationflags=subprocess.CREATE_NO_WINDOW,
            timeout=8,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError("微信托盘恢复超时，请从微信托盘图标打开。") from exc
    if result.returncode or result.stdout.strip() != b"restored":
        raise RuntimeError("无法通过微信托盘恢复，请从微信托盘图标打开，避免重复启动。")


def wechat_target(path):
    if Path(path).suffix.lower() == ".lnk":
        path = QFileInfo(path).symLinkTarget()
    if Path(path).name.casefold() not in ("wechat.exe", "weixin.exe"):
        return
    return os.path.normcase(os.path.abspath(path))


def main_window_score(cls, title, owner, style, exstyle, width, height):
    if owner or exstyle & 134217856 or not style & 12582912:
        return 0
    if width < 250 or height < 250:
        return 0
    if cls != "WeChatMainWndForPC" and not (
        cls.startswith("Qt")
        and cls.endswith("QWindowIcon")
        and title in ("微信", "WeChat", "Weixin")
    ):
        return 0
    return width * height


def find_wechat_window(target):
    candidates = []
    process_paths = {}

    @ENUMPROC
    def visit(hwnd, unused):
        pid = W.DWORD()
        user.GetWindowThreadProcessId(hwnd, C.byref(pid))
        if pid.value not in process_paths:
            process_paths[pid.value] = None
            handle = kernel.OpenProcess(4096, False, pid.value)
            if handle:
                try:
                    path = C.create_unicode_buffer(32768)
                    size = W.DWORD(len(path))
                    if kernel.QueryFullProcessImageNameW(handle, 0, path, C.byref(size)):
                        process_paths[pid.value] = os.path.normcase(os.path.abspath(path.value))
                finally:
                    kernel.CloseHandle(handle)
        if process_paths[pid.value] != target:
            return True
        cls = C.create_unicode_buffer(256)
        title = C.create_unicode_buffer(512)
        user.GetClassNameW(hwnd, cls, len(cls))
        user.GetWindowTextW(hwnd, title, len(title))
        rect = window_rect(hwnd)
        score = main_window_score(
            cls.value,
            title.value,
            user.GetWindow(hwnd, 4),
            user.GetWindowLongPtrW(hwnd, -16),
            user.GetWindowLongPtrW(hwnd, -20),
            rect.right - rect.left,
            rect.bottom - rect.top,
        )
        if score:
            candidates.append((score, int(hwnd)))
        return True

    user.EnumWindows(visit, 0)
    return max(candidates)[1] if candidates else None


def activate_existing_wechat(path):
    target = wechat_target(path)
    if not target:
        return False
    hwnd = find_wechat_window(target)
    if not hwnd:
        return False
    pid = W.DWORD()
    user.GetWindowThreadProcessId(hwnd, C.byref(pid))
    user.AllowSetForegroundWindow(pid.value)
    invoke_wechat_tray(hwnd)
    return True
