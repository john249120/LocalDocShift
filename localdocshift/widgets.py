from pathlib import Path

from PySide6.QtCore import Qt, Signal, QSize, QDir
from PySide6.QtGui import QPainter, QShortcut, QKeySequence
from PySide6.QtWidgets import QFileSystemModel
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QDialog, QFrame, QHBoxLayout, QHeaderView,
    QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPushButton,
    QSizePolicy, QStackedLayout, QStyle, QStyleOptionComboBox, QStylePainter,
    QTreeView, QVBoxLayout, QWidget,
)

from .art import BLUE, GREEN, INK, RED, INBOX, OUTBOX, icon, raster
from .formats import AUDIO_EXTS, default, legal_targets, extension, Task
from .storage import DESKTOP, display, extended

STYLE = """
QWidget {color:#1b2b46; font-size:14px; font-family:'Microsoft YaHei UI','Segoe UI';}
QMainWindow, QDialog, QWidget#base {background:#f3f6fc;}
QFrame#top {background:white;border-bottom:1px solid #e0e6f1;}
QFrame#panel {background:white;border-radius:15px;border:1px solid #dfe6f1;}
QFrame#rule {background:#e7ecf4;max-height:1px;min-height:1px;border:none;}
QLabel {background:transparent;border:none;}
QLabel#brand {font:700 21px 'Segoe UI';color:#162648;}
QLabel#title {font-size:17px;font-weight:700;}
QLabel#strong {font-weight:600;}
QLabel#sub {color:#61718b;font-size:13px;}
QLabel#muted {color:#6c7c95;font-size:12px;}
QLabel#count {background:#edf2ff;color:#315ce0;font-weight:600;font-size:13px;padding:2px 9px;border-radius:9px;}
QPushButton {padding:0 12px;min-height:35px;background:#fff;border-radius:8px;border:1px solid #d6dfef;font-weight:500;}
QPushButton:hover {background:#f1f5ff;border-color:#9bb1f1;color:#315cea;}
QPushButton:pressed {background:#e4ebff;}
QPushButton:disabled {background:#f5f7fa;color:#99a5b9;border-color:#e9edf3;}
QPushButton#primary {background:#315cea;color:white;border:1px solid #315cea;font-weight:600;}
QPushButton#primary:hover {background:#204ed9;}
QPushButton#primary:pressed {background:#193cb6;}
QPushButton#primary:disabled {background:#9cb4f7;border-color:#9cb4f7;color:white;}
QPushButton#light {background:#eff4ff;color:#315cea;border-color:#d6e2ff;font-weight:600;}
QPushButton#light:hover {background:#e2ebff;}
QPushButton#light:disabled {background:#f1f4fa;color:#8ea2ce;border-color:#e7edf6;}
QPushButton#flat, QPushButton#link {background:transparent;border:none;font-size:13px;color:#526784;min-height:27px;padding:0 5px;}
QPushButton#link {color:#315cea;}
QPushButton#flat:hover, QPushButton#link:hover {background:#edf3ff;color:#234fd1;}
QPushButton#flat:disabled, QPushButton#link:disabled {color:#a1aec1;}
QPushButton:focus {border:1px solid #7498ff;}
QComboBox,QLineEdit {background:#fbfcff;border:1px solid #d8e1f0;border-radius:8px;min-height:36px;padding:0 10px;selection-background-color:#3765ee;}
QComboBox {padding-right:23px;}
QComboBox:hover,QLineEdit:focus,QComboBox:focus {border-color:#6990f2;}
QComboBox:disabled,QLineEdit:disabled {color:#8795ad;background:#f5f7fb;}
QComboBox::drop-down {border:0;width:24px;}
QComboBox::down-arrow {image:none;border:0;width:0;height:0;}
QComboBox#mini {padding-left:7px;padding-right:7px;min-height:27px;font-size:12px;font-weight:600;border-radius:6px;}
QComboBox QAbstractItemView {padding:4px;background:white;selection-background-color:#e8efff;selection-color:#2146c1;outline:0;}
QListWidget,QTreeView {background:white;border:none;outline:0;}
QListWidget::item {border:1px solid #e4eaf4;border-radius:10px;background:#fff;margin-bottom:6px;}
QListWidget::item:hover {background:#f7faff;border-color:#bfcef1;}
QListWidget::item:selected {background:#eff4ff;border-color:#87a9ff;}
QListWidget:disabled {background:white;}
QProgressBar {background:#e9eef8;border:0;border-radius:4px;max-height:8px;min-height:8px;}
QProgressBar::chunk {border-radius:4px;background:#3a6cec;}
QScrollBar:vertical {background:transparent;width:8px;}
QScrollBar::handle:vertical {background:#d1dbea;border-radius:4px;min-height:30px;}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0;}
QCheckBox {spacing:7px;font-size:13px;}
QCheckBox::indicator {height:16px;width:16px;}
QToolTip {color:#1e3153;background:white;border:1px solid #cbd8ef;padding:5px;}
QFrame#hint {background:#f3f7ff;border-radius:10px;}
QFrame#drop {background:#fbfcff;border:1px dashed #b7c9ef;border-radius:12px;}
QFrame#drop[active="true"] {background:#ecf3ff;border:2px dashed #315cea;}
QTreeView {border:1px solid #dfe6f1;border-radius:6px;}
QTreeView::item {height:28px;}
QTreeView::item:selected {background:#dee9ff;color:#213f96;}
QHeaderView::section {background:#f6f8fc;border:0;padding:6px;}
"""


def label(text="", kind="", wrap=False):
    w = QLabel(text)
    w.setTextFormat(Qt.PlainText)
    w.setObjectName(kind)
    w.setWordWrap(wrap)
    return w


def btn(text, name="", kind="", action=None, color=None):
    w = QPushButton(text)
    w.setObjectName(kind)
    w.setCursor(Qt.PointingHandCursor)
    if name:
        w.setIcon(icon(name, color or ("white" if kind == "primary" else BLUE if kind in ("light", "link") else INK)))
        w.setIconSize(QSize(17, 17))
    if action:
        w.clicked.connect(action)
    return w


def box(parent=None, horizontal=False, margin=0, space=8):
    layout = (QHBoxLayout if horizontal else QVBoxLayout)(parent)
    layout.setContentsMargins(margin, margin, margin, margin)
    layout.setSpacing(space)
    return layout


def line():
    w = QFrame()
    w.setObjectName("rule")
    return w


def dialog(parent, title, message, details="", question=False):
    d = QMessageBox(parent)
    d.setWindowTitle(title)
    d.setTextFormat(Qt.PlainText)
    d.setText(message)
    if details:
        d.setDetailedText(details)
    d.setIcon(QMessageBox.Question if question else QMessageBox.Information)
    if question:
        ok = d.addButton("确认", QMessageBox.AcceptRole)
        d.setDefaultButton(d.addButton("返回", QMessageBox.RejectRole))
    else:
        ok = d.addButton("知道了", QMessageBox.AcceptRole)
    d.exec()
    return d.clickedButton() == ok


class Clip(QLabel):
    def __init__(self, text="", kind="", mode=Qt.ElideMiddle):
        super().__init__()
        self.setObjectName(kind)
        self.mode = mode
        self.full = text
        self.setTextFormat(Qt.PlainText)
        self.setToolTip(text)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.setMinimumHeight(20)

    def update_text(self, text):
        self.full = text
        self.setToolTip(text)
        self.setText(self.fontMetrics().elidedText(text, self.mode, self.width()))

    def resizeEvent(self, e):
        self.update_text(self.full)
        super().resizeEvent(e)


class Select(QComboBox):
    def paintEvent(self, event):
        super().paintEvent(event)
        p = QPainter(self)
        icon('down').paint(p,self.width()-23,(self.height()-15)//2,15,15)
        p.end()

    def wheelEvent(self, event):
        event.ignore()


class TargetSelect(Select):
    """Reserve label padding and the arrow, even after font or model changes."""
    def __init__(self):
        super().__init__()
        self.setSizeAdjustPolicy(QComboBox.AdjustToContents)
        self.setSizePolicy(QSizePolicy.Fixed,QSizePolicy.Fixed)

    def sizeHint(self):
        size=super().sizeHint()
        fm=self.fontMetrics()
        longest=max((fm.horizontalAdvance(self.itemText(i)) for i in range(self.count())),default=0)
        size.setWidth(max(size.width(),longest+40,78))
        return size

    def minimumSizeHint(self):
        return self.sizeHint()


class Row(QWidget):
    changed = Signal()
    details = Signal(str)
    locate = Signal(object)

    def __init__(self, path, output=False, warning=""):
        super().__init__()
        self.path = path
        self.done = False
        self.invalid = ""
        self.failed = ""
        self.output = output
        self.notice = warning
        ext = extension(path)
        colors = {"pdf":("#cd4554","#fff0f0"), "sheet":("#008565","#e2f7ef"),
                  "slides":("#cd632d","#fff0e4"), "text":("#3562cb","#eaf1ff"),
                  "audio":("#7252b3","#f0eaff")}
        family = "audio" if ext in AUDIO_EXTS else (
            "sheet" if ext in "xls xlsx ods csv et".split() else (
                "slides" if ext in "ppt pptx odp dps".split() else ("pdf" if ext=="pdf" else "text")))
        fg,bg = colors[family]
        layout = box(self, True, 10, 9)
        tag = label(ext.upper())
        tag.setStyleSheet(f"background:{bg};color:{fg};font:700 11px 'Segoe UI';border-radius:7px;")
        tag.setAlignment(Qt.AlignCenter)
        tag.setFixedSize(43,48)
        layout.addWidget(tag)
        center = box(space=1)
        self.title = Clip(path.name, "strong")
        center.addWidget(self.title)
        self.origin=Clip(display(path.parent),"muted")
        center.addWidget(self.origin)
        bottom = box(horizontal=True,space=5)
        self.status = Clip("", "muted", Qt.ElideRight)
        bottom.addWidget(self.status,1)
        self.info = btn("详情","","link",self.show_details)
        self.info.hide()
        bottom.addWidget(self.info)
        center.addLayout(bottom)
        layout.addLayout(center,1)
        if output:
            n = path.stat().st_size if path.is_file() else 0
            size = f"{n} B" if n < 1024 else (f"{n/1024:.1f} KB" if n < 1048576 else f"{n/1048576:.1f} MB")
            self.set_status(f"已完成  ·  {size}" + ("  ·  有提示" if warning else ""),GREEN)
            reveal = btn("", "pin","flat",lambda:self.locate.emit(path))
            reveal.setToolTip("在资源管理器中定位")
            reveal.setFixedWidth(28)
            reveal.setAccessibleName("定位文件")
            layout.addWidget(reveal)
        else:
            self.target_caption = label("转为", "muted")
            self.target_caption.setToolTip("选择这个文件转换后的目标格式")
            layout.addWidget(self.target_caption, 0, Qt.AlignVCenter)
            self.target = TargetSelect()
            self.target.setObjectName("mini")
            self.target.setAccessibleName(path.name+" 的目标格式")
            self.target.setToolTip("选择这个文件转换后的目标格式；只列出可转换的格式。")
            for name in legal_targets(path):
                self.target.addItem(name.upper(),name)
            self.target.setCurrentIndex(self.target.findData(default(path)))
            self.target.currentIndexChanged.connect(self.reset)
            layout.addWidget(self.target)
            self.set_status("待转换", INK)

    def set_target(self, value):
        name = value or default(self.path)
        if self.target.findData(name)<0:
            return
        self.target.setCurrentIndex(self.target.findData(name))
        self.reset()

    def reset(self):
        self.failed = self.invalid = self.notice = ""
        self.done = False
        self.changed.emit()

    def task(self):
        return Task(self.path,self.target.currentData())

    def set_status(self, message, color=INK):
        self.status.setStyleSheet(f"color:{color};font-size:12px;")
        self.status.update_text(message)
        self.info.setVisible(bool(self.invalid or self.failed or self.notice))

    def show_details(self):
        dialog(self, self.path.name, self.invalid or self.failed or self.notice or self.status.full,
               str(self.path))

    def refresh(self, office, pdf):
        self.invalid = self.task().error(office,pdf)
        self.title.setStyleSheet(f"color:{RED if self.invalid or self.failed else '#1b2b46'};")
        if self.invalid or self.failed:
            self.set_status(self.invalid or self.failed, RED)
        elif self.done:
            self.set_status("已完成" if not self.notice else "已完成 · 有提示", GREEN)
        else:
            task=self.task()
            if task.audio and task.target in ("wav","flac"):
                self.set_status("不提升音质，体积可能增大")
            elif task.target=="csv":
                self.set_status("仅导出首表")
            else:
                self.set_status("待转换")


class Empty(QFrame):
    clicked = Signal()

    def __init__(self, output):
        super().__init__()
        self.output = output
        if not output:
            self.setObjectName("drop")
            self.setCursor(Qt.PointingHandCursor)
        ly = box(self, margin=5, space=8)
        ly.addStretch(4)
        pic = label()
        pic.setPixmap(raster(OUTBOX if output else INBOX,162,99,180,110))
        ly.addWidget(pic,0,Qt.AlignCenter)
        ly.addSpacing(6)
        ly.addWidget(label("暂无输出文件" if output else "拖入文件或文件夹", "strong"),0,Qt.AlignCenter)
        ly.addWidget(label("转换成功后，双击文件即可打开" if output else "也可点击这里选择文件", "sub"),0,Qt.AlignCenter)
        if not output:
            ly.addSpacing(6)
            ly.addWidget(label("Word  /  Excel  /  PPT  /  PDF  /  WPS  /  图片  /  音频","muted"),0,Qt.AlignCenter)
            ly.addWidget(label("添加文件后，在每行选择“转为”的输出格式","muted"),0,Qt.AlignCenter)
        ly.addStretch(5)

    def mousePressEvent(self,e):
        if not self.output and e.button()==Qt.LeftButton:
            self.clicked.emit()


class FileList(QFrame):
    def __init__(self,output=False):
        super().__init__()
        self.stack = QStackedLayout(self)
        self.stack.setContentsMargins(0,0,0,0)
        self.empty = Empty(output)
        self.list = QListWidget()
        self.list.setSelectionMode(QAbstractItemView.SingleSelection if output else QAbstractItemView.ExtendedSelection)
        self.list.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.setAcceptDrops(False)
        self.list.setSpacing(0)
        self.stack.addWidget(self.empty)
        self.stack.addWidget(self.list)

    def append(self, row):
        item=QListWidgetItem()
        item.setSizeHint(QSize(1,99))
        item.setData(Qt.AccessibleTextRole,row.path.name)
        self.list.addItem(item)
        self.list.setItemWidget(item,row)
        self.stack.setCurrentIndex(1)

    def rows(self):
        return [self.list.itemWidget(self.list.item(i)) for i in range(self.list.count())]

    def clear_rows(self, selected=False):
        if selected:
            for item in self.list.selectedItems():
                self.list.takeItem(self.list.row(item))
        else:
            self.list.clear()
        self.stack.setCurrentIndex(int(bool(self.list.count())))


class Picker(QDialog):
    """A local file browser. Avoid native recent files and QFileDialog's registry state."""
    def __init__(self, parent, title, start: Path, directory=False, single=False):
        super().__init__(parent)
        self.directory = directory
        self.paths = []
        self.setWindowTitle(title)
        self.resize(735,490)
        layout=box(self,margin=18,space=12)
        top=box(horizontal=True)
        top.addWidget(btn("", "up", action=lambda:self.navigate(self.current.parent)))
        self.address=QLineEdit()
        self.address.setAccessibleName("文件或目录路径")
        self.address.setClearButtonEnabled(True)
        self.address.setPlaceholderText("输入完整路径或在下方选择")
        self.address.returnPressed.connect(self.go)
        top.addWidget(self.address,1)
        top.addWidget(btn("前往",action=self.go))
        layout.addLayout(top)
        middle=box(horizontal=True,space=12)
        nav=box()
        for path,title in [(DESKTOP,"桌面"),(DESKTOP.parent/"Documents","文档"),
                           (DESKTOP.parent/"Downloads","下载"),(Path("D:/"),"D 盘"),(Path("C:/"),"C 盘")]:
            nav.addWidget(btn(title,"folder","flat",lambda _,p=path:self.navigate(p)))
        nav.addStretch()
        middle.addLayout(nav)
        self.model=QFileSystemModel(self)
        self.model.setOption(QFileSystemModel.DontUseCustomDirectoryIcons)
        self.model.setFilter(QDir.AllDirs | QDir.NoDotAndDotDot | (QDir.Dirs if directory else QDir.Files))
        self.view=QTreeView()
        self.view.setModel(self.model)
        self.view.setRootIsDecorated(False)
        self.view.setItemsExpandable(False)
        self.view.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.view.setSelectionMode(QAbstractItemView.SingleSelection if directory or single else QAbstractItemView.ExtendedSelection)
        self.view.setSortingEnabled(True)
        self.view.sortByColumn(0,Qt.AscendingOrder)
        self.view.header().setSectionResizeMode(0,QHeaderView.Stretch)
        self.view.setColumnHidden(2,True)
        self.view.setColumnWidth(1,92)
        self.view.setColumnWidth(3,155)
        self.view.doubleClicked.connect(self.activate)
        middle.addWidget(self.view,1)
        layout.addLayout(middle,1)
        bottom=box(horizontal=True)
        bottom.addWidget(label("不选子目录时使用当前目录" if directory else "可直接粘贴路径，按 Enter 前往或打开" if single else "按住 Ctrl 或 Shift 可多选，也可粘贴完整文件路径","sub"))
        bottom.addStretch()
        bottom.addWidget(btn("取消", action=self.reject))
        bottom.addWidget(btn("选择目录" if directory else "打开",kind="primary",action=self.choose))
        layout.addLayout(bottom)
        for b in self.findChildren(QPushButton):
            b.setAutoDefault(False)
        self.jump=QShortcut(QKeySequence("Ctrl+L"),self)
        self.jump.activated.connect(self.focus_address)
        self.navigate(start if start.is_dir() else Path("D:/"))

    def focus_address(self):
        self.address.setFocus()
        self.address.selectAll()

    def navigate(self,p):
        if not p.is_dir():
            return dialog(self,"路径不可用","找不到该文件夹")
        self.current=p.resolve()
        self.address.setText(str(self.current))
        self.view.clearSelection()
        self.view.setRootIndex(self.model.setRootPath(str(p)))

    def activate(self,index):
        p=Path(self.model.filePath(index))
        if p.is_dir():
            self.navigate(p)
        else:
            self.paths=[p]
            self.accept()

    def typed(self):
        return extended(self.current / self.address.text().strip().strip('"'))

    def go(self):
        p=self.typed()
        if p.is_file() and not self.directory:
            self.paths=[p]
            self.accept()
        else:
            self.navigate(p)

    def choose(self):
        p=self.typed()
        chosen=[Path(self.model.filePath(i)) for i in self.view.selectionModel().selectedRows()]
        if p!=self.current:
            chosen=[p]
        if self.directory:
            chosen=chosen or [self.current]
            if not all(c.is_dir() for c in chosen):
                return dialog(self,"目录不可用","请选择一个已有文件夹。")
        elif len(chosen)==1 and chosen[0].is_dir():
            return self.navigate(chosen[0])
        elif not chosen or not all(c.is_file() for c in chosen):
            return dialog(self,"未选择文件","请选择文件，或使用“添加文件夹”递归导入。")
        self.paths=chosen
        self.accept()
