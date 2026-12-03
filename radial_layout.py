"""Shared two-ring geometry and selection state, independent of Windows/Qt."""

import math
from pathlib import PureWindowsPath

DEFAULT_GROUPS = [
    {"id": "system", "label": "系统指令", "icon": "terminal"},
    {"id": "capture", "label": "截图与录制", "icon": "crop"},
    {"id": "apps", "label": "应用切换与启动", "icon": "app"},
]


def item_group(config, item):
    ids = [group["id"] for group in config["groups"]]
    if item.get("group") in ids:
        return item["group"]
    kind = item.get("type")
    name = PureWindowsPath(item.get("path", "")).name.casefold()
    keys = item.get("keys", "").upper()
    if kind == "screenshot" or keys in ("WIN+SHIFT+S", "WIN+SHIFT+R", "WIN+ALT+R"):
        result = "capture"
    elif (
        kind in ("settings", "hotkey")
        or name
        in ("taskmgr.exe", "powershell.exe", "pwsh.exe", "cmd.exe", "wt.exe", "explorer.exe")
        or PureWindowsPath(name).stem
        in ("powershell", "windows powershell", "cmd", "终端", "terminal", "任务管理器")
    ):
        result = "system"
    else:
        result = "apps"
    if result in ids:
        return result
    return ids[0]


def group_items(config, index):
    group = config["groups"][index]["id"]
    return [i for i, item in enumerate(config["items"]) if item_group(config, item) == group]


def outer_radius(config):
    return config["radius"] + config["outer_width"]


def group_angle(config, index):
    return -math.pi / 2 + index * math.tau / len(config["groups"])


def child_span(count):
    return math.radians(min(300, max(120, count * 32)))


def child_angles(config, group):
    entries = group_items(config, group)
    if not entries:
        return []
    span = child_span(len(entries))
    start = group_angle(config, group) - span / 2
    return [(entry, start + (i + 0.5) * span / len(entries)) for i, entry in enumerate(entries)]


class WheelSelection:
    def __init__(self, config, scale=1):
        self.config = config
        self.scale = scale
        self.group = -1
        self.selected = -1

    def update(self, point, origin=(0, 0)):
        dx = (point[0] - origin[0]) / self.scale
        dy = (point[1] - origin[1]) / self.scale
        distance = math.hypot(dx, dy)
        self.selected = -1
        if distance < self.config["deadzone"]:
            self.group = -1
            return self.snapshot()
        angle = math.atan2(dy, dx)
        if self.group < 0 or distance < self.config["radius"] - 6:
            count = len(self.config["groups"])
            self.group = (
                int((angle + math.pi / 2 + math.pi / count) % math.tau / (math.tau / count)) % count
            )
        if distance < self.config["radius"] + 12:
            return self.snapshot()
        entries = group_items(self.config, self.group)
        if entries:
            span = child_span(len(entries))
            delta = (angle - group_angle(self.config, self.group) + math.pi) % math.tau - math.pi
            if -span / 2 <= delta < span / 2:
                self.selected = entries[
                    min(len(entries) - 1, int((delta + span / 2) / span * len(entries)))
                ]
        return self.snapshot()

    def snapshot(self):
        return self.group, self.selected
