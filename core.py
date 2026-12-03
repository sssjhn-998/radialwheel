"""Pure gesture and configuration logic; no Windows/Qt dependency."""

import copy
import math
import re
from radial_layout import DEFAULT_GROUPS, item_group, WheelSelection

DEFAULT = {
    "hold_ms": 350,
    "drag_tolerance_px": 10,
    "radius": 176,
    "deadzone": 56,
    "font_size": 10,
    "outer_width": 112,
    "groups": copy.deepcopy(DEFAULT_GROUPS),
    "background": "#FAFFFFFF",
    "accent": "#007AFF",
    "foreground": "#3A3A3C",
    "exclude_fullscreen": True,
    "accept_injected_input": True,
    "blocked_processes": ["League of Legends.exe", "VALORANT-Win64-Shipping.exe", "cs2.exe"],
    "allowed_processes": [],
    "items": [
        {"label": "区域截图", "type": "hotkey", "keys": "WIN+SHIFT+S"},
        {"label": "屏幕→剪贴板", "type": "screenshot"},
        {"label": "PowerShell", "type": "program", "path": "powershell.exe", "args": ["-NoLogo"]},
        {"label": "任务管理器", "type": "program", "path": "taskmgr.exe", "args": []},
        {"label": "设置", "type": "settings"},
        {"label": "资源管理器", "type": "program", "path": "explorer.exe", "args": []},
    ],
}
KEYS = {
    "CTRL": 17,
    "ALT": 18,
    "SHIFT": 16,
    "WIN": 91,
    "ENTER": 13,
    "TAB": 9,
    "ESC": 27,
    "SPACE": 32,
    "DELETE": 46,
    "BACKSPACE": 8,
    "HOME": 36,
    "END": 35,
    "LEFT": 37,
    "UP": 38,
    "RIGHT": 39,
    "DOWN": 40,
    **{chr(i): i for i in range(65, 91)},
    **{str(i): 48 + i for i in range(10)},
    **{f"F{i}": 111 + i for i in range(1, 25)},
}


def hotkey_keys(value):
    if not isinstance(value, str):
        raise ValueError("keys 必须是字符串")
    parts = [p.strip().upper() for p in value.split("+")]
    if (
        not 1 <= len(parts) <= 6
        or len(set(parts)) != len(parts)
        or any(p not in KEYS for p in parts)
    ):
        raise ValueError("快捷键无效，例如 CTRL+SHIFT+S、WIN+E、F5")
    modifiers = {"ALT", "WIN", "CTRL", "SHIFT"}
    if len([p for p in parts if p not in modifiers]) != 1 or parts[-1] in modifiers:
        raise ValueError("快捷键需先写修饰键，最后写一个普通键")
    return [KEYS[p] for p in parts]


def validate(config):
    if not isinstance(config, dict):
        raise ValueError("配置必须是 JSON 对象")
    c = copy.deepcopy(DEFAULT)
    if set(config) - set(c):
        raise ValueError("未知配置项：" + str(set(config) - set(c)))
    c.update(copy.deepcopy(config))
    for key, low, high in (
        ("hold_ms", 200, 2000),
        ("drag_tolerance_px", 3, 40),
        ("radius", 100, 260),
        ("deadzone", 20, 90),
        ("font_size", 8, 20),
        ("outer_width", 80, 160),
    ):
        if type(c[key]) is not int or not low <= c[key] <= high:
            raise ValueError(f"{key} 必须是 {low}–{high} 的整数")
    if c["deadzone"] >= c["radius"] * 0.65:
        raise ValueError("中央取消区过大")
    for key in ("background", "accent", "foreground"):
        v = c[key]
        if not isinstance(v, str) or len(v) not in (7, 9) or not v.startswith("#"):
            raise ValueError(f"{key} 使用 #RRGGBB 或 #AARRGGBB")
        try:
            int(v[1:], 16)
        except ValueError:
            raise ValueError(f"{key} 颜色无效") from None
    for key in ("exclude_fullscreen", "accept_injected_input"):
        if type(c[key]) is not bool:
            raise ValueError(f"{key} 必须为布尔值")
    for key in ("blocked_processes", "allowed_processes"):
        if not isinstance(c[key], list) or any(not isinstance(p, str) or not p for p in c[key]):
            raise ValueError(f"{key} 必须是进程文件名数组")
    if not isinstance(c["groups"], list) or not 2 <= len(c["groups"]) <= 8:
        raise ValueError("需要 2–8 个分类")
    ids = []
    for group in c["groups"]:
        if not (
            isinstance(group, dict)
            and isinstance(group.get("id"), str)
            and re.fullmatch("[a-z][a-z0-9_]{0,31}", group["id"])
        ):
            raise ValueError("分类标识无效")
        if not isinstance(group.get("label"), str) or not 1 <= len(group["label"]) <= 16:
            raise ValueError("分类名称需要 1–16 字")
        if group.get("icon", "app") not in (
            "crop",
            "monitor",
            "terminal",
            "task",
            "settings",
            "folder",
            "bolt",
            "app",
        ):
            raise ValueError("分类图标无效")
        ids.append(group["id"])
    if len(set(ids)) != len(ids):
        raise ValueError("分类标识不能重复")
    if not isinstance(c["items"], list) or not 2 <= len(c["items"]) <= 12 * len(ids):
        raise ValueError("至少需要 2 个快捷项，每个分类最多 12 项")
    for item in c["items"]:
        if (
            not isinstance(item, dict)
            or not isinstance(item.get("label"), str)
            or not 1 <= len(item["label"]) <= 16
        ):
            raise ValueError("每项需要 1–16 字的 label")
        if item.get("icon", "auto") not in (
            "auto",
            "crop",
            "monitor",
            "terminal",
            "task",
            "settings",
            "folder",
            "bolt",
            "app",
        ):
            raise ValueError("无效的内置图标")
        if not isinstance(item.get("icon_path", ""), str):
            raise ValueError("自定义图标路径必须是字符串")
        t = item.get("type")
        if "group" in item and item["group"] not in ids:
            raise ValueError("快捷项所属分类不存在")
        if t == "hotkey":
            hotkey_keys(item.get("keys"))
        elif t == "program":
            if not (isinstance(item.get("path"), str) and item["path"].strip()):
                raise ValueError("程序需要 path")
            if not isinstance(item.get("args", []), list) or any(
                not isinstance(a, str) for a in item.get("args", [])
            ):
                raise ValueError("args 必须是字符串数组")
        elif t not in ("screenshot", "settings"):
            raise ValueError("type 支持 program、hotkey、screenshot、settings")
    for group in ids:
        if sum(item_group(c, item) == group for item in c["items"]) > 12:
            raise ValueError("每个分类最多 12 个快捷项")
    return c


def sector(point, center, count, deadzone, scale=1):
    dx, dy = (point[0] - center[0]) / scale, (point[1] - center[1]) / scale
    if math.hypot(dx, dy) < deadzone:
        return -1
    angle = (math.atan2(dy, dx) + math.pi / 2 + math.pi / count) % (2 * math.pi)
    return int(angle / (2 * math.pi / count)) % count


def screen_index(native_rect, candidates):
    """Match Windows native geometry to Qt (x,y,width,height,DPR), not names.

    On Windows Qt preserves native screen origins but scales screen sizes.
    Allow a few pixels of rounding when converting logical dimensions.
    """

    left, top, right, bottom = native_rect
    for i, (x, y, width, height, scale) in enumerate(candidates):
        if not abs(x - left) <= 1:
            continue
        if not abs(y - top) <= 1:
            continue
        if not abs(width * scale - (right - left)) <= 3:
            continue
        if not abs(height * scale - (bottom - top)) <= 3:
            continue
        return i


class Gesture:
    def __init__(self, config):
        self.config = config
        self.state = "idle"
        self.origin = self.point = (0, 0)
        self.target = 0
        self.started = 0
        self.selection = WheelSelection(config)

    def down(self, now, point, target):
        self.state, self.started = "pending", now
        self.origin = self.point = point
        self.target = target
        self.selection = WheelSelection(self.config, self.selection.scale)

    def move(self, point):
        self.point = point
        if self.state == "active":
            self.selection.update(point, self.origin)
        if self.state == "pending":
            if math.dist(self.origin, point) > self.config["drag_tolerance_px"]:
                self.state = "idle"
                return "drag"

    def tick(self, now, ctrl, same_target, enabled=True):
        if self.state not in ("pending", "active"):
            return
        if not same_target or not enabled:
            self.state = "cancelled"
            return "hide"
        if not ctrl:
            if self.state == "pending":
                self.state = "idle"
                return "drag"
        if self.state == "pending":
            if (now - self.started) * 1000 >= self.config["hold_ms"]:
                self.state = "active"
                return "show"

    def cancel(self):
        if self.state in ("pending", "active"):
            self.state = "cancelled"
            return True
        return False

    def up(self):
        old, self.state = self.state, "idle"
        return {"pending": "click", "active": "execute", "cancelled": "hide"}.get(old)
