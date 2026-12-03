"""Code-drawn vector icons and the shared minimal wheel renderer."""

import math
import os
import shutil
from PySide6.QtCore import Qt, QPointF, QRectF, QFileInfo
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QFont, QIcon, QPixmap
from PySide6.QtWidgets import QFileIconProvider
from radial_layout import group_items, group_angle, child_angles, child_span, outer_radius

ICONS = {
    "auto": "自动识别",
    "crop": "区域截图",
    "monitor": "屏幕",
    "terminal": "终端",
    "task": "性能监视",
    "settings": "设置",
    "folder": "文件夹",
    "bolt": "闪电",
    "app": "应用",
}
OBSIDIAN = {"background": "#FAFFFFFF", "accent": "#007AFF", "foreground": "#3A3A3C"}
_file_icons = {}


def icon_kind(item):
    chosen = item.get("icon", "auto")
    if chosen != "auto":
        return chosen
    kind = item.get("type")
    if kind == "screenshot":
        return "monitor"
    if kind == "settings":
        return "settings"
    if kind == "hotkey":
        return "crop" if item.get("keys", "").upper() == "WIN+SHIFT+S" else "bolt"
    name = os.path.basename(item.get("path", "")).casefold()
    if name in ("powershell.exe", "pwsh.exe", "cmd.exe", "wt.exe"):
        return "terminal"
    if name == "taskmgr.exe":
        return "task"
    if name == "explorer.exe":
        return "folder"
    return "app"


def external_icon(item):
    path = item.get("icon_path", "")
    program_icon = False
    if not path:
        if (
            item.get("icon", "auto") == "auto"
            and icon_kind(item) == "app"
            and item.get("type") == "program"
        ):
            path = os.path.expandvars(os.path.expanduser(item.get("path", "")))
            path = shutil.which(path) or path
            program_icon = True
    if not path:
        return
    key = path, program_icon
    if key not in _file_icons:
        if program_icon:
            result = QFileIconProvider().icon(QFileInfo(path)) if os.path.isfile(path) else QIcon()
        else:
            result = QIcon(path)
        _file_icons[key] = result
    value = _file_icons[key]
    if value.isNull():
        return
    return value


def draw_icon(p, kind, center, size, color):
    """Draw in a 24x24 coordinate system, with consistent rounded strokes."""

    p.save()
    p.translate(center.x() - size / 2, center.y() - size / 2)
    p.scale(size / 24, size / 24)
    p.setPen(
        QPen(
            QColor(color),
            1.65,
            Qt.PenStyle.SolidLine,
            Qt.PenCapStyle.RoundCap,
            Qt.PenJoinStyle.RoundJoin,
        )
    )
    p.setBrush(Qt.BrushStyle.NoBrush)

    def line(x1, y1, x2, y2):
        p.drawLine(QPointF(x1, y1), QPointF(x2, y2))

    if kind == "crop":
        for coords in (
            (3, 8, 3, 3),
            (3, 3, 8, 3),
            (16, 3, 21, 3),
            (21, 3, 21, 8),
            (21, 16, 21, 21),
            (21, 21, 16, 21),
            (8, 21, 3, 21),
            (3, 21, 3, 16),
        ):
            line(*coords)
        p.drawRoundedRect(QRectF(7, 7, 10, 10), 1, 1)
    elif kind == "monitor":
        p.drawRoundedRect(QRectF(2, 3, 20, 14), 2, 2)
        line(12, 17, 12, 21)
        line(8, 21, 16, 21)
        line(8, 10, 11, 13)
        line(11, 13, 17, 7)
    elif kind == "terminal":
        p.drawRoundedRect(QRectF(2, 3, 20, 18), 2, 2)
        line(6, 8, 10, 12)
        line(10, 12, 6, 16)
        line(13, 16, 18, 16)
    elif kind == "task":
        p.drawRoundedRect(QRectF(2, 3, 20, 18), 2, 2)
        path = QPainterPath(QPointF(5, 14))
        for x, y in ((8, 14), (10, 8), (13, 17), (16, 10), (19, 10)):
            path.lineTo(x, y)
        p.drawPath(path)
    elif kind == "settings":
        p.drawEllipse(QPointF(12, 12), 6.6, 6.6)
        p.drawEllipse(QPointF(12, 12), 2.5, 2.5)
        for i in range(8):
            a = math.pi * i / 4
            line(
                12 + 6.6 * math.cos(a),
                12 + 6.6 * math.sin(a),
                12 + 9.4 * math.cos(a),
                12 + 9.4 * math.sin(a),
            )
    elif kind == "folder":
        path = QPainterPath(QPointF(3, 6))
        path.lineTo(9, 6)
        path.lineTo(11, 8)
        path.lineTo(21, 8)
        path.lineTo(21, 19)
        path.lineTo(3, 19)
        path.closeSubpath()
        p.drawPath(path)
        line(3, 10, 21, 10)
    elif kind == "bolt":
        path = QPainterPath(QPointF(14, 2))
        for x, y in ((5, 13), (11, 13), (10, 22), (19, 10), (13, 10)):
            path.lineTo(x, y)
        path.closeSubpath()
        p.drawPath(path)
    else:
        for x, y in ((3, 3), (14, 3), (3, 14), (14, 14)):
            p.drawRoundedRect(QRectF(x, y, 7, 7), 1.5, 1.5)
    p.restore()


def paint_item_icon(p, item, center, size, color):
    external = external_icon(item)
    if external:
        external.paint(p, QRectF(center.x() - size / 2, center.y() - size / 2, size, size).toRect())
        return
    draw_icon(p, icon_kind(item), center, size, color)


def item_icon(item, color="#DDEBF5"):
    pix = QPixmap(64, 64)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    paint_item_icon(p, item, QPointF(32, 32), 40, color)
    p.end()
    return QIcon(pix)


def ring_cell(center, inner, outer, angle, span):
    start = -math.degrees(angle) + math.degrees(span) / 2
    sweep = math.degrees(span)
    big = QRectF(center.x() - outer, center.y() - outer, outer * 2, outer * 2)
    small = QRectF(center.x() - inner, center.y() - inner, inner * 2, inner * 2)
    a, b = math.radians(start), math.radians(start - sweep)
    path = QPainterPath(QPointF(center.x() + outer * math.cos(a), center.y() - outer * math.sin(a)))
    path.arcTo(big, start, -sweep)
    path.lineTo(center.x() + inner * math.cos(b), center.y() - inner * math.sin(b))
    path.arcTo(small, start - sweep, sweep)
    path.closeSubpath()
    return path


def paint_wheel(p, config, center, selected=-1, active_group=-1):
    """Only the active category's children occupy the expanded outer arc."""

    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    r, dead = config["radius"], config["deadzone"]
    background = QColor(config["background"])
    accent = QColor(config["accent"])
    light = background.lightnessF() > 0.5
    border = QColor("#E5E5EA" if light else "#424247")
    text = QColor(config["foreground"])
    disc = QRectF(center.x() - r, center.y() - r, 2 * r, 2 * r)
    p.setPen(Qt.PenStyle.NoPen)
    for spread, alpha in ((7, 3), (4, 6)):
        p.setBrush(QColor(0, 0, 0, alpha))
        p.drawEllipse(disc.adjusted(-spread, -spread, spread, spread))
    p.setPen(QPen(border, 1))
    p.setBrush(background)
    p.drawEllipse(disc)

    def content(item, angle, distance, chosen, width, icon_size):
        point = QPointF(
            center.x() + math.cos(angle) * distance, center.y() + math.sin(angle) * distance
        )
        color = accent if chosen else text
        paint_item_icon(p, item, QPointF(point.x(), point.y() - 10), icon_size, color)
        p.setPen(color)
        p.setFont(QFont("Microsoft YaHei UI", min(10, config["font_size"])))
        p.drawText(
            QRectF(point.x() - width / 2, point.y() + 12, width, 38),
            Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap,
            item["label"],
        )

    count = len(config["groups"])
    for i, group in enumerate(config["groups"]):
        angle = group_angle(config, i)
        chosen = i == active_group
        fill = QColor(accent)
        fill.setAlpha(25 if chosen else 0)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(fill)
        p.drawPath(ring_cell(center, dead + 5, r - 5, angle, math.tau / count - 0.035))
        content(
            group,
            angle,
            (r + dead) / 2,
            chosen,
            min(112, 2 * (r + dead) / 2 * math.sin(math.pi / count) - 12),
            28,
        )
    if 0 <= active_group < count:
        children = child_angles(config, active_group)
        span = child_span(len(children)) / len(children) if children else 0
        for index, angle in children:
            path = ring_cell(center, r + 12, outer_radius(config), angle, span - 0.025)
            p.setPen(QPen(border, 0.8))
            p.setBrush(background)
            p.drawPath(path)
            if index == selected:
                fill = QColor(accent)
                fill.setAlpha(30)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(fill)
                p.drawPath(path)
            distance = (r + 12 + outer_radius(config)) / 2
            content(
                config["items"][index],
                angle,
                distance,
                index == selected,
                min(106, 2 * distance * math.sin(span / 2) - 8),
                30,
            )
            continue
    hole = QRectF(center.x() - dead, center.y() - dead, 2 * dead, 2 * dead)
    p.setPen(QPen(border, 1))
    p.setBrush(background)
    p.drawEllipse(hole)
    title = "取消"
    if 0 <= selected < len(config["items"]):
        title = config["items"][selected]["label"]
    elif 0 <= active_group < count:
        title = (
            config["groups"][active_group]["label"]
            if group_items(config, active_group)
            else "暂无快捷项"
        )
    p.setPen(text)
    p.setFont(QFont("Microsoft YaHei UI", config["font_size"], QFont.Weight.DemiBold))
    p.drawText(
        hole.adjusted(8, 8, -8, -8), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, title
    )
    p.restore()
