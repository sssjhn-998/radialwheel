import argparse
import ctypes
import json
import logging
import math
import os
from pathlib import Path
import subprocess
import sys
import time

if sys.platform != "win32":
    raise SystemExit("RadialWheel 仅支持 Windows 10/11")
try:
    ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
except (AttributeError, OSError):
    pass
from PySide6.QtCore import Qt, QTimer, QPointF, QRectF, QObject, Signal, Slot, QThread
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QFont, QIcon, QPixmap, QCursor
from PySide6.QtWidgets import (
    QApplication,
    QWidget,
    QSystemTrayIcon,
    QMenu,
    QDialog,
    QVBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QMessageBox,
)
from core import DEFAULT, validate, sector, hotkey_keys, screen_index
from native import Hooks, user, kernel, monitor_at, pressed, send_keys
from theme import paint_wheel, item_icon
from settings_ui import SettingsDialog
from single_instance import SingleInstance
from app_catalog import launch_program
from branding import app_icon
from radial_layout import WheelSelection, outer_radius
from deployment import load_initial_config


def screen_for_monitor(info):
    screens = QApplication.screens()
    candidates = []
    for screen in screens:
        g = screen.geometry()
        candidates.append((g.x(), g.y(), g.width(), g.height(), screen.devicePixelRatio()))
    r = info.rcMonitor
    index = screen_index((r.left, r.top, r.right, r.bottom), candidates)
    return screens[index] if index is not None else None


def ensure_window_visible(widget, activate=False):
    """Override STARTUPINFO SW_HIDE after Qt's first native ShowWindow call.

    Qt can report isVisible=True even when Windows honored a hidden launcher.
    The overlay must keep the foreground app active; settings may activate.
    """

    hwnd = int(widget.winId())
    if not user.IsWindowVisible(hwnd):
        user.ShowWindow(hwnd, 5 if activate else 4)
    return bool(user.IsWindowVisible(hwnd))


class Wheel(QWidget):
    def __init__(self, config, hooks):
        super().__init__(
            None,
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowDoesNotAcceptFocus,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.config, self.hooks = config, hooks
        self.origin = (0, 0)
        self.scale = 1
        self.center = QPointF()
        self.selected = -1
        self.active_group = -1
        self.timer = QTimer(self)
        self.timer.setInterval(16)
        self.timer.timeout.connect(self.refresh)

    @Slot(object)
    def open_at(self, payload):
        self.origin, _ = payload
        if self.hooks.engine.state != "active":
            return
        info = monitor_at(self.origin)
        screen = screen_for_monitor(info)
        if screen is None:
            self.hooks.engine.cancel()
            self.hooks.error.emit("无法匹配当前显示器，请检查 Windows 显示缩放设置后重启程序")
            return
        self.scale = screen.devicePixelRatio()
        self.hooks.engine.selection.scale = self.scale
        self.setGeometry(screen.geometry())
        self.center = QPointF(
            (self.origin[0] - info.rcMonitor.left) / self.scale,
            (self.origin[1] - info.rcMonitor.top) / self.scale,
        )
        self.selected = -1
        self.active_group = -1
        self.show()
        visible = ensure_window_visible(self)
        self.hooks.trace_event(
            "wheel-shown",
            visible=visible,
            qt_visible=self.isVisible(),
            gui_thread=QThread.currentThread() == QApplication.instance().thread(),
        )
        self.timer.start()
        self.update()

    def refresh(self):
        value = self.hooks.engine.selection.snapshot()
        if (self.active_group, self.selected) != value:
            self.active_group, self.selected = value
            self.update()

    @Slot()
    def hide(self):
        self.timer.stop()
        super().hide()

    def paintEvent(self, event):
        p = QPainter(self)
        paint_wheel(p, self.config, self.center, self.selected, self.active_group)


def autorun_command():
    if getattr(sys, "frozen", False):
        return subprocess.list2cmdline([sys.executable])
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    return subprocess.list2cmdline(
        [str(pythonw if pythonw.exists() else sys.executable), str(Path(__file__).resolve())]
    )


def autorun_enabled():
    import winreg

    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, "Software\\Microsoft\\Windows\\CurrentVersion\\Run"
        ) as key:
            value, _ = winreg.QueryValueEx(key, "RadialWheelMVP")
            return value == autorun_command()
    except OSError:
        return False


def set_autorun(enabled):
    import winreg

    with winreg.CreateKey(
        winreg.HKEY_CURRENT_USER, "Software\\Microsoft\\Windows\\CurrentVersion\\Run"
    ) as key:
        if enabled:
            winreg.SetValueEx(key, "RadialWheelMVP", 0, winreg.REG_SZ, autorun_command())
        else:
            try:
                winreg.DeleteValue(key, "RadialWheelMVP")
            except FileNotFoundError:
                pass


class Controller(QObject):
    settings_requested = Signal()

    def __init__(self, app, config_path, preview=False, seed_path=None):
        super().__init__(app)
        self.app, self.path = app, config_path
        self.settings_requested.connect(self.settings, Qt.ConnectionType.QueuedConnection)
        try:
            self.config = load_initial_config(config_path, seed_path)
        except (OSError, ValueError) as exc:
            QMessageBox.critical(
                None, "配置错误", f"{config_path}\n{exc}\n\n请修复配置后重新启动；不会覆盖原配置。"
            )
            raise SystemExit(1)
        legacy = {"background": "#F5080B10", "accent": "#45DCFF", "foreground": "#DDEBF5"}
        if all((self.config[key] == value for key, value in legacy.items())):
            self.config.update({key: DEFAULT[key] for key in legacy})
        self.hooks = Hooks(self.config)
        self.wheel = Wheel(self.config, self.hooks)
        self.pending = None
        self.dialog = None
        self.paused = False
        self.preview = preview
        self.tray = QSystemTrayIcon(app_icon(), app)
        self.menu = menu = QMenu()
        menu.setStyleSheet(
            "QMenu { background:white; color:#1D1D1F; border:1px solid #DEDEE3; border-radius:10px; padding:6px; } QMenu::item { padding:9px 28px; border-radius:6px; } QMenu::item:selected { background:#007AFF; color:white; } QMenu::separator { height:1px; background:#E5E5EA; margin:5px; }"
        )
        self.pause_action = menu.addAction("暂停监听")
        self.pause_action.setCheckable(True)
        self.pause_action.toggled.connect(self.pause)
        menu.addAction("配置轮盘…", self.request_settings)
        menu.addAction("重新启用监听", self.restart_listener)
        self.startup_action = startup = menu.addAction("开机启动（当前用户）")
        startup.setCheckable(True)
        startup.setChecked(autorun_enabled())
        startup.toggled.connect((lambda enabled: self.startup(enabled, startup)))
        menu.addSeparator()
        self.quit_action = menu.addAction("退出软件", self.quit)
        self.tray.setContextMenu(menu)
        self.tray.setToolTip("快捷轮盘 · Ctrl + 左键静止长按")
        self.tray.activated.connect(self.tray_activated)
        self.tray.show()
        self.hooks.opened.connect(self.wheel.open_at, Qt.ConnectionType.QueuedConnection)
        self.hooks.hidden.connect(self.wheel.hide, Qt.ConnectionType.QueuedConnection)
        self.hooks.finished_gesture.connect(self.release, Qt.ConnectionType.QueuedConnection)
        self.hooks.error.connect(self.notify_error, Qt.ConnectionType.QueuedConnection)
        self.action_timer = QTimer()
        self.action_timer.setInterval(30)
        self.action_timer.timeout.connect(self.try_action)
        if not preview:
            self.hooks.start()
            self.tray.showMessage(
                "快捷轮盘已启动",
                f"按住 Ctrl，再静止长按左键 {self.config['hold_ms']}ms；右键托盘图标可配置或退出。",
            )
        app.aboutToQuit.connect(self.hooks.stop)

    @Slot(str)
    def notify_error(self, text):
        logging.error(text)
        self.tray.showMessage("快捷轮盘", text, QSystemTrayIcon.MessageIcon.Warning)

    @Slot(bool)
    def pause(self, value):
        self.paused = value
        self.hooks.enabled = not value
        self.wheel.hide()
        self.pending = None
        self.tray.setToolTip("快捷轮盘 · 已暂停" if value else "快捷轮盘 · Ctrl + 左键静止长按")

    def restart_listener(self):
        if self.dialog is not None:
            self.notify_error("请先关闭配置窗口，再重新启用监听")
            return
        self.pause_action.setChecked(False)
        self.pause(False)
        self.hooks.restart_requested = True

    def startup(self, enabled, action):
        try:
            set_autorun(enabled)
        except OSError as exc:
            action.blockSignals(True)
            action.setChecked(not enabled)
            action.blockSignals(False)
            if self.dialog is not None:
                self.dialog.set_startup_enabled(not enabled)
            self.notify_error(str(exc))
            return
        action.blockSignals(True)
        action.setChecked(enabled)
        action.blockSignals(False)
        if self.dialog is not None:
            self.dialog.set_startup_enabled(enabled)

    @Slot(object)
    def release(self, payload):
        self.hooks.trace_event(
            "release-slot", gui_thread=QThread.currentThread() == self.app.thread()
        )
        point, origin, target = payload[:3]
        self.wheel.hide()
        try:
            info = monitor_at(origin)
            screen = screen_for_monitor(info)
            if screen is None:
                return
            scale = screen.devicePixelRatio()
        except OSError:
            pass
        else:
            if len(payload) > 3:
                _, index = payload[3]
            else:
                selection = WheelSelection(self.config, scale)
                _, index = selection.update(point, origin)
            if index < 0 or self.paused:
                return
            self.pending = self.config["items"][index], target, origin, time.monotonic()
            self.action_timer.start()

    def try_action(self):
        if not self.pending:
            self.action_timer.stop()
            return
        item, target, origin, started = self.pending
        if user.GetForegroundWindow() != target:
            self.pending = None
            self.action_timer.stop()
            return
        if time.monotonic() - started < 0.05:
            return
        self.pending = None
        self.action_timer.stop()
        try:
            t = item["type"]
            if t == "program":
                launch_program(item["path"], item.get("args", []))
                return
            if t == "hotkey":
                send_keys(hotkey_keys(item["keys"]))
                return
            if t == "settings":
                os.startfile("ms-settings:")
                return
            if t == "screenshot":
                info = monitor_at(origin)
                screen = screen_for_monitor(info)
                if screen is None:
                    raise RuntimeError("显示器已断开，本次截图取消")
                pix = screen.grabWindow(0)
                if pix.isNull():
                    raise RuntimeError("截图失败")
                QApplication.clipboard().setPixmap(pix)
                self.tray.showMessage("快捷轮盘", "触发所在屏幕已复制到剪贴板")
                return
        except (OSError, ValueError, RuntimeError) as exc:
            self.notify_error(str(exc))

    @Slot()
    def request_settings(self):
        self.settings_requested.emit()

    @Slot(QSystemTrayIcon.ActivationReason)
    def tray_activated(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self.request_settings()
            return
        if reason == QSystemTrayIcon.ActivationReason.Context:
            self.menu.popup(QCursor.pos())

    @Slot()
    def settings(self):
        if QThread.currentThread() != self.app.thread():
            self.request_settings()
            return
        self.hooks.trace_event("settings-request", gui_thread=True)
        if self.dialog is not None:
            self.dialog.showNormal()
            ensure_window_visible(self.dialog, activate=True)
            self.dialog.raise_()
            self.dialog.activateWindow()
            return
        self.wheel.hide()
        self.pending = None
        try:
            enabled = autorun_enabled()
            self.startup_action.blockSignals(True)
            self.startup_action.setChecked(enabled)
            self.startup_action.blockSignals(False)
            dialog = SettingsDialog(self.config, self.path, startup_enabled=enabled)
        except Exception as exc:
            self.hooks.enabled = not self.paused
            self.notify_error("配置窗口未能打开，监听已恢复：" + str(exc))
            return
        self.dialog = dialog
        dialog.startup_requested.connect(
            (lambda enabled: self.startup(enabled, self.startup_action))
        )
        dialog.applied.connect(self.apply_config)

        def closed(result):
            if dialog.result_config is not None:
                self.config = self.hooks.config = self.wheel.config = dialog.result_config
            self.dialog = None
            self.hooks.enabled = not self.paused
            self.hooks.trace_event("settings-closed", enabled=self.hooks.enabled)

        dialog.finished.connect(closed)
        screen = self.app.screenAt(QCursor.pos()) or self.app.primaryScreen()
        available = screen.availableGeometry()
        dialog.move(available.center() - dialog.rect().center())
        dialog.showNormal()
        visible = ensure_window_visible(dialog, activate=True)
        dialog.raise_()
        dialog.activateWindow()
        self.hooks.trace_event(
            "settings-shown", visible=visible, qt_visible=dialog.isVisible(), gui_thread=True
        )

    @Slot(object)
    def apply_config(self, config):
        self.hooks.engine.cancel()
        self.wheel.hide()
        self.pending = None
        self.config = self.hooks.config = self.wheel.config = config

    def quit(self):
        self.menu.close()
        if self.dialog is not None:
            self.dialog.reject()
            if self.dialog is not None:
                self.dialog.discard()
        self.hooks.enabled = False
        self.pending = None
        self.action_timer.stop()
        self.wheel.hide()
        self.hooks.stop()
        self.tray.hide()
        self.app.quit()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path)
    parser.add_argument("--smoke-test", action="store_true", help="创建界面和钩子，1秒后自动退出")
    parser.add_argument("--preview", type=Path, help="不安装钩子，保存轮盘预览 PNG 后退出")
    parser.add_argument("--settings-preview", type=Path, help="保存图形配置界面截图，不安装钩子")
    parser.add_argument("--diagnostic", type=Path, help="写入手势状态记录，不记录输入文字")
    parser.add_argument("--open-settings", action="store_true", help="启动后直接打开控制中心")
    parser.add_argument("--quit", action="store_true", help="退出已运行的轮盘")
    args = parser.parse_args()
    app = QApplication(sys.argv[:1])
    app.setApplicationName("RadialWheel")
    app.setWindowIcon(app_icon())
    app.setQuitOnLastWindowClosed(False)
    if args.settings_preview:
        dialog = SettingsDialog(validate(DEFAULT), Path("preview-config.json"))
        dialog.show()

        def save_settings_preview():
            dialog.grab().save(str(args.settings_preview))
            app.quit()

        QTimer.singleShot(300, save_settings_preview)
        return app.exec()
    instance = SingleInstance("RadialWheelMVP-2026", app)
    if args.quit:
        return 0 if instance.notify_existing(b"quit\n") else 1
    if not args.preview:
        try:
            if not instance.acquire(
                replace=True, executable=sys.executable if getattr(sys, "frozen", False) else None
            ):
                return 0
        except (OSError, RuntimeError) as exc:
            QMessageBox.warning(None, "快捷轮盘", str(exc))
            return 1
    path = (
        args.config
        or Path(os.environ.get("APPDATA", str(Path.home()))) / "RadialWheel" / "config.json"
    )
    seed_path = (
        Path(sys.executable).with_name("initial-config.json")
        if getattr(sys, "frozen", False) and args.config is None
        else None
    )
    controller = Controller(app, path, bool(args.preview), seed_path)
    instance.activated.connect(controller.request_settings)
    instance.quit_requested.connect(controller.quit)
    if args.diagnostic:

        def write_diagnostic():
            snapshot = {
                "pid": os.getpid(),
                "installed": controller.hooks.installed,
                "ticks": controller.hooks.tick_count,
                "enabled": controller.hooks.enabled,
                "state": controller.hooks.engine.state,
                "paused": controller.paused,
                "active_group": controller.wheel.active_group,
                "selected": controller.wheel.selected,
                "dialog": controller.dialog is not None,
                "wheel_visible": controller.wheel.isVisible(),
                "dialog_visible": controller.dialog.isVisible()
                if controller.dialog is not None
                else False,
                "dialog_native_visible": bool(user.IsWindowVisible(int(controller.dialog.winId())))
                if controller.dialog is not None
                else False,
                "accept_injected_input": controller.config["accept_injected_input"],
                "events": list(controller.hooks.trace),
            }
            args.diagnostic.parent.mkdir(parents=True, exist_ok=True)
            args.diagnostic.write_text(
                json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8"
            )

        diagnostic_timer = QTimer(app)
        diagnostic_timer.timeout.connect(write_diagnostic)
        diagnostic_timer.start(500)
    if args.open_settings:
        QTimer.singleShot(0, controller.request_settings)
    if args.smoke_test:
        QTimer.singleShot(1200, lambda: app.exit(0 if controller.hooks.installed else 2))
    if args.preview:

        def preview():
            screen = app.primaryScreen()
            g = screen.geometry()
            controller.wheel.setGeometry(g)
            controller.wheel.center = QPointF(g.width() / 2, g.height() / 2)
            controller.wheel.selected = 0
            controller.wheel.active_group = 0
            controller.wheel.show()

            def save():
                pix = controller.wheel.grab()
                x, y = controller.wheel.center.x(), controller.wheel.center.y()
                dpr = pix.devicePixelRatio()
                r = outer_radius(controller.config) + 12
                cropped = pix.copy(
                    int((x - r) * dpr), int((y - r) * dpr), int(2 * r * dpr), int(2 * r * dpr)
                )
                cropped.save(str(args.preview))
                controller.quit()

            QTimer.singleShot(200, save)

        QTimer.singleShot(0, preview)
    try:
        return app.exec()
    finally:
        controller.hooks.stop()
        instance.close()


if __name__ == "__main__":
    sys.exit(main())
