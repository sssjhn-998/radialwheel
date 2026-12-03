"""Graphical settings with an isolated draft and a shared live wheel preview."""

import copy
import json
import threading
import uuid
from pathlib import Path
from PySide6.QtCore import Qt, QSize, QPointF, QRectF, Signal, QTimer, QObject, QThreadPool
from PySide6.QtGui import QPainter, QKeySequence, QColor, QPen, QPixmap, QIcon, QFont
from PySide6.QtWidgets import (
    QWidget,
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QFormLayout,
    QLabel,
    QPushButton,
    QListWidget,
    QListWidgetItem,
    QLineEdit,
    QComboBox,
    QPlainTextEdit,
    QSpinBox,
    QTabWidget,
    QGroupBox,
    QFileDialog,
    QColorDialog,
    QCheckBox,
    QKeySequenceEdit,
    QStackedWidget,
    QAbstractItemView,
    QScrollArea,
    QSlider,
    QApplication,
    QMenu,
)
from core import validate, sector
from theme import paint_wheel, item_icon, ICONS, OBSIDIAN
from app_catalog import discover_apps
from radial_layout import WheelSelection, outer_radius, item_group, group_items


class CatalogSignals(QObject):
    ready = Signal(object)


class AppPicker(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("添加应用")
        self.resize(560, 580)
        self.setStyleSheet(STYLE)
        self.result_item = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(14)
        layout.addWidget(label("选择应用", "title"))
        self.search = QLineEdit()
        self.search.setPlaceholderText("搜索应用，例如 微信、QQ、Codex")
        self.search.textChanged.connect(self.filter_apps)
        layout.addWidget(self.search)
        self.apps = QListWidget()
        self.apps.setIconSize(QSize(30, 30))
        layout.addWidget(self.apps, 1)
        self.notice = label("正在读取已安装应用…", "muted")
        layout.addWidget(self.notice)
        row = QHBoxLayout()
        layout.addLayout(row)
        browse = QPushButton("浏览文件…")
        browse.clicked.connect(self.browse)
        row.addWidget(browse)
        row.addStretch()
        cancel = QPushButton("取消")
        cancel.clicked.connect(self.reject)
        row.addWidget(cancel)
        self.choose = QPushButton("添加")
        self.choose.setObjectName("primary")
        self.choose.setEnabled(False)
        self.choose.clicked.connect(self.select)
        row.addWidget(self.choose)
        self.apps.currentItemChanged.connect(
            (lambda current, previous: self.choose.setEnabled(current is not None))
        )
        self.apps.itemDoubleClicked.connect((lambda item: self.select()))
        self.signals = CatalogSignals()
        self.signals.ready.connect(self.populate)
        signals = self.signals
        cancelled = threading.Event()
        self.finished.connect((lambda _: cancelled.set()))
        QApplication.instance().aboutToQuit.connect(cancelled.set)

        def scan():
            try:
                entries = discover_apps(cancelled)
            except Exception:
                entries = []
            if not cancelled.is_set():
                signals.ready.emit(entries)

        QThreadPool.globalInstance().start(scan)

    def populate(self, entries):
        for entry in entries:
            item = QListWidgetItem(item_icon(entry, "#515158"), entry["label"])
            item.setData(Qt.ItemDataRole.UserRole, entry)
            item.setSizeHint(QSize(300, 48))
            self.apps.addItem(item)
        self.filter_apps(self.search.text())

    def filter_apps(self, text):
        query = text.strip().casefold()
        for i in range(self.apps.count()):
            item = self.apps.item(i)
            entry = item.data(Qt.ItemDataRole.UserRole)
            item.setHidden(query not in (entry["label"] + " " + entry["path"]).casefold())
        first = next(
            (
                self.apps.item(i)
                for i in range(self.apps.count())
                if not self.apps.item(i).isHidden()
            ),
            None,
        )
        self.apps.setCurrentItem(first)
        self.notice.setText(
            "找不到应用？可浏览选择桌面快捷方式或程序。" if first is None else "双击应用即可添加"
        )

    def select(self):
        item = self.apps.currentItem()
        if item is not None:
            if not item.isHidden():
                self.result_item = copy.deepcopy(item.data(Qt.ItemDataRole.UserRole))
                self.result_item["label"] = self.result_item["label"][:16]
                self.accept()

    def browse(self):
        path, _ = QFileDialog.getOpenFileName(
            self,
            "选择程序或快捷方式",
            str(Path.home() / "Desktop"),
            "应用与快捷方式 (*.exe *.com *.lnk *.url);;所有文件 (*)",
        )
        if path:
            self.result_item = {
                "label": Path(path).stem[:16],
                "type": "program",
                "path": path,
                "args": [],
                "icon": "auto",
            }
            self.accept()


STYLE = "\nQDialog { background:#F5F5F7; }\nQWidget { color:#1D1D1F; font-family:'Segoe UI','Microsoft YaHei UI'; font-size:13px; }\nQWidget#sidebar { background:#EBEBEF; border-right:1px solid #DEDEE3; }\nQWidget#previewCard { background:white; border:1px solid #E8E8ED; border-radius:22px; }\nQLabel#title { font-size:26px; font-weight:600; }\nQLabel#brand { font-size:20px; font-weight:600; }\nQLabel#muted,QLabel#eyebrow { color:#86868B; font-size:12px; }\nQLabel#error { color:#D14935; }\nQGroupBox { background:white; border:1px solid #E5E5EA; border-radius:14px; margin-top:12px; padding:20px 14px 14px; }\nQGroupBox::title { subcontrol-origin:margin; left:14px; padding:0 5px; color:#86868B; }\nQLineEdit,QPlainTextEdit,QSpinBox,QComboBox,QKeySequenceEdit { background:white; border:1px solid #DCDCE1; border-radius:8px; padding:7px; selection-background-color:#007AFF; }\nQLineEdit:focus,QPlainTextEdit:focus,QSpinBox:focus,QComboBox:focus,QKeySequenceEdit:focus { border:1px solid #007AFF; }\nQComboBox::drop-down { border:0; width:20px; }\nQComboBox QAbstractItemView { background:white; color:#1D1D1F; selection-background-color:#DDEBFF; selection-color:#0066CC; }\nQPushButton { background:white; border:1px solid #DEDEE3; border-radius:8px; padding:8px 13px; }\nQPushButton:hover { background:#F0F5FF; border-color:#B1CEFA; }\nQPushButton:pressed { background:#DDEBFF; }\nQPushButton:disabled { color:#BBBBBF; border-color:#EBEBEF; }\nQPushButton#primary { background:#007AFF; color:white; border:0; font-weight:600; padding:9px 22px; }\nQPushButton#primary:hover { background:#0066DD; }\nQListWidget { background:white; border:1px solid #E5E5EA; border-radius:12px; padding:5px; outline:0; }\nQListWidget::item { padding:8px; border-radius:8px; margin:2px 0; }\nQListWidget::item:selected { background:#E7F0FF; color:#0066CC; }\nQListWidget::item:hover:!selected { background:#F5F5F7; }\nQListWidget#navigation { background:transparent; border:0; padding:0; }\nQListWidget#navigation::item { padding:12px 10px; margin:3px 0; }\nQListWidget#navigation::item:selected { background:#D7E7FD; color:#0066CC; }\nQTabWidget::pane { border:0; background:transparent; }\nQCheckBox { spacing:10px; padding:8px 0; }\nQCheckBox::indicator { width:18px; height:18px; border:1px solid #C7C7CC; border-radius:5px; background:white; }\nQCheckBox::indicator:checked { background:#007AFF; border-color:#007AFF; }\nQSlider::groove:horizontal { height:5px; background:#DCDCE1; border-radius:2px; }\nQSlider::sub-page:horizontal { background:#007AFF; border-radius:2px; }\nQSlider::handle:horizontal { background:white; border:1px solid #D1D1D6; width:20px; height:20px; margin:-8px 0; border-radius:10px; }\nQScrollArea { border:0; background:transparent; }\nQScrollArea > QWidget > QWidget { background:#F5F5F7; }\nQScrollBar:vertical { background:transparent; width:8px; }\nQScrollBar::handle:vertical { background:#C7C7CC; border-radius:4px; min-height:25px; }\nQScrollBar::add-line:vertical,QScrollBar::sub-line:vertical { height:0; }\nQToolTip { color:#1D1D1F; background:white; border:1px solid #DEDEE3; padding:6px; }\n"


def label(text, name=None):
    result = QLabel(text)
    if name:
        result.setObjectName(name)
    result.setWordWrap(name not in ("eyebrow", "title"))
    return result


def portable_hotkey(sequence):
    text = sequence.toString(QKeySequence.SequenceFormat.PortableText).upper()
    aliases = {
        "META": "WIN",
        "CONTROL": "CTRL",
        "DEL": "DELETE",
        "RETURN": "ENTER",
        "ESCAPE": "ESC",
        "BACKTAB": "TAB",
    }
    return "+".join((aliases.get(part, part) for part in text.split("+")))


class ToggleSwitch(QCheckBox):
    def sizeHint(self):
        return QSize(self.fontMetrics().horizontalAdvance(self.text()) + 56, 40)

    def hitButton(self, pos):
        return self.rect().contains(pos)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        y = (self.height() - 22) / 2
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#34C759" if self.isChecked() else "#D1D1D6"))
        p.drawRoundedRect(QRectF(1, y, 36, 22), 11, 11)
        p.setBrush(QColor("white"))
        p.drawEllipse(QRectF(17 if self.isChecked() else 3, y + 2, 18, 18))
        p.setPen(QColor("#1D1D1F"))
        p.drawText(
            QRectF(49, 0, self.width() - 49, self.height()),
            Qt.AlignmentFlag.AlignVCenter,
            self.text(),
        )
        if self.hasFocus():
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor("#007AFF"), 1))
            p.drawRoundedRect(QRectF(0, y - 2, 40, 26), 13, 13)


class GestureGuide(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedSize(340, 84)
        self.setToolTip("按住 Ctrl 和左键，内圈选择分类，外圈选择指令，松开左键执行")
        self.setAccessibleName("按住 Ctrl 和左键，内圈选择分类，外圈选择指令，松开左键执行")

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor("#DCDCE2"), 1))
        p.setBrush(QColor("#F5F5F7"))
        p.drawRoundedRect(QRectF(5, 8, 42, 30), 7, 7)
        p.setPen(QColor("#515158"))
        p.setFont(QFont("Segoe UI", 10))
        p.drawText(QRectF(5, 8, 42, 30), Qt.AlignmentFlag.AlignCenter, "Ctrl")
        p.drawText(QRectF(49, 8, 20, 30), Qt.AlignmentFlag.AlignCenter, "+")
        p.setPen(QPen(QColor("#86868B"), 1.5))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(QRectF(74, 6, 24, 34), 10, 10)
        p.fillRect(QRectF(77, 10, 8, 10), QColor("#007AFF"))
        p.drawLine(QPointF(86, 8), QPointF(86, 21))
        for x in (123, 235):
            p.drawLine(QPointF(x, 23), QPointF(x + 14, 23))
            p.drawLine(QPointF(x + 10, 19), QPointF(x + 14, 23))
            p.drawLine(QPointF(x + 10, 27), QPointF(x + 14, 23))
        p.setPen(QPen(QColor("#007AFF"), 2))
        p.drawEllipse(QPointF(185, 23), 17, 17)
        p.drawLine(QPointF(179, 29), QPointF(192, 16))
        p.drawLine(QPointF(184, 16), QPointF(192, 16))
        p.drawLine(QPointF(192, 16), QPointF(192, 24))
        p.setPen(QPen(QColor("#34C759"), 2.5))
        p.drawEllipse(QPointF(297, 23), 17, 17)
        p.drawLine(QPointF(289, 23), QPointF(295, 29))
        p.drawLine(QPointF(295, 29), QPointF(306, 17))
        p.setPen(QColor("#86868B"))
        p.setFont(QFont("Microsoft YaHei UI", 9))
        for x, w, text in ((0, 106, "长按"), (132, 106, "内圈 → 外圈"), (263, 68, "松开")):
            p.drawText(QRectF(x, 51, w, 22), Qt.AlignmentFlag.AlignCenter, text)


class WheelPreview(QWidget):
    picked = Signal(int)
    group_picked = Signal(str)

    def __init__(self, config):
        super().__init__()
        self.config = config
        self.selected = 0
        self.active_group = 0
        self.selection = WheelSelection(config)
        self.setMinimumSize(300, 300)
        self.setMouseTracking(True)
        self.setToolTip("悬停查看图标，点击选择要编辑的快捷项；预览不会执行操作")

    def geometry_values(self):
        extent = outer_radius(self.config) + 12
        scale = min(self.width(), self.height()) / (extent * 2)
        return QPointF(self.width() / 2, self.height() / 2), scale

    def paintEvent(self, event):
        p = QPainter(self)
        center, scale = self.geometry_values()
        p.translate(center)
        p.scale(scale, scale)
        paint_wheel(p, self.config, QPointF(0, 0), self.selected, self.active_group)

    def mouseMoveEvent(self, event):
        center, scale = self.geometry_values()
        self.selection.scale = scale
        self.selection.group = self.active_group
        self.active_group, self.selected = self.selection.update(
            (event.position().x(), event.position().y()), (center.x(), center.y())
        )
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.mouseMoveEvent(event)
            if self.selected >= 0:
                self.picked.emit(self.selected)
                return
            if self.active_group >= 0:
                self.group_picked.emit(self.config["groups"][self.active_group]["id"])


class GroupEditor(QDialog):
    def __init__(self, groups, parent=None):
        super().__init__(parent)
        self.setWindowTitle("管理分类")
        self.resize(440, 510)
        self.groups = None
        self.loading = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(14)
        layout.addWidget(label("内圈分类", "title"))
        self.list = QListWidget()
        layout.addWidget(self.list, 1)
        row = QHBoxLayout()
        layout.addLayout(row)
        for text, callback in (
            ("＋ 添加", self.add_group),
            ("删除", self.remove_group),
            ("↑", (lambda: self.move_group(-1))),
            ("↓", (lambda: self.move_group(1))),
        ):
            button = QPushButton(text)
            button.clicked.connect(callback)
            row.addWidget(button)
        form = QFormLayout()
        layout.addLayout(form)
        self.name = QLineEdit()
        self.name.setMaxLength(16)
        form.addRow("分类名称", self.name)
        self.icon = QComboBox()
        for key, title in ICONS.items():
            if key != "auto":
                self.icon.addItem(item_icon({"icon": key}, "#007AFF"), title, key)
        form.addRow("图标", self.icon)
        self.error = label("", "error")
        layout.addWidget(self.error)
        row = QHBoxLayout()
        row.addStretch()
        layout.addLayout(row)
        cancel = QPushButton("取消")
        cancel.clicked.connect(self.reject)
        row.addWidget(cancel)
        save = QPushButton("完成")
        save.setObjectName("primary")
        save.clicked.connect(self.accept)
        row.addWidget(save)
        self.list.currentRowChanged.connect(self.load_group)
        self.name.textChanged.connect(self.update_group)
        self.icon.currentIndexChanged.connect(self.update_group)
        for group in groups:
            self.insert_group(group)
        self.list.setCurrentRow(0)

    def insert_group(self, data):
        item = QListWidgetItem(data["label"])
        item.setData(Qt.ItemDataRole.UserRole, copy.deepcopy(data))
        self.list.addItem(item)
        return item

    def load_group(self, row):
        item = self.list.item(row)
        if item is None:
            return
        self.loading = True
        data = item.data(Qt.ItemDataRole.UserRole)
        self.name.setText(data["label"])
        self.icon.setCurrentIndex(max(0, self.icon.findData(data.get("icon", "app"))))
        self.loading = False

    def update_group(self, *args):
        item = self.list.currentItem()
        if self.loading or item is None:
            return
        data = item.data(Qt.ItemDataRole.UserRole)
        data.update(label=self.name.text(), icon=self.icon.currentData())
        item.setData(Qt.ItemDataRole.UserRole, data)
        item.setText(data["label"] or "未命名")

    def add_group(self):
        if self.list.count() >= 8:
            return
        item = self.insert_group(
            {"id": "group_" + uuid.uuid4().hex[:8], "label": "新分类", "icon": "app"}
        )
        self.list.setCurrentItem(item)
        self.name.selectAll()
        self.name.setFocus()

    def remove_group(self):
        if self.list.count() <= 2:
            return
        row = self.list.currentRow()
        self.list.takeItem(row)
        self.list.setCurrentRow(min(row, self.list.count() - 1))

    def move_group(self, offset):
        row = self.list.currentRow()
        target = row + offset
        if not 0 <= target < self.list.count():
            return
        item = self.list.takeItem(row)
        self.list.insertItem(target, item)
        self.list.setCurrentRow(target)

    def accept(self):
        groups = [
            self.list.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.list.count())
        ]
        try:
            validate({"groups": groups})
        except ValueError as exc:
            self.error.setText(str(exc))
            return
        self.groups = groups
        super().accept()


class SettingsDialog(QDialog):
    applied = Signal(object)
    startup_requested = Signal(bool)

    def __init__(self, config, path, startup_enabled=False):
        super().__init__()
        self.startup_enabled = startup_enabled
        self.draft = copy.deepcopy(config)
        self.path = Path(path)
        self.result_config = None
        self.saved_config = copy.deepcopy(config)
        self.save_timer = QTimer(self)
        self.save_timer.setSingleShot(True)
        self.save_timer.setInterval(500)
        self.save_timer.timeout.connect(self.save)
        self.loading = True
        self.setWindowTitle("快捷轮盘 · 控制中心")
        self.resize(1180, 760)
        self.setMinimumSize(1060, 690)
        self.setStyleSheet(STYLE)
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        sidebar = QWidget()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(190)
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(18, 30, 18, 20)
        side.setSpacing(24)
        side.addWidget(label("快捷轮盘", "brand"))
        self.navigation = QListWidget()
        self.navigation.setObjectName("navigation")
        self.navigation.setIconSize(QSize(22, 22))
        for title, icon in (
            ("轮盘", "app"),
            ("快捷项", "bolt"),
            ("外观", "crop"),
            ("偏好设置", "settings"),
        ):
            self.navigation.addItem(QListWidgetItem(item_icon({"icon": icon}, "#007AFF"), title))
        side.addWidget(self.navigation, 1)
        self.saved_indicator = label("✓  已保存", "muted")
        side.addWidget(self.saved_indicator)
        root.addWidget(sidebar)
        main = QVBoxLayout()
        main.setContentsMargins(28, 26, 28, 22)
        main.setSpacing(20)
        root.addLayout(main, 1)
        header = QHBoxLayout()
        self.page_title = label("轮盘", "title")
        header.addWidget(self.page_title)
        header.addStretch()
        self.edit_button = QPushButton("编辑快捷项")
        self.edit_button.clicked.connect((lambda: self.navigation.setCurrentRow(1)))
        header.addWidget(self.edit_button)
        main.addLayout(header)
        body = QHBoxLayout()
        body.setSpacing(20)
        main.addLayout(body, 1)
        self.tabs = QTabWidget()
        self.tabs.tabBar().hide()
        body.addWidget(self.tabs, 3)
        self.tabs.addTab(QWidget(), "轮盘")
        self.build_items()
        self.build_appearance()
        self.build_behavior()
        self.preview_card = QWidget()
        self.preview_card.setObjectName("previewCard")
        preview_column = QVBoxLayout(self.preview_card)
        preview_column.setContentsMargins(24, 24, 24, 24)
        preview_column.addStretch()
        self.preview = WheelPreview(self.draft)
        self.preview.setMaximumSize(520, 520)
        preview_column.addWidget(self.preview, 1, Qt.AlignmentFlag.AlignCenter)
        self.preview.picked.connect(self.edit_preview_item)
        self.preview.group_picked.connect(self.edit_preview_group)
        preview_column.addStretch()
        self.gesture = GestureGuide()
        preview_column.addWidget(self.gesture, 0, Qt.AlignmentFlag.AlignHCenter)
        body.addWidget(self.preview_card, 2)
        self.status = label("", "muted")
        self.status.hide()
        main.addWidget(self.status)
        self.footer = QWidget()
        footer = QHBoxLayout(self.footer)
        footer.setContentsMargins(0, 0, 0, 0)
        footer.addStretch()
        discard = QPushButton("放弃未保存更改")
        discard.clicked.connect(self.discard)
        footer.addWidget(discard)
        self.save_button = QPushButton("保存")
        self.save_button.setObjectName("primary")
        self.save_button.clicked.connect(self.save)
        footer.addWidget(self.save_button)
        main.addWidget(self.footer)
        self.navigation.currentRowChanged.connect(self.change_page)
        for item in self.draft["items"]:
            self.insert_item(item)
        self.loading = False
        self.list.setCurrentRow(0)
        self.refresh_preview()
        self.navigation.setCurrentRow(0)

    def change_page(self, row):
        self.tabs.setCurrentIndex(row)
        self.tabs.setVisible(row != 0)
        self.footer.setVisible(row != 0)
        self.gesture.setVisible(row == 0)
        self.edit_button.setVisible(row == 0)
        self.page_title.setText(self.navigation.item(row).text())
        self.preview.setMinimumSize(440, 440) if row == 0 else self.preview.setMinimumSize(280, 280)
        self.preview_card.setMaximumWidth(16777215 if row == 0 else 340)

    def edit_preview_item(self, row):
        self.navigation.setCurrentRow(1)
        self.group_filter.setCurrentIndex(0)
        self.list.setCurrentRow(row)

    def edit_preview_group(self, group):
        self.navigation.setCurrentRow(1)
        self.group_filter.setCurrentIndex(self.group_filter.findData(group))

    def can_add(self, data=None):
        data = data or {"type": "program", "path": "", "group": self.group_filter.currentData()}
        group = item_group(self.draft, data)
        entries = [
            self.list.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.list.count())
        ]
        return sum((item_group(self.draft, item) == group for item in entries)) < 12

    def filter_items(self, *args):
        group = self.group_filter.currentData()
        for i in range(self.list.count()):
            item = self.list.item(i)
            item.setHidden(
                group is not None
                and item_group(self.draft, item.data(Qt.ItemDataRole.UserRole)) != group
            )
        current = self.list.currentItem()
        if group is not None:
            if current is None or current.isHidden():
                first = next(
                    (i for i in range(self.list.count()) if not self.list.item(i).isHidden()), -1
                )
                if self.list.currentRow() != first:
                    self.list.setCurrentRow(first)
        if hasattr(self, "preview"):
            self.add_button.setEnabled(self.can_add())
            self.app_button.setEnabled(self.can_add())

    def add_preset(self, data):
        data = copy.deepcopy(data)
        if not self.can_add(data):
            self.status.setText("这个分类已满，请先删除快捷项或新建分类。")
            self.status.show()
            return
        self.group_filter.setCurrentIndex(0)
        item = self.insert_item(data)
        self.list.setCurrentItem(item)
        self.refresh_preview()

    def manage_groups(self):
        dialog = GroupEditor(self.draft["groups"], self)
        if dialog.exec() != QDialog.DialogCode.Accepted or dialog.groups is None:
            return
        self.set_groups(dialog.groups)

    def set_groups(self, groups):
        self.draft["groups"] = copy.deepcopy(groups)
        ids = {g["id"] for g in groups}
        for i in range(self.list.count()):
            item = self.list.item(i)
            data = item.data(Qt.ItemDataRole.UserRole)
            if "group" in data and data["group"] not in ids:
                data.pop("group")
                item.setData(Qt.ItemDataRole.UserRole, data)
        self.loading = True
        for combo in self.group_filter, self.item_category:
            combo.blockSignals(True)
            combo.clear()
        self.group_filter.addItem("全部分类", None)
        self.item_category.addItem("自动归类", "auto")
        for group in groups:
            self.group_filter.addItem(group["label"], group["id"])
            self.item_category.addItem(group["label"], group["id"])
        for combo in self.group_filter, self.item_category:
            combo.blockSignals(False)
        self.loading = False
        self.preview.active_group = 0
        self.preview.selected = -1
        self.load_item(self.list.currentRow())
        self.refresh_preview()

    def build_items(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(14, 14, 14, 14)
        category_row = QHBoxLayout()
        layout.addLayout(category_row)
        self.group_filter = QComboBox()
        self.group_filter.addItem("全部分类", None)
        for group in self.draft["groups"]:
            self.group_filter.addItem(group["label"], group["id"])
        category_row.addWidget(self.group_filter, 1)
        manage = QPushButton("管理分类…")
        manage.clicked.connect(self.manage_groups)
        category_row.addWidget(manage)
        layout.addWidget(label("内圈选择分类，外圈选择指令；回到内圈切换分类。", "muted"))
        row = QHBoxLayout()
        layout.addLayout(row, 1)
        left = QVBoxLayout()
        row.addLayout(left, 2)
        self.list = QListWidget()
        self.list.setMinimumWidth(190)
        self.list.setIconSize(QSize(28, 28))
        self.list.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.list.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.list.currentRowChanged.connect(self.load_item)
        self.group_filter.currentIndexChanged.connect(self.filter_items)
        self.list.model().rowsMoved.connect(self.refresh_preview)
        left.addWidget(self.list)
        self.app_button = QPushButton("从已安装应用添加…")
        self.app_button.clicked.connect(self.add_application)
        left.addWidget(self.app_button)
        actions = QHBoxLayout()
        left.addLayout(actions)
        self.add_button = QPushButton("＋ 添加")
        self.add_button.clicked.connect(self.add_item)
        actions.addWidget(self.add_button)
        self.remove_button = QPushButton("删除")
        self.remove_button.clicked.connect(self.remove_item)
        actions.addWidget(self.remove_button)
        self.preset_button = QPushButton("添加常用指令")
        self.preset_menu = QMenu(self)
        presets = [
            {"label": "任务管理器", "type": "program", "path": "taskmgr.exe", "args": []},
            {"label": "终端", "type": "program", "path": "wt.exe", "args": []},
            {
                "label": "PowerShell",
                "type": "program",
                "path": "powershell.exe",
                "args": ["-NoLogo"],
            },
            {"label": "命令提示符", "type": "program", "path": "cmd.exe", "args": []},
            {"label": "区域截图", "type": "hotkey", "keys": "WIN+SHIFT+S"},
            {"label": "全屏截图", "type": "screenshot"},
            {"label": "屏幕录制", "type": "hotkey", "keys": "WIN+SHIFT+R", "icon": "monitor"},
        ]
        for preset in presets:
            self.preset_menu.addAction(
                preset["label"], (lambda checked=False, data=preset: self.add_preset(data))
            )
        self.preset_button.setMenu(self.preset_menu)
        left.addWidget(self.preset_button)
        move = QHBoxLayout()
        left.addLayout(move)
        up = QPushButton("↑ 上移")
        down = QPushButton("↓ 下移")
        up.clicked.connect((lambda: self.move_item(-1)))
        down.clicked.connect((lambda: self.move_item(1)))
        move.addWidget(up)
        move.addWidget(down)
        right = QVBoxLayout()
        row.addLayout(right, 3)
        form = QFormLayout()
        form.setSpacing(10)
        right.addLayout(form)
        self.name = QLineEdit()
        self.name.setMaxLength(16)
        self.name.setPlaceholderText("快捷项名称")
        form.addRow("名称", self.name)
        self.item_category = QComboBox()
        self.item_category.addItem("自动归类", "auto")
        for group in self.draft["groups"]:
            self.item_category.addItem(group["label"], group["id"])
        form.addRow("所属分类", self.item_category)
        self.item_category.currentIndexChanged.connect(self.update_item)
        self.kind = QComboBox()
        for text, data in (
            ("打开程序", "program"),
            ("发送快捷键", "hotkey"),
            ("屏幕复制到剪贴板", "screenshot"),
            ("打开 Windows 设置", "settings"),
        ):
            self.kind.addItem(text, data)
        form.addRow("动作", self.kind)
        self.stack = QStackedWidget()
        right.addWidget(self.stack)
        program = QWidget()
        program_layout = QFormLayout(program)
        program_layout.setContentsMargins(0, 0, 0, 0)
        path_row = QWidget()
        path_layout = QHBoxLayout(path_row)
        path_layout.setContentsMargins(0, 0, 0, 0)
        self.program_path = QLineEdit()
        self.program_path.setPlaceholderText("选择 EXE 或输入程序路径")
        browse = QPushButton("浏览…")
        browse.clicked.connect(self.browse_program)
        path_layout.addWidget(self.program_path, 1)
        path_layout.addWidget(browse)
        program_layout.addRow("程序", path_row)
        self.arguments = QPlainTextEdit()
        self.arguments.setMaximumHeight(90)
        self.arguments.setPlaceholderText("可选：每行一个参数")
        program_layout.addRow("参数", self.arguments)
        self.stack.addWidget(program)
        keys = QWidget()
        keys_layout = QVBoxLayout(keys)
        keys_layout.setContentsMargins(0, 0, 0, 0)
        self.shortcut = QKeySequenceEdit()
        self.shortcut.setMaximumSequenceLength(1)
        self.shortcut.setClearButtonEnabled(True)
        keys_layout.addWidget(label("点击下框，再按下快捷键", "muted"))
        keys_layout.addWidget(self.shortcut)
        keys_layout.addWidget(
            label("支持 Ctrl / Alt / Shift / Win + 字母、数字、F 键等。", "muted")
        )
        self.stack.addWidget(keys)
        for text in ("将触发所在的整块屏幕复制到剪贴板。", "打开 Windows 系统设置。"):
            info = QWidget()
            v = QVBoxLayout(info)
            v.setContentsMargins(0, 0, 0, 0)
            v.addWidget(label(text, "muted"))
            self.stack.addWidget(info)
        icons = QGroupBox("图标")
        icons_form = QFormLayout(icons)
        self.icon_choice = QComboBox()
        for key, title in ICONS.items():
            self.icon_choice.addItem(item_icon({"icon": key}, "#515158"), title, key)
        icons_form.addRow("内置图标", self.icon_choice)
        custom_row = QHBoxLayout()
        self.icon_path = QLineEdit()
        self.icon_path.setPlaceholderText("可选：PNG / SVG / ICO 路径")
        choose = QPushButton("选择…")
        choose.clicked.connect(self.browse_icon)
        custom_row.addWidget(self.icon_path, 1)
        custom_row.addWidget(choose)
        icons_form.addRow("自定义", custom_row)
        icons_form.addRow(
            label("清空自定义路径即可恢复内置图标；自定义程序可自动读取程序图标。", "muted")
        )
        right.addWidget(icons)
        right.addStretch()
        self.name.textChanged.connect(self.update_item)
        self.kind.currentIndexChanged.connect(self.update_item)
        self.program_path.textChanged.connect(self.update_item)
        self.arguments.textChanged.connect(self.update_item)
        self.shortcut.keySequenceChanged.connect(self.update_item)
        self.icon_choice.currentIndexChanged.connect(self.update_item)
        self.icon_path.textChanged.connect(self.update_item)
        self.tabs.addTab(page, "快捷项")

    def spin(self, low, high, value, suffix=""):
        result = QSlider(Qt.Orientation.Horizontal)
        result.setRange(low, high)
        result.setValue(value)
        result.setMinimumWidth(160)
        result.setToolTip(str(value) + suffix)
        result.valueChanged.connect((lambda v: result.setToolTip(str(v) + suffix)))
        return result

    def build_appearance(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.addWidget(label("微调轮盘大小与配色，右侧预览会同步更新。", "muted"))
        form = QFormLayout()
        form.setSpacing(18)
        layout.addLayout(form)
        self.radius = self.spin(100, 260, self.draft["radius"], " px")
        self.deadzone = self.spin(20, 90, self.draft["deadzone"], " px")
        self.outer_width = self.spin(80, 160, self.draft["outer_width"], " px")
        self.font_size = self.spin(8, 20, self.draft["font_size"])
        for title, widget, key in (
            ("内圈半径", self.radius, "radius"),
            ("外圈宽度", self.outer_width, "outer_width"),
            ("中央取消区", self.deadzone, "deadzone"),
            ("中央文字大小", self.font_size, "font_size"),
        ):
            form.addRow(title, widget)
            widget.valueChanged.connect((lambda value, k=key: self.set_value(k, value)))
        self.color_buttons = {}
        for key, title in (
            ("background", "轮盘底色"),
            ("accent", "高亮颜色"),
            ("foreground", "图标 / 文字"),
        ):
            button = QPushButton("选择颜色")
            self.color_buttons[key] = button
            self.update_color_button(key)
            button.clicked.connect((lambda checked=False, k=key: self.choose_color(k)))
            form.addRow(title, button)
        reset = QPushButton("恢复默认配色")
        reset.clicked.connect(self.reset_colors)
        layout.addWidget(reset)
        layout.addWidget(label("图标自动适配扇区数量；悬停扇区时，中央显示对应名称。", "muted"))
        layout.addStretch()
        self.tabs.addTab(page, "外观")

    def build_behavior(self):
        page = QWidget()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(20, 15, 20, 15)
        form = QFormLayout()
        form.setSpacing(12)
        self.hold = self.spin(200, 2000, self.draft["hold_ms"], " ms")
        self.drag = self.spin(3, 40, self.draft["drag_tolerance_px"], " px")
        form.addRow("长按触发时间", self.hold)
        form.addRow("触发前移动容差", self.drag)
        self.hold.valueChanged.connect((lambda v: self.set_value("hold_ms", v)))
        self.drag.valueChanged.connect((lambda v: self.set_value("drag_tolerance_px", v)))
        layout.addLayout(form)
        self.startup_switch = ToggleSwitch("登录 Windows 后自动启动")
        self.startup_switch.setChecked(self.startup_enabled)
        self.startup_switch.toggled.connect(self.startup_requested.emit)
        layout.addWidget(self.startup_switch)
        layout.addWidget(
            label("仅对当前 Windows 用户生效；更换程序文件夹后，请重新开启。", "muted")
        )
        self.fullscreen = ToggleSwitch("全屏应用中停用")
        self.fullscreen.setChecked(self.draft["exclude_fullscreen"])
        self.injected = ToggleSwitch("兼容远程控制与鼠标驱动")
        self.injected.setChecked(self.draft["accept_injected_input"])
        layout.addWidget(self.fullscreen)
        layout.addWidget(self.injected)
        self.fullscreen.toggled.connect((lambda v: self.set_value("exclude_fullscreen", v)))
        self.injected.toggled.connect((lambda v: self.set_value("accept_injected_input", v)))
        layout.addWidget(label("排除应用", "eyebrow"))
        layout.addWidget(
            label("每行一个进程文件名，例如 game.exe。游戏建议加入排除名单。", "muted")
        )
        self.blocked = QPlainTextEdit("\n".join(self.draft["blocked_processes"]))
        self.blocked.setMaximumHeight(100)
        layout.addWidget(self.blocked)
        layout.addWidget(label("仅允许这些应用（可留空）", "eyebrow"))
        self.allowed = QPlainTextEdit("\n".join(self.draft["allowed_processes"]))
        self.allowed.setMaximumHeight(90)
        layout.addWidget(self.allowed)
        self.blocked.textChanged.connect(
            (
                lambda: self.set_value(
                    "blocked_processes",
                    [s.strip() for s in self.blocked.toPlainText().splitlines() if s.strip()],
                )
            )
        )
        self.allowed.textChanged.connect(
            (
                lambda: self.set_value(
                    "allowed_processes",
                    [s.strip() for s in self.allowed.toPlainText().splitlines() if s.strip()],
                )
            )
        )
        layout.addStretch()
        scroll.setWidget(content)
        outer = QVBoxLayout(page)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)
        self.tabs.addTab(page, "触发与兼容")

    def set_startup_enabled(self, enabled):
        self.startup_enabled = enabled
        self.startup_switch.blockSignals(True)
        self.startup_switch.setChecked(enabled)
        self.startup_switch.blockSignals(False)

    def insert_item(self, data, row=None):
        item = QListWidgetItem()
        item.setData(Qt.ItemDataRole.UserRole, copy.deepcopy(data))
        item.setSizeHint(QSize(170, 54))
        self.decorate(item)
        if row is None:
            self.list.addItem(item)
            return item
        self.list.insertItem(row, item)
        return item

    def decorate(self, item):
        data = item.data(Qt.ItemDataRole.UserRole)
        kind = {
            "program": "程序",
            "hotkey": "快捷键",
            "screenshot": "屏幕截图",
            "settings": "系统设置",
        }.get(data.get("type"), "")
        item.setText((data.get("label") or "未命名") + "\n" + kind)
        item.setIcon(item_icon(data, "#515158"))
        item.setToolTip(data.get("label", ""))

    def load_item(self, row):
        item = self.list.item(row)
        if item is None:
            return
        self.loading = True
        data = item.data(Qt.ItemDataRole.UserRole)
        self.name.setText(data.get("label", ""))
        self.item_category.setCurrentIndex(
            max(0, self.item_category.findData(data.get("group", "auto")))
        )
        self.kind.setCurrentIndex(max(0, self.kind.findData(data.get("type"))))
        self.program_path.setText(data.get("path", ""))
        self.arguments.setPlainText("\n".join(data.get("args", [])))
        self.shortcut.setKeySequence(QKeySequence(data.get("keys", "").replace("WIN+", "Meta+")))
        self.icon_choice.setCurrentIndex(
            max(0, self.icon_choice.findData(data.get("icon", "auto")))
        )
        self.icon_path.setText(data.get("icon_path", ""))
        self.stack.setCurrentIndex(self.kind.currentIndex())
        self.loading = False
        if hasattr(self, "preview"):
            self.preview.selected = row
            self.preview.active_group = next(
                (
                    i
                    for i, g in enumerate(self.draft["groups"])
                    if g["id"] == item_group(self.draft, data)
                )
            )
            self.refresh_preview()

    def update_item(self, *args):
        if self.loading:
            return
        item = self.list.currentItem()
        if not item:
            return
        kind = self.kind.currentData()
        self.stack.setCurrentIndex(self.kind.currentIndex())
        data = {"label": self.name.text(), "type": kind, "icon": self.icon_choice.currentData()}
        if self.item_category.currentData() not in ("auto", None):
            data["group"] = self.item_category.currentData()
        if self.icon_path.text().strip():
            data["icon_path"] = self.icon_path.text().strip()
        if kind == "program":
            data.update(
                path=self.program_path.text().strip(),
                args=self.arguments.toPlainText().splitlines(),
            )
        elif kind == "hotkey":
            data["keys"] = portable_hotkey(self.shortcut.keySequence())
        item.setData(Qt.ItemDataRole.UserRole, data)
        self.decorate(item)
        self.refresh_preview()

    def set_value(self, key, value):
        self.draft[key] = value
        if hasattr(self, "preview"):
            self.refresh_preview()

    def refresh_preview(self, *args):
        if not hasattr(self, "preview"):
            return
        self.draft["items"] = [
            self.list.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.list.count())
        ]
        if self.preview.selected >= self.list.count():
            self.preview.selected = self.list.currentRow()
        if 0 <= self.preview.selected < self.list.count():
            group = item_group(self.draft, self.draft["items"][self.preview.selected])
            self.preview.active_group = next(
                (i for i, g in enumerate(self.draft["groups"]) if g["id"] == group)
            )
        self.preview.update()
        self.add_button.setEnabled(self.can_add())
        self.app_button.setEnabled(self.can_add())
        self.remove_button.setEnabled(self.list.count() > 2)
        self.filter_items()
        if not self.loading:
            if self.draft != self.saved_config:
                self.saved_indicator.setText("◷  正在保存")
                self.save_timer.start()

    def add_item(self):
        if not self.can_add():
            return
        data = {"label": "新快捷项", "type": "program", "path": "", "args": [], "icon": "auto"}
        if self.group_filter.currentData():
            data["group"] = self.group_filter.currentData()
        item = self.insert_item(data)
        self.list.setCurrentItem(item)
        self.refresh_preview()
        self.name.setFocus()
        self.name.selectAll()

    def add_application(self):
        if not self.can_add():
            return
        picker = AppPicker(self)
        if picker.exec() == QDialog.DialogCode.Accepted:
            if picker.result_item:
                data = copy.deepcopy(picker.result_item)
                if self.group_filter.currentData():
                    data["group"] = self.group_filter.currentData()
                if not self.can_add(data):
                    return
                item = self.insert_item(data)
                self.list.setCurrentItem(item)
                self.refresh_preview()

    def remove_item(self):
        if self.list.count() <= 2:
            return
        row = self.list.currentRow()
        self.list.takeItem(row)
        self.list.setCurrentRow(min(row, self.list.count() - 1))
        self.refresh_preview()

    def move_item(self, offset):
        row = self.list.currentRow()
        target = row + offset
        if row < 0 or not 0 <= target < self.list.count():
            return
        self.loading = True
        item = self.list.takeItem(row)
        self.list.insertItem(target, item)
        self.loading = False
        self.list.setCurrentRow(target)
        self.load_item(target)
        self.refresh_preview()

    def browse_program(self):
        path, _ = QFileDialog.getOpenFileName(
            self,
            "选择程序或快捷方式",
            str(Path.home() / "Desktop"),
            "应用与快捷方式 (*.exe *.com *.lnk *.url);;所有文件 (*)",
        )
        if path:
            self.program_path.setText(path)
            if self.name.text() in ("新快捷项", ""):
                self.name.setText(Path(path).stem[:16])

    def browse_icon(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "选择图标", "", "图标图片 (*.png *.svg *.ico *.jpg *.webp)"
        )
        if path:
            self.icon_path.setText(path)

    def choose_color(self, key):
        color = QColorDialog.getColor(
            QColor(self.draft[key]),
            self,
            "选择颜色",
            QColorDialog.ColorDialogOption.ShowAlphaChannel,
        )
        if color.isValid():
            value = color.name(QColor.NameFormat.HexArgb).upper()
            self.set_value(key, value)
            self.update_color_button(key)

    def update_color_button(self, key):
        pix = QPixmap(24, 24)
        pix.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pix)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor("#D1D1D6"), 1))
        painter.setBrush(QColor(self.draft[key]))
        painter.drawEllipse(3, 3, 18, 18)
        painter.end()
        self.color_buttons[key].setIcon(QIcon(pix))

    def reset_colors(self):
        for key, value in OBSIDIAN.items():
            self.draft[key] = value
            self.update_color_button(key)
        self.refresh_preview()

    def save(self):
        self.save_timer.stop()
        self.refresh_preview()
        self.save_timer.stop()
        try:
            result = validate(self.draft)
            for item in result["items"]:
                if item.get("icon_path") and not Path(item["icon_path"]).is_file():
                    raise ValueError(f"{item['label']}：自定义图标文件不存在")
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temporary = self.path.with_suffix(".tmp")
            temporary.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
            temporary.replace(self.path)
            self.result_config = result
            self.saved_config = copy.deepcopy(result)
            self.status.hide()
            self.saved_indicator.setText("✓  已保存")
            self.applied.emit(copy.deepcopy(result))
            return True
        except (ValueError, OSError) as exc:
            self.status.setObjectName("error")
            self.status.setText("无法保存：" + str(exc))
            self.status.setStyleSheet("color:#D14935;")
            self.status.show()
            self.saved_indicator.setText("!  未保存")
            return False

    def reject(self):
        self.save_timer.stop()
        if self.draft != self.saved_config and not self.save():
            return
        super().reject()

    def discard(self):
        self.save_timer.stop()
        super().reject()
