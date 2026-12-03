"""Windows low-level hooks. Callbacks do no disk IO or process inspection."""

import ctypes as C
from ctypes import wintypes as W
import os
import threading
import time
from collections import deque
from core import Gesture
from PySide6.QtCore import QThread, Signal

user = C.WinDLL("user32", use_last_error=True)
kernel = C.WinDLL("kernel32", use_last_error=True)
advapi = C.WinDLL("advapi32", use_last_error=True)
ULONG_PTR = C.c_size_t
LRESULT = C.c_ssize_t
HOOKPROC = C.WINFUNCTYPE(LRESULT, C.c_int, W.WPARAM, W.LPARAM)
INPUT_TAG = 1380210508


class Mouse(C.Structure):
    _fields_ = [
        ("pt", W.POINT),
        ("mouseData", W.DWORD),
        ("flags", W.DWORD),
        ("time", W.DWORD),
        ("extra", ULONG_PTR),
    ]


class Keyboard(C.Structure):
    _fields_ = [
        ("vkCode", W.DWORD),
        ("scanCode", W.DWORD),
        ("flags", W.DWORD),
        ("time", W.DWORD),
        ("extra", ULONG_PTR),
    ]


class MouseInput(C.Structure):
    _fields_ = [
        ("dx", W.LONG),
        ("dy", W.LONG),
        ("data", W.DWORD),
        ("flags", W.DWORD),
        ("time", W.DWORD),
        ("extra", ULONG_PTR),
    ]


class KeyInput(C.Structure):
    _fields_ = [
        ("vk", W.WORD),
        ("scan", W.WORD),
        ("flags", W.DWORD),
        ("time", W.DWORD),
        ("extra", ULONG_PTR),
    ]


class InputUnion(C.Union):
    _fields_ = [("mi", MouseInput), ("ki", KeyInput)]


class Input(C.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", W.DWORD), ("u", InputUnion)]


class MonitorInfo(C.Structure):
    _fields_ = [
        ("cbSize", W.DWORD),
        ("rcMonitor", W.RECT),
        ("rcWork", W.RECT),
        ("flags", W.DWORD),
        ("device", W.WCHAR * 32),
    ]


def bind(dll, name, result, args):
    fn = getattr(dll, name)
    fn.restype, fn.argtypes = result, args
    return fn


bind(user, "SetWindowsHookExW", W.HANDLE, [C.c_int, HOOKPROC, W.HINSTANCE, W.DWORD])
bind(user, "CallNextHookEx", LRESULT, [W.HANDLE, C.c_int, W.WPARAM, W.LPARAM])
bind(user, "UnhookWindowsHookEx", W.BOOL, [W.HANDLE])
bind(user, "GetForegroundWindow", W.HWND, [])
bind(user, "IsWindowVisible", W.BOOL, [W.HWND])
bind(user, "ShowWindow", W.BOOL, [W.HWND, C.c_int])
bind(user, "GetAsyncKeyState", W.SHORT, [C.c_int])
bind(user, "GetWindowThreadProcessId", W.DWORD, [W.HWND, C.POINTER(W.DWORD)])
bind(user, "GetWindowRect", W.BOOL, [W.HWND, C.POINTER(W.RECT)])
bind(user, "GetClassNameW", C.c_int, [W.HWND, W.LPWSTR, C.c_int])
bind(user, "MonitorFromWindow", W.HANDLE, [W.HWND, W.DWORD])
bind(user, "MonitorFromPoint", W.HANDLE, [W.POINT, W.DWORD])
bind(user, "GetMonitorInfoW", W.BOOL, [W.HANDLE, C.POINTER(MonitorInfo)])
bind(user, "SendInput", W.UINT, [W.UINT, C.POINTER(Input), C.c_int])
bind(user, "SetTimer", ULONG_PTR, [W.HWND, ULONG_PTR, W.UINT, C.c_void_p])
bind(user, "KillTimer", W.BOOL, [W.HWND, ULONG_PTR])
bind(user, "PostThreadMessageW", W.BOOL, [W.DWORD, W.UINT, W.WPARAM, W.LPARAM])
bind(user, "GetMessageW", W.BOOL, [C.POINTER(W.MSG), W.HWND, W.UINT, W.UINT])
bind(user, "PeekMessageW", W.BOOL, [C.POINTER(W.MSG), W.HWND, W.UINT, W.UINT, W.UINT])
bind(user, "TranslateMessage", W.BOOL, [C.POINTER(W.MSG)])
bind(user, "DispatchMessageW", LRESULT, [C.POINTER(W.MSG)])
bind(kernel, "GetModuleHandleW", W.HMODULE, [W.LPCWSTR])
bind(kernel, "GetCurrentThreadId", W.DWORD, [])
bind(kernel, "GetCurrentProcess", W.HANDLE, [])
bind(kernel, "OpenProcess", W.HANDLE, [W.DWORD, W.BOOL, W.DWORD])
bind(
    kernel, "QueryFullProcessImageNameW", W.BOOL, [W.HANDLE, W.DWORD, W.LPWSTR, C.POINTER(W.DWORD)]
)
bind(kernel, "CloseHandle", W.BOOL, [W.HANDLE])
bind(kernel, "CreateMutexW", W.HANDLE, [C.c_void_p, W.BOOL, W.LPCWSTR])
bind(advapi, "OpenProcessToken", W.BOOL, [W.HANDLE, W.DWORD, C.POINTER(W.HANDLE)])
bind(
    advapi,
    "GetTokenInformation",
    W.BOOL,
    [W.HANDLE, C.c_int, C.c_void_p, W.DWORD, C.POINTER(W.DWORD)],
)


def pressed(vk):
    return bool(user.GetAsyncKeyState(vk) & 32768)


def send(inputs):
    for event in inputs:
        field = event.mi if event.type == 0 else event.ki
        if field.extra:
            continue
        field.extra = INPUT_TAG
    array = (Input * len(inputs))(*inputs)
    if user.SendInput(len(inputs), array, C.sizeof(Input)) != len(inputs):
        raise OSError("Windows 拒绝补发输入；可能存在权限差异")


def mouse_input(flags):
    v = Input(type=0)
    v.mi.flags = flags
    return v


def mouse_down():
    send([mouse_input(2)])


def mouse_click():
    send([mouse_input(2), mouse_input(4)])


def send_keys(keys):
    held = [vk for vk in (162, 163, 160, 161, 164, 165, 91, 92) if pressed(vk)]
    events = []
    for vk in held:
        v = Input(type=1)
        v.ki.vk, v.ki.flags = vk, 2
        events.append(v)
    for vk in keys:
        v = Input(type=1)
        v.ki.vk = vk
        events.append(v)
    for vk in reversed(keys):
        v = Input(type=1)
        v.ki.vk, v.ki.flags = vk, 2
        events.append(v)
    for vk in held:
        v = Input(type=1)
        v.ki.vk = vk
        events.append(v)
    send(events)


def monitor_at(point):
    info = MonitorInfo(cbSize=C.sizeof(MonitorInfo))
    if not user.GetMonitorInfoW(user.MonitorFromPoint(W.POINT(*point), 2), C.byref(info)):
        raise C.WinError(C.get_last_error())
    return info


def elevated(process):
    token = W.HANDLE()
    if not advapi.OpenProcessToken(process, 8, C.byref(token)):
        return True
    try:
        value, size = W.DWORD(), W.DWORD()
        if not advapi.GetTokenInformation(
            token, 20, C.byref(value), C.sizeof(value), C.byref(size)
        ):
            return True
        return bool(value.value)
    finally:
        kernel.CloseHandle(token)


def eligible(config):
    hwnd = user.GetForegroundWindow()
    if not hwnd:
        return hwnd, False
    pid = W.DWORD()
    user.GetWindowThreadProcessId(hwnd, C.byref(pid))
    if pid.value == os.getpid():
        return hwnd, False
    process = kernel.OpenProcess(4096, False, pid.value)
    if not process:
        return hwnd, False
    try:
        buf, size = C.create_unicode_buffer(32768), W.DWORD(32768)
        if not kernel.QueryFullProcessImageNameW(process, 0, buf, C.byref(size)) or elevated(
            process
        ):
            return hwnd, False
        name = os.path.basename(buf.value).casefold()
    finally:
        kernel.CloseHandle(process)
    if name in {s.casefold() for s in config["blocked_processes"]}:
        return hwnd, False
    if config["allowed_processes"]:
        if name not in {s.casefold() for s in config["allowed_processes"]}:
            return hwnd, False
    klass = C.create_unicode_buffer(256)
    user.GetClassNameW(hwnd, klass, 256)
    if config["exclude_fullscreen"] and klass.value not in ("Progman", "WorkerW", "Shell_TrayWnd"):
        rect = W.RECT()
        info = MonitorInfo(cbSize=C.sizeof(MonitorInfo))
        if user.GetWindowRect(hwnd, C.byref(rect)) and user.GetMonitorInfoW(
            user.MonitorFromWindow(hwnd, 2), C.byref(info)
        ):
            m = info.rcMonitor
            if (
                rect.left <= m.left
                and rect.top <= m.top
                and rect.right >= m.right
                and rect.bottom >= m.bottom
            ):
                return hwnd, False
    return hwnd, True


class Hooks(QThread):
    opened = Signal(object)
    finished_gesture = Signal(object)
    hidden = Signal()
    error = Signal(str)

    def __init__(self, config):
        super().__init__()
        self.config = config
        self.enabled = True
        self.engine = Gesture(config)
        self.thread_id = 0
        self.stopping = False
        self.position = (0, 0)
        self.cached = (0, False)
        self.esc_consumed = False
        self.installed = False
        self.trace = deque(maxlen=100)
        self.tick_count = 0
        self.restart_requested = False
        self.trace_event("created")

    def trace_event(self, event, **details):
        self.trace.append({"time": round(time.time(), 3), "event": event, **details})

    def refresh(self):
        while not self.stopping:
            try:
                self.cached = eligible(self.config)
            except Exception:
                self.cached = (0, False)
            time.sleep(0.15)

    def react(self, action):
        if action:
            self.trace_event("transition", action=action, state=self.engine.state)
        if action == "drag":
            mouse_down()
            return
        if action == "click":
            mouse_click()
            return
        if action == "show":
            self.opened.emit((self.engine.origin, self.engine.target))
            return
        if action == "execute":
            selection = self.engine.selection
            selection.update(self.position, self.engine.origin)
            self.finished_gesture.emit(
                (self.position, self.engine.origin, self.engine.target, selection.snapshot())
            )
            return
        if action == "hide":
            self.hidden.emit()

    def mouse_callback(self, code, event, data):
        try:
            if code >= 0:
                m = C.cast(data, C.POINTER(Mouse)).contents
                if event in (513, 514):
                    self.trace_event(
                        "left",
                        down=event == 513,
                        flags=int(m.flags),
                        own=m.extra == INPUT_TAG,
                        ctrl=pressed(17),
                        allowed=self.cached[1],
                        cached_target=self.cached[0],
                        foreground=user.GetForegroundWindow(),
                        enabled=self.enabled,
                        state=self.engine.state,
                    )
                if m.extra != INPUT_TAG:
                    if self.config.get("accept_injected_input", True) or not m.flags & 1:
                        self.position = m.pt.x, m.pt.y
                        e = self.engine
                        if event == 513 and e.state == "idle":
                            hwnd, allowed = self.cached
                            if (
                                self.enabled
                                and allowed
                                and user.GetForegroundWindow() == hwnd
                                and pressed(17)
                            ):
                                if not any((pressed(k) for k in (16, 18, 91, 92))):
                                    e.config = self.config
                                    e.down(time.monotonic(), self.position, hwnd)
                                    return 1
                        elif event == 512:
                            self.react(e.move(self.position))
                        elif event == 514 and e.state != "idle":
                            if user.GetForegroundWindow() != e.target or not self.enabled:
                                e.cancel()
                            self.react(e.up())
                            return 1
        except Exception as exc:
            self.trace_event("mouse-error", message=str(exc))
            self.engine.cancel()
            self.hidden.emit()
            self.error.emit(str(exc))
        return user.CallNextHookEx(None, code, event, data)

    def key_callback(self, code, event, data):
        try:
            if code >= 0:
                k = C.cast(data, C.POINTER(Keyboard)).contents
                if k.extra != INPUT_TAG:
                    if self.config.get("accept_injected_input", True) or not k.flags & 16:
                        if k.vkCode == 27:
                            if event in (256, 260) and self.engine.cancel():
                                self.esc_consumed = True
                                self.hidden.emit()
                                return 1
                            if self.esc_consumed:
                                if event in (257, 261):
                                    self.esc_consumed = False
                                return 1
                        if (
                            k.vkCode in (17, 162, 163)
                            and event in (257, 261)
                            and self.engine.state == "pending"
                        ):
                            if user.GetForegroundWindow() == self.engine.target and self.enabled:
                                self.engine.state = "idle"
                                mouse_down()
                            else:
                                self.engine.cancel()
        except Exception as exc:
            self.engine.cancel()
            self.hidden.emit()
            self.error.emit(str(exc))
        return user.CallNextHookEx(None, code, event, data)

    def run(self):
        queued = W.MSG()
        user.PeekMessageW(C.byref(queued), None, 0, 0, 0)
        self.thread_id = kernel.GetCurrentThreadId()
        self._mouse_cb, self._key_cb = HOOKPROC(self.mouse_callback), HOOKPROC(self.key_callback)
        module = kernel.GetModuleHandleW(None)
        mouse = user.SetWindowsHookExW(14, self._mouse_cb, module, 0)
        keyboard = user.SetWindowsHookExW(13, self._key_cb, module, 0)
        timer = user.SetTimer(None, 0, 10, None)
        if not mouse or not keyboard or not timer:
            self.error.emit("无法安装全局钩子；请退出后重试。错误：" + str(C.get_last_error()))
        else:
            self.installed = True
            self.trace_event("installed")
            threading.Thread(target=self.refresh, daemon=True).start()
        try:
            msg = W.MSG()
            while (
                not self.stopping
                and mouse
                and keyboard
                and timer
                and user.GetMessageW(C.byref(msg), None, 0, 0) > 0
            ):
                if msg.message == 275:
                    self.tick_count += 1
                    try:
                        e = self.engine
                        if self.restart_requested and e.state == "idle" and not pressed(1):
                            new_mouse = user.SetWindowsHookExW(14, self._mouse_cb, module, 0)
                            new_keyboard = user.SetWindowsHookExW(13, self._key_cb, module, 0)
                            if new_mouse and new_keyboard:
                                user.UnhookWindowsHookEx(mouse)
                                user.UnhookWindowsHookEx(keyboard)
                                mouse, keyboard = new_mouse, new_keyboard
                                self.trace_event("reinstalled")
                            else:
                                if new_mouse:
                                    user.UnhookWindowsHookEx(new_mouse)
                                if new_keyboard:
                                    user.UnhookWindowsHookEx(new_keyboard)
                                self.error.emit("监听重启失败，请退出后重新启动程序")
                            self.restart_requested = False
                        self.react(
                            e.tick(
                                time.monotonic(),
                                pressed(17),
                                user.GetForegroundWindow() == e.target,
                                self.enabled,
                            )
                        )
                    except Exception as exc:
                        self.engine.cancel()
                        self.hidden.emit()
                        self.error.emit(str(exc))
                else:
                    user.TranslateMessage(C.byref(msg))
                    user.DispatchMessageW(C.byref(msg))
        finally:
            self.trace_event("stopped")
            self.stopping = True
            self.installed = False
            if mouse:
                user.UnhookWindowsHookEx(mouse)
            if keyboard:
                user.UnhookWindowsHookEx(keyboard)
            if timer:
                user.KillTimer(None, timer)

    def stop(self):
        self.stopping = True
        if self.thread_id:
            user.PostThreadMessageW(self.thread_id, 18, 0, 0)
        self.wait(2000)
