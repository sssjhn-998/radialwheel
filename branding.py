"""Vector source for the application, window, and notification area icons."""

import math
import struct
from pathlib import Path
from PySide6.QtCore import Qt, QRectF, QPointF, QBuffer, QByteArray, QIODevice
from PySide6.QtGui import QPixmap, QPainter, QPainterPath, QColor, QLinearGradient, QIcon, QPen


def brand_pixmap(size):
    pix = QPixmap(size, size)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(size / 256, size / 256)
    gradient = QLinearGradient(32, 20, 224, 246)
    gradient.setColorAt(0, QColor("#68B6FF"))
    gradient.setColorAt(0.48, QColor("#267CF6"))
    gradient.setColorAt(1, QColor("#4F46CF"))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(gradient)
    p.drawRoundedRect(QRectF(8, 8, 240, 240), 55, 55)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(QColor(255, 255, 255, 55), 1.5))
    p.drawRoundedRect(QRectF(9, 9, 238, 238), 54, 54)
    p.setPen(Qt.PenStyle.NoPen)
    outer = QRectF(47, 47, 162, 162)
    inner = QRectF(94, 94, 68, 68)
    for i in range(6):
        start = 116 - i * 60
        sweep = 52
        a, b = math.radians(start), math.radians(start - sweep)
        shape = QPainterPath(QPointF(128 + 81 * math.cos(a), 128 - 81 * math.sin(a)))
        shape.arcTo(outer, start, -sweep)
        shape.lineTo(128 + 34 * math.cos(b), 128 - 34 * math.sin(b))
        shape.arcTo(inner, start - sweep, sweep)
        shape.closeSubpath()
        p.setBrush(QColor(255, 255, 255, 255 if i == 0 else 175))
        p.drawPath(shape)
        continue
    p.setBrush(QColor("white"))
    p.drawEllipse(QPointF(128, 128), 17, 17)
    p.end()
    return pix


def app_icon():
    icon = QIcon()
    for size in (16, 20, 24, 32, 48, 64, 128, 256):
        icon.addPixmap(brand_pixmap(size))
    return icon


def write_ico(path):
    sizes = (16, 20, 24, 32, 48, 64, 128, 256)
    images = []
    for size in sizes:
        data = QByteArray()
        buffer = QBuffer(data)
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        if not brand_pixmap(size).save(buffer, "PNG"):
            raise RuntimeError("无法生成应用图标")
        images.append(bytes(data))
        buffer.close()
    offset = 6 + 16 * len(sizes)
    directory = []
    for size, data in zip(sizes, images):
        directory.append(
            struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(data), offset)
        )
        offset += len(data)
    Path(path).write_bytes(
        struct.pack("<HHH", 0, 1, len(sizes)) + b"".join(directory) + b"".join(images)
    )


if __name__ == "__main__":
    from PySide6.QtWidgets import QApplication

    app = QApplication([])
    Path("icons").mkdir(exist_ok=True)
    write_ico("icons/radialwheel.ico")
    brand_pixmap(512).save("icons/radialwheel.png")
