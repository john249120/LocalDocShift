from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
from threading import Event

from PySide6.QtCore import QThread, Qt, Signal, QTimer, QTranslator, QLibraryInfo, QLocale, QRect
from PySide6.QtGui import QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QDialog, QFrame, QLineEdit, QMainWindow, QProgressBar,
    QPushButton, QSizePolicy, QStyleFactory, QWidget,
)

from . import VERSION
from .process import cancel_event, Cancelled
from .preflight import preflight
from .formats import PLAIN_AUDIO_EXTS
from PySide6.QtWidgets import QScrollArea, QInputDialog, QPlainTextEdit
from .media import IMAGES
from .convert import media_outputs
from .formats import QQ_AUDIO_EXTS, OTHER_AUDIO_EXTS
from PySide6.QtWidgets import QListWidget, QListWidgetItem, QAbstractItemView, QSpinBox
from .art import BLUE, GREEN, INK, RED, icon, logo
from .convert import batch, probe_pdf, readable
from .formats import Task, legal_targets, collect, key, GROUPS, default, extension
from .storage import Storage, DESKTOP, detect_wps, version_of, write_json, display, extended
from .widgets import FileList, Picker, Row, Select, Clip, STYLE, box, btn, dialog, label, line

TITLE = "文档转档助手"
LIMITS = ("不支持扫描件 OCR、PDF 转 PPT 或 Excel、带密码 Office 文档、宏启用文档和 Word 与 PPT 之间的版式重排。"
          "\n表格导出 CSV 通常只有第一张工作表。复杂排版和字体可能有变化，请核对导出结果。"
          "\n音频支持 MP3/FLAC/WAV/M4A/AAC/OGG/Opus/WMA/AIFF/APE/ALAC 等常见格式，"
          "以及 QQ 音乐加密格式和网易云 NCM、酷狗 KGM/KGG/VPR、酷我 KWM、虾米 XM 等。"
          "\n.mgg/.mflac 的新版 musicex 需要本机 QQ 音乐运行并登录有权限的账号，不会绕过会员或购买权限；"
          "\nKGG 还需本机酷狗数据库，缺少所需密钥的变体会失败。有损音频转 FLAC/WAV 不会恢复原音质。"
          "\nQQ 音乐专用文件可能读取本机登录配置和 QQ 音乐进程内存，并向 QQ 音乐接口发送账号认证信息及歌曲标识；"
          "\n其他平台专用音频可能读取本地客户端数据库。仅处理已获授权的内容，可在设置中禁用专用音频。")


class Runner(QThread):
    progress = Signal(object,str)
    result = Signal(object)

    def __init__(self, work, parent):
        super().__init__(parent)
        self.work = work
        self.cancel = Event()
        self.value = self.error = None

    def run(self):
        token=cancel_event.set(self.cancel)
        try:
            self.value = self.work(self)
        except Cancelled:
            self.error="已取消当前任务，已发布的文件保留。"
        except Exception as e:
            self.error = readable(e)
        finally:
            self.work=None
            cancel_event.reset(token)


class Preferences(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("设置与引擎诊断")
        self.setMinimumWidth(430)
        self.home = parent
        outer=box(self)
        pane=QScrollArea()
        pane.setWidgetResizable(True)
        content=QWidget()
        pane.setWidget(content)
        outer.addWidget(pane)
        self.resize(640, min(740,QApplication.primaryScreen().availableGeometry().height()-50))
        ly=box(content,margin=18,space=10)
        ly.addWidget(label("本地转换引擎","title"))
        self.engine=label("","strong")
        ly.addWidget(self.engine)
        self.where=Clip("","sub")
        ly.addWidget(self.where)
        ly.addWidget(label(parent.pdf_desc,"sub",True))
        ly.addWidget(label(f"WPS Office  ·  {detect_wps()}    仅检测安装情况，WPS 文件由 LibreOffice 转换。","sub",True))
        ly.addWidget(label("音频  ·  常见格式由 FFmpeg 转码；QQ 音乐由 mflac2mp3 解密；"
                           "其他平台由 Unlock Music CLI 解密。新版 musicex 需本机 QQ 音乐运行并登录。","sub",True))
        ly.addWidget(line())
        ly.addWidget(label("自定义 LibreOffice 程序","strong"))
        row=box(horizontal=True)
        self.path=QLineEdit(parent.custom_engine)
        self.path.setPlaceholderText("留空时优先使用随附引擎")
        row.addWidget(self.path,1)
        row.addWidget(btn("浏览","folder",action=self.browse))
        row.addWidget(btn("重置",kind="flat",action=self.path.clear))
        self.path.textChanged.connect(self.inspect)
        ly.addLayout(row)
        ly.addWidget(label("请选择可信的 soffice.com。安装版仅回退到随附引擎。","muted",True))
        ly.addWidget(line())
        self.overwrite=QCheckBox("覆盖同名输出（仍保护队列中的源文件）")
        self.overwrite.setChecked(parent.overwrite.isChecked())
        ly.addWidget(self.overwrite)
        ly.addWidget(label("关闭时自动编号，如“报告 (2).pdf”。","sub"))
        self.wav=QCheckBox("普通音频转 WAV 保留采样率和源位深（关闭使用 16 位）")
        self.wav.setChecked(parent.cfg.get("preserve_wav",True))
        ly.addWidget(self.wav)
        self.offline=QCheckBox("禁用专用音频和账号访问（普通音频可用）")
        self.offline.setChecked(parent.cfg.get("disable_special",False))
        ly.addWidget(self.offline)
        self.logging=QCheckBox("记录匿名转换状态（不保存文件名、路径或错误正文）")
        self.logging.setChecked(parent.cfg.get("log_enabled",True))
        ly.addWidget(self.logging)
        self.restore=QCheckBox("恢复默认输出目录")
        ly.addWidget(self.restore)
        ly.addWidget(Clip(str(parent.store.root/"output"),"sub"))
        ly.addWidget(line())
        ly.addWidget(label(LIMITS,"sub",True))
        row=box(horizontal=True)
        row.addWidget(label(f"{TITLE}   v{VERSION}","muted"))
        row.addStretch()
        row.addWidget(btn("取消",action=self.reject))
        row.addWidget(btn("保存并检测",kind="primary",action=self.accept))
        ly.addLayout(row)
        self.inspect()

    def inspect(self):
        exe=self.home.store.find_office(self.path.text().strip().strip('"'))
        source="未找到" if not exe else "随附" if exe==self.home.store.bundled else "自定义" if self.path.text().strip() else "开发回退"
        self.engine.setText("LibreOffice  ·  "+source+"  ·  "+version_of(exe))
        self.engine.setStyleSheet("color:"+(GREEN if exe else RED))
        self.where.update_text(str(exe or "请选择 LibreOffice 的 soffice.com"))

    def browse(self):
        d=Picker(self,"选择 soffice.com",self.home.office.parent if self.home.office else self.home.store.root,single=True)
        if d.exec():
            self.path.setText(str(d.paths[0]))


class Organize(QDialog):
    def __init__(self, parent, paths):
        super().__init__(parent)
        self.setWindowTitle("图片与 PDF 整理")
        self.resize(600,min(620,QApplication.primaryScreen().availableGeometry().height()-48))
        pane=QScrollArea()
        pane.setWidgetResizable(True)
        content=QWidget()
        pane.setWidget(content)
        box(self).addWidget(pane)
        layout=box(content,margin=16)
        layout.addWidget(label("从左侧队列取材，可拖动排序或取消勾选。仅生成新文件，重名自动编号。","sub",True))
        self.items=QListWidget()
        self.items.setMinimumHeight(100)
        self.items.setDragDropMode(QAbstractItemView.InternalMove)
        for path in paths:
            it=QListWidgetItem(display(path),self.items)
            it.setData(Qt.UserRole,path)
            it.setCheckState(Qt.Checked)
        layout.addWidget(self.items)
        self.mode=Select()
        for title,code in [("合并为 PDF（图片、PDF 可混排）","merge"),("每页拆成一份 PDF","split"),
                  ("提取指定页为 PDF","extract"),("无损压缩 PDF","compress"),("导出 JPG","jpg"),
                  ("导出 PNG","png"),("导出 WebP","webp")]:
            self.mode.addItem(title,code)
        layout.addWidget(self.mode)
        self.pages=QLineEdit()
        self.pages.setPlaceholderText("PDF 页码，例如 1,3-5，留空为全部")
        layout.addWidget(self.pages)
        self.fields={}
        for key,title,lo,hi,value in [("dpi","PDF 转图片分辨率（DPI）",72,600,150),
                                    ("edge","图片最长边像素（0 为原尺寸）",0,30000,0),
                                    ("quality","JPG / WebP 质量",10,100,90),
                                    ("kb","图片体积上限 KB（0 为不限）",0,100000,0)]:
            row=box(horizontal=True)
            row.addWidget(label(title))
            spin=self.fields[key]=QSpinBox()
            spin.setRange(lo,hi)
            spin.setValue(value)
            row.addWidget(spin)
            layout.addLayout(row)
        self.bg=Select()
        self.bg.addItem("透明区域填白","white")
        self.bg.addItem("透明区域填黑","black")
        layout.addWidget(self.bg)
        layout.addWidget(label("合并请勾选多项，其他操作仅勾选一项。页面整理可能改变签名、书签和表单，请保留原件。","sub",True))
        self.secret=QLineEdit()
        self.secret.setEchoMode(QLineEdit.Password)
        self.secret.setPlaceholderText("可选：获授权的 PDF 打开密码，同批共用，不保存，输出不加密")
        layout.addWidget(self.secret)
        self.mode.currentIndexChanged.connect(self.update_fields)
        self.items.itemChanged.connect(self.update_fields)
        self.update_fields()
        layout.addWidget(btn("开始整理",kind="primary",action=self.accept))

    def selected(self):
        return [it.data(Qt.UserRole) for it in (self.items.item(i) for i in range(self.items.count()))
                if it.checkState()==Qt.Checked]

    def update_fields(self):
        mode=self.mode.currentData()
        pdf=any(extension(p)=="pdf" for p in self.selected())
        image=any(extension(p) in IMAGES for p in self.selected())
        self.pages.setEnabled(pdf and mode in ("split","extract","jpg","png"))
        self.fields["dpi"].setEnabled(pdf and mode in ("jpg","png"))
        self.fields["edge"].setEnabled(image)
        self.fields["quality"].setEnabled(mode in ("jpg","webp"))
        self.fields["kb"].setEnabled(image and mode in ("jpg","webp"))
        self.bg.setEnabled(image and mode in ("merge","jpg"))

    def accept(self):
        paths=self.selected()
        mode=self.mode.currentData()
        if not paths or (mode!="merge" and len(paths)!=1):
            return dialog(self,"请检查勾选","合并可选择多项，其他操作请选择一项。")
        pdf=extension(paths[0])=="pdf"
        if (not pdf and mode in ("split","extract","compress")) or (pdf and mode=="webp"):
            return dialog(self,"格式不匹配","请选择匹配的操作。PDF 可导出 JPG 或 PNG。")
        self.options=dict(mode=mode,pages=self.pages.text() if self.pages.isEnabled() else "",
                          background=self.bg.currentData(),**{k:v.value() for k,v in self.fields.items() if v.isEnabled()})
        super().accept()


class Window(QMainWindow):
    def __init__(self, store: Storage):
        super().__init__()
        self.store=store
        self.setWindowTitle(TITLE)
        self.setWindowIcon(QIcon(logo(64)))
        self.setAcceptDrops(True)
        self.setMinimumSize(480,320)
        self.batch_id=0
        self.organized_from=""
        self.load_error=""
        try:
            self.cfg=store.load()
        except (OSError, ValueError):
            self.cfg={}
            self.load_error="无法读取 data/settings.json，本次使用默认设置。"
        self.custom_engine=self.string("engine")
        self.custom_out=self.string("output")
        self.last_dir=DESKTOP
        self.office=store.find_office(self.custom_engine)
        self.pdf_desc="正在检查 PDF 引擎…"
        self.pdf_ok=None
        self.runner=None
        self.operation=""
        self.exit_requested=False
        self.output_error=""
        self.total=self.ok=self.failed=0
        self.task_rows={}
        self.make_ui()
        self.restore_geometry()
        self.update_out()
        self.probe()
        self.shortcuts=[]
        for seq,action in (("Ctrl+O",self.pick_files),("Ctrl+Shift+O",self.pick_dir),
                            ("Delete",self.remove_selected),("Ctrl+Return",self.start)):
            sc=QShortcut(QKeySequence(seq),self)
            sc.activated.connect(action)
            self.shortcuts.append(sc)
        if self.load_error:
            QTimer.singleShot(0,lambda:dialog(self,"设置读取失败",self.load_error))

    def string(self,name):
        val=self.cfg.get(name)
        return val if isinstance(val,str) else ""

    def make_ui(self):
        base=QWidget()
        base.setObjectName("base")
        self.viewport_area=QScrollArea()
        self.viewport_area.setWidgetResizable(True)
        self.viewport_area.setFrameShape(QFrame.NoFrame)
        base.setMinimumSize(1040,640)
        self.viewport_area.setWidget(base)
        self.setCentralWidget(self.viewport_area)
        page=box(base,space=0)
        top=QFrame()
        top.setObjectName("top")
        top.setFixedHeight(73)
        bar=box(top,True,space=12)
        bar.setContentsMargins(24,0,24,0)
        symbol=label()
        symbol.setPixmap(logo(37))
        bar.addWidget(symbol)
        bar.addWidget(label(TITLE,"brand"))
        bar.addStretch()
        self.lo_light=label()
        self.pdf_light=label()
        bar.addWidget(self.lo_light,0,Qt.AlignVCenter)
        bar.addWidget(self.pdf_light,0,Qt.AlignVCenter)
        bar.addSpacing(10)
        self.preferences=btn("设置","settings",action=self.settings)
        self.preferences.setToolTip("设置与引擎诊断")
        bar.addWidget(self.preferences)
        page.addWidget(top)

        area=box(horizontal=True,space=16)
        area.setContentsMargins(20,20,20,0)
        page.addLayout(area,1)
        left,self.left_count=self.panel(area,"待转换文件","list",37)
        middle,_=self.panel(area,"转换设置","sliders",30)
        right,self.right_count=self.panel(area,"输出产物","output",33)

        row=box(horizontal=True)
        self.add=btn("添加文件","plus","primary",self.pick_files)
        self.add_dir=btn("添加文件夹","folder","",self.pick_dir)
        row.addWidget(self.add,1)
        row.addWidget(self.add_dir,1)
        left.addLayout(row)
        self.inputs=FileList()
        self.inputs.empty.clicked.connect(self.pick_files)
        self.add.setFocus()
        self.inputs.list.itemSelectionChanged.connect(self.selected)
        self.inputs.list.itemDoubleClicked.connect(lambda item:self.inputs.list.itemWidget(item).show_details())
        left.addWidget(self.inputs,1)
        left.addWidget(line())
        row=box(horizontal=True)
        self.remove=btn("移除选中","remove","flat",self.remove_selected)
        self.clear=btn("清空","trash","flat",self.remove_all)
        self.tools=btn("图片 / PDF 整理",kind="link",action=self.organize)
        row.addWidget(self.tools)
        row.addWidget(self.remove)
        row.addStretch()
        row.addWidget(self.clear)
        left.addLayout(row)
        self.middle=middle
        self.build_center()

        self.open_dir=btn("打开输出文件夹","folders","",self.open_output)
        right.addWidget(self.open_dir)
        self.products=FileList(True)
        self.products.list.itemDoubleClicked.connect(self.open_result)
        self.open_key=QShortcut(QKeySequence("Return"),self.products.list)
        self.open_key.setContext(Qt.WidgetShortcut)
        self.open_key.activated.connect(lambda:self.open_result(self.products.list.currentItem())
                                        if self.products.list.currentItem() else None)
        right.addWidget(self.products,1)
        right.addWidget(line())
        self.out_hint=label("双击打开文件，点击定位图标查看位置","muted")
        self.out_hint.setMinimumHeight(27)
        right.addWidget(self.out_hint,0,Qt.AlignCenter)

        bottom=box(horizontal=True,space=6)
        bottom.setContentsMargins(24,7,20,8)
        shield=label()
        shield.setPixmap(icon("shield",GREEN).pixmap(17,17))
        bottom.addWidget(shield)
        bottom.addWidget(label("文档本地处理 · 专用音频可能联网","sub"))
        bottom.addSpacing(12)
        self.message=Clip("", "sub", Qt.ElideRight)
        bottom.addWidget(self.message,1)
        bottom.addWidget(btn("支持格式与限制","info","flat",self.support))
        page.addLayout(bottom)

    def panel(self, area, title, name, ratio):
        p=QFrame()
        p.setObjectName("panel")
        p.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Expanding)
        layout=box(p,margin=17,space=12)
        head=box(horizontal=True)
        glyph=label()
        glyph.setPixmap(icon(name,BLUE,20).pixmap(20,20))
        head.addWidget(glyph)
        head.addWidget(label(title,"title"))
        count=label("0","count")
        if name!="sliders":
            head.addWidget(count)
        head.addStretch()
        layout.addLayout(head)
        area.addWidget(p,ratio)
        return layout,count

    def build_center(self):
        ly=self.middle
        ly.setSpacing(9)
        ly.addWidget(line())
        ly.addSpacing(2)
        heading=box(horizontal=True)
        heading.addWidget(label("目标格式","strong"))
        heading.addStretch()
        self.plan_button=btn("完整计划",kind="link",action=self.show_plan)
        self.plan_button.setToolTip("按执行顺序查看全部文件、目标和跳过原因")
        heading.addWidget(self.plan_button)
        ly.addLayout(heading)
        self.auto_format=btn("自动选择",kind="light",action=self.auto_formats)
        self.auto_format.setAccessibleName("自动选择推荐的目标格式")
        self.auto_format.setToolTip("按推荐格式重设未完成项：PDF 转 DOCX，MP3 转 WAV（编辑用，不提升音质），其余音频转 MP3，其他转 PDF")
        ly.addWidget(self.auto_format)
        ly.addWidget(label("点击“自动选择”会按推荐格式重设未完成项：PDF 转 DOCX，MP3 转 WAV（编辑用，不提升音质），其余音频转 MP3，其他转 PDF。也可以在左侧逐行选择。","muted",True))
        ly.addSpacing(5)
        row=box(horizontal=True)
        row.addWidget(label("输出目录","strong"))
        row.addStretch()
        self.reset_dir=btn("恢复默认",kind="link",action=lambda:self.set_output(""))
        row.addWidget(self.reset_dir)
        ly.addLayout(row)
        row=box(horizontal=True,space=6)
        self.folder=QLineEdit()
        self.folder.setReadOnly(True)
        self.folder.setFocusPolicy(Qt.ClickFocus)
        self.folder.setAccessibleName("输出目录")
        self.folder.setStyleSheet("font-size:13px;padding:0 6px;")
        self.browse=btn("","folders",action=self.choose_output,color=BLUE)
        self.browse.setFixedSize(42,38)
        self.browse.setToolTip("更改输出目录")
        self.browse.setAccessibleName("更改输出目录")
        row.addWidget(self.folder,1)
        row.addWidget(self.browse)
        ly.addLayout(row)
        self.overwrite=QCheckBox("覆盖同名输出")
        self.overwrite.setChecked(self.cfg.get("overwrite") is True)
        self.overwrite.setToolTip("关闭时自动加 (2)、(3)，始终保护源文件。")
        self.overwrite.toggled.connect(self.save)
        ly.addWidget(self.overwrite)
        ly.addStretch(1)
        self.summary_box=QFrame()
        self.summary_box.setObjectName("hint")
        tips=box(self.summary_box,margin=12,space=5)
        note=box(horizontal=True,space=5)
        glyph=label()
        glyph.setPixmap(icon("info",BLUE).pixmap(15,15))
        note.addWidget(glyph)
        note.addWidget(label("转换计划与提示","strong"))
        note.addStretch()
        tips.addLayout(note)
        self.plan_hint=Clip("","sub",Qt.ElideRight)
        tips.addWidget(self.plan_hint)
        self.conflict_hint=label("","sub",True)
        tips.addWidget(self.conflict_hint)
        tips.addWidget(label("无 OCR，扫描件转 Word 可能只有图片。","sub",True))
        self.overwrite.toggled.connect(self.update_hint)
        self.update_hint()
        ly.addWidget(self.summary_box)
        ly.addStretch(2)
        self.start_btn=btn("开始转换","convert","primary",self.start)
        self.start_btn.setStyleSheet("font-size:16px;min-height:45px;")
        self.start_btn.setFixedHeight(47)
        ly.addWidget(self.start_btn)
        self.msg=Clip("请先添加文件","sub",Qt.ElideRight)
        ly.addWidget(self.msg)
        self.progress=QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setRange(0,1)
        self.progress.setValue(0)
        ly.addWidget(self.progress)
        row=box(horizontal=True)
        self.good=label("成功  0")
        self.good.setStyleSheet("color:#078166;font-size:13px;font-weight:600;")
        self.bad=label("失败  0")
        self.bad.setStyleSheet("color:#bc4052;font-size:13px;font-weight:600;")
        self.cancel_btn=btn("取消",kind="flat",action=self.cancel)
        row.addWidget(self.good)
        row.addSpacing(5)
        row.addWidget(self.bad)
        row.addStretch()
        row.addWidget(self.cancel_btn)
        ly.addLayout(row)
        self.mutables=[self.tools,self.add,self.add_dir,self.clear,self.remove,self.auto_format,
                       self.browse,self.reset_dir,self.overwrite,self.preferences]

    def update_hint(self):
        self.conflict_hint.setText("将替换同名输出，队列源文件始终保留。" if self.overwrite.isChecked()
                                   else "同名文件自动编号，保留已有输出。")

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,"summary_box"):
            self.summary_box.setVisible(self.height()>=705)

    def restore_geometry(self):
        values=self.cfg.get("window",[])
        screen=QApplication.primaryScreen().availableGeometry()
        self.resize(min(screen.width(),1180), min(screen.height()-32,760))
        if isinstance(values,list) and len(values)==4 and all(type(n)==int and abs(n)<100000 for n in values):
            rect=QRect(*values)
            if any(s.availableGeometry().contains(rect.topLeft()) for s in QApplication.screens()):
                area=next(s.availableGeometry() for s in QApplication.screens() if s.availableGeometry().contains(rect.topLeft()))
                rect.setWidth(min(rect.width(),area.width()))
                rect.setHeight(min(rect.height(),area.height()-32))
                if rect.right()>area.right():
                    rect.moveRight(area.right())
                if rect.bottom()>area.bottom()-32:
                    rect.moveBottom(area.bottom()-32)
                self.setGeometry(rect)
        if self.cfg.get("maximized") is True:
            self.setWindowState(Qt.WindowMaximized)

    def save(self):
        geo=self.normalGeometry() if self.isMaximized() else self.geometry()
        self.cfg=dict(preserve_wav=self.cfg.get("preserve_wav",True),disable_special=self.cfg.get("disable_special",False),log_enabled=self.cfg.get("log_enabled",True),engine=self.custom_engine,output=self.custom_out,
                      overwrite=self.overwrite.isChecked(),window=list(geo.getRect()),maximized=self.isMaximized())
        try:
            write_json(self.store.settings,self.cfg)
        except OSError:
            self.notice("设置保存失败，请检查 data 目录权限。",True)

    def notice(self,text,error=False):
        self.message.setStyleSheet("color:"+(RED if error else INK)+";font-size:13px;")
        self.message.update_text(text)

    def lights(self):
        for widget, name, ready in ((self.lo_light,"LibreOffice",bool(self.office)),
                                    (self.pdf_light,"PDF 引擎",self.pdf_ok)):
            state,fg,bg=("检测中",INK,"#edf2f8") if ready is None else (
                ("就绪","#0a795e","#eaf8f2") if ready else ("不可用",RED,"#fff0f1"))
            widget.setText(f"●  {name}  {state}")
            widget.setStyleSheet(f"background:{bg};color:{fg};font-size:12px;font-weight:600;padding:6px 11px;border-radius:13px;")
        self.lo_light.setToolTip(str(self.office or "在设置中指定 soffice.com"))
        self.pdf_light.setToolTip(self.pdf_desc)

    def update_out(self):
        self.out=Path(self.custom_out) if self.custom_out else self.store.root / "output"
        try:
            self.out=self.store.output(self.custom_out)
            self.output_error=""
        except (OSError,ValueError) as e:
            self.output_error=f"输出目录不可写或路径无效：{e}"
        self.folder.setText(display(self.out))
        self.folder.setCursorPosition(0)
        self.folder.setToolTip(self.output_error or display(self.out))
        self.folder.setStyleSheet(f"font-size:13px;padding:0 6px;color:{RED if self.output_error else INK};")

    def set_output(self, value):
        self.custom_out=value
        self.update_out()
        self.save()
        self.refresh()
        if self.output_error:
            dialog(self,"请更换输出目录",self.output_error)

    def choose_output(self):
        d=Picker(self,"选择 D 盘输出目录",self.out,directory=True)
        if d.exec():
            p=d.paths[0]
            self.set_output("" if p==self.store.root/"output" else display(p))

    def settings(self):
        d=Preferences(self)
        if d.exec():
            self.cfg["preserve_wav"]=d.wav.isChecked()
            self.cfg["disable_special"]=d.offline.isChecked()
            self.cfg["log_enabled"]=d.logging.isChecked()
            self.custom_engine=d.path.text().strip().strip('"')
            self.office=self.store.find_office(self.custom_engine)
            self.overwrite.setChecked(d.overwrite.isChecked())
            if d.restore.isChecked():
                self.custom_out=""
            self.update_out()
            self.save()
            self.probe()

    def show_text(self,title,text):
        d=QDialog(self)
        d.setWindowTitle(title)
        d.resize(min(self.width()-40,740),min(self.height()-40,540))
        layout=box(d,margin=16)
        body=QPlainTextEdit(d)
        body.setAccessibleName(title)
        body.setReadOnly(True)
        body.setPlainText(text)
        layout.addWidget(body,1)
        close=btn("关闭",kind="primary",action=d.accept)
        layout.addWidget(close,0,Qt.AlignRight)
        d.exec()

    def support_text(self):
        selected=self.inputs.list.selectedItems()
        sections=[]
        if selected:
            sections.append(f"已选 {len(selected)} 个文件 · 当前可用目标")
            for item in selected:
                row=self.inputs.list.itemWidget(item)
                task=row.task()
                options=legal_targets(row.path)
                if task.audio and row.invalid:
                    options=()
                else:
                    options=[t for t in options if not Task(row.path,t).error(
                        bool(self.office),self.pdf_ok is True)]
                choices="、".join(t.upper() for t in options) or "暂无可用目标"
                reason=f"\n当前目标不可用：{row.invalid}" if row.invalid else ""
                sections.append(f"{display(row.path)}\n当前 {task.target.upper()}　·　可选 {choices}{reason}")
        else:
            sections.append("在左侧选中文件后，再打开此窗口可查看每个文件当前可用的目标。")
        sections.append("格式范围 · 同格式和别名已排除")
        for inputs,_,title in GROUPS:
            grouped={}
            for ext in inputs.split():
                grouped.setdefault(legal_targets(Path("sample."+ext)),[]).append(ext.upper())
            lines=["、".join(src)+" → "+"、".join(t.upper() for t in targets)
                   for targets,src in grouped.items()]
            sections.append(title+"\n"+"\n".join(lines))
        sections.append("输出仅限 D 盘。专用音频能否完成转换还取决于客户端和授权。\n"+LIMITS)
        return "\n\n".join(sections)

    def support(self):
        self.show_text("支持格式与限制",self.support_text())

    def run_job(self,operation,work):
        self.operation=operation
        r=self.runner=Runner(work,self)
        r.progress.connect(self.progressing)
        r.result.connect(self.completed)
        r.finished.connect(self.finished_job)
        self.refresh()
        r.start()

    def probe(self):
        self.pdf_ok=None
        self.lights()
        self.run_job("probe",lambda _:probe_pdf(self.store))

    def finished_job(self):
        r=self.runner
        value,error=r.value,r.error
        op=self.operation
        self.operation=""
        self.runner=None
        r.deleteLater()
        if op=="probe":
            self.pdf_ok=not error
            self.pdf_desc=error or f"pdf2docx  {value['version']}    ·    PyMuPDF  {value['mupdf']}    ·    已通过加载检测"
            self.lights()
            if not self.office or error or self.output_error:
                reason=self.output_error or error or "未找到 LibreOffice。请打开设置选择 soffice.com。"
                self.notice(reason,True)
                if not self.exit_requested:
                    dialog(self,"请检查引擎或输出目录",reason)
        elif error:
            self.notice(error,True)
            if op=="organize" and not self.exit_requested and not r.cancel.is_set():
                dialog(self,"整理未完成",error)
        elif op=="organize":
            for path in value:
                self.product(path)
            self.notice(f"整理结束，已生成 {len(value)} 个文件。")
        elif op=="scan":
            self.add_paths(*value)
        elif op=="convert":
            count=self.ok+self.failed
            if count<self.total:
                for row in self.task_rows.values():
                    if not row.done and not row.failed:
                        row.set_status("已取消，可重新开始")
            summary=("已取消" if count<self.total else "转换结束")+f"  ·  {count} / {self.total}"
            self.msg.update_text(summary)
            warnings=sum(bool(row.notice) for row in self.task_rows.values())
            if warnings:
                summary+=f" · {warnings} 项有提示，请查看详情"
            self.notice(f"{summary}     成功 {self.ok} 份，失败 {self.failed} 份"+
                        ("。点击失败行的“详情”查看原因。" if self.failed else ""),bool(self.failed))
        self.refresh()
        if self.exit_requested:
            self.close()

    def selected(self):
        self.remove.setEnabled(not self.runner and bool(self.inputs.list.selectedItems()))

    def refresh(self):
        rows=self.inputs.rows()
        busy=bool(self.runner)
        for w in self.mutables:
            w.setEnabled(not busy)
        self.selected()
        self.clear.setEnabled(not busy and bool(rows))
        self.auto_format.setEnabled(not busy and bool(rows))
        self.reset_dir.setEnabled(not busy and bool(self.custom_out))
        self.cancel_btn.setEnabled(self.operation in ("scan","convert","organize") and not self.runner.cancel.is_set())
        self.left_count.setText(str(len(rows)))
        self.right_count.setText(str(self.products.list.count()))
        for row in rows:
            row.target.setEnabled(not busy)
            if self.operation!="convert":
                row.refresh(bool(self.office),self.pdf_ok is not False)
                task=row.task()
                if extension(task.src) in QQ_AUDIO_EXTS|OTHER_AUDIO_EXTS and self.cfg.get("disable_special"):
                    row.invalid="已在设置中禁用专用音频"
                    row.set_status(row.invalid,RED)
                elif task.audio:
                    base=self.store.root/"engine"
                    required=[base/"ffmpeg/bin/ffmpeg.exe"]
                    probe=base/"ffmpeg/bin/ffprobe.exe"
                    if extension(task.src) not in PLAIN_AUDIO_EXTS:
                        required.append(probe)
                    elif (getattr(sys,"frozen",False) or base.exists()) and not probe.is_file():
                        row.set_status("缺 FFprobe，无法复核时长",RED)
                    if extension(task.src) in OTHER_AUDIO_EXTS:
                        required.append(base/"unlock-music/um.exe")
                    if getattr(sys,"frozen",False) or base.exists():
                        for path in required:
                            if not path.is_file() or not path.stat().st_size:
                                row.invalid=f"缺少 {path.name}，请恢复音频组件。"
                                row.set_status(row.invalid,RED)
                                break
        self.update_plan()
        invalid=sum(bool(row.invalid) for row in rows)
        pending=[row for row in rows if not row.done]
        self.start_btn.setEnabled(bool(any(not r.invalid for r in (pending or rows))
                                       and not busy and not self.output_error))
        if self.operation=="convert":
            return
        self.start_btn.setText("重试失败文件" if pending and all(row.failed for row in pending)
                               else ("再次转换" if rows and not pending else "开始转换"))
        if self.operation=="scan":
            self.msg.update_text("正在扫描文件夹…")
        elif self.operation=="probe":
            self.msg.update_text("正在检查转换引擎…")
        elif self.output_error:
            self.msg.update_text("输出目录不可写，请更换目录")
        elif invalid:
            self.msg.update_text(f"{invalid} 项不可用，其余可继续")
        elif not rows:
            self.msg.update_text("请先添加文件")
        elif not self.total or self.msg.full.startswith(("正在","引擎","输出")) or "有误" in self.msg.full:
            self.msg.update_text(f"待转换  ·  {len(pending)} 个文件")
        alert=bool((invalid or self.output_error or not self.office or self.pdf_ok is False) and not busy)
        self.msg.setStyleSheet("font-size:13px;color:"+ (RED if alert else INK)+";")

    def changed(self):
        if not self.runner:
            self.total=0
            self.refresh()

    def plan_rows(self):
        rows=self.inputs.rows()
        pending=[r for r in rows if not r.done] or rows
        return [r for r in pending if not r.invalid],[r for r in pending if r.invalid]

    def plan_summary(self,ready,skipped):
        counts={}
        for row in ready:
            pair=(extension(row.path).upper(),row.target.currentData().upper())
            counts[pair]=counts.get(pair,0)+1
        text="；".join(f"{src} → {dst} × {n}" for (src,dst),n in counts.items())
        if skipped:
            text+=("；" if text else "")+f"跳过 {len(skipped)} 项"
        return text

    def update_plan(self):
        ready,skipped=self.plan_rows()
        self.plan_button.setEnabled(bool(ready or skipped) and not self.runner)
        summary=self.plan_summary(ready,skipped)
        self.plan_hint.update_text("计划："+summary if summary else "计划：添加文件后按推荐格式显示")

    def plan_text(self):
        ready,skipped=self.plan_rows()
        repeat=bool(ready) and all(r.done for r in ready)
        lines=[("再次转换" if repeat else "本次转换")+f" · {len(ready)} 个文件",
               self.plan_summary(ready,skipped),"",f"输出目录　{display(self.out)}",
               self.conflict_hint.text()]
        if self.output_error:
            lines.append(self.output_error)
        for n,row in enumerate(ready,1):
            lines.extend(["",f"{n}. {display(row.path)}",f"    {extension(row.path).upper()} → {row.task().target.upper()}"])
        if skipped:
            lines.extend(["","以下文件将跳过"])
            for row in skipped:
                lines.extend([display(row.path),"    "+row.invalid])
        return "\n".join(lines)

    def show_plan(self):
        if self.runner:
            return
        self.refresh()
        self.show_text("完整转换计划",self.plan_text())

    def auto_formats(self):
        if self.runner:
            return
        rows=[r for r in self.inputs.rows() if not r.done and r.target.currentData()!=default(r.path)]
        if not rows:
            return self.notice("待处理文件已使用推荐格式，已完成项保持不变。")
        if not dialog(self,"重设待处理项",f"将替换 {len(rows)} 个待处理文件的自选目标，已完成项保留。是否继续？",question=True):
            return
        for row in rows:
            row.blockSignals(True)
            row.set_target(default(row.path))
            row.blockSignals(False)
        self.changed()
        self.notice("已重设待处理项，已完成文件不变。")

    def pick_files(self):
        self.pick(False)

    def pick_dir(self):
        self.pick(True)

    def pick(self,directory):
        if self.runner:
            return
        d=Picker(self,"选择要递归添加的文件夹" if directory else "添加待转换文件",self.last_dir,directory)
        if d.exec():
            self.last_dir=d.current
            self.scan(d.paths)

    def scan(self,paths):
        if not self.runner:
            known={key(r.path) for r in self.inputs.rows()}
            self.run_job("scan",lambda worker:collect(paths,known,worker.cancel.is_set))

    def add_paths(self,paths,errors,dups):
        for path in paths:
            row=Row(path)
            row.changed.connect(self.changed)
            self.inputs.append(row)
        self.total=0
        summary=f"已添加 {len(paths)} 个文件"+(f"，跳过 {dups} 个重复文件" if dups else "")
        self.notice(summary+(f"，{len(errors)} 项无法添加" if errors else ""),bool(errors))
        if errors and not self.exit_requested:
            dialog(self,"部分文件未加入队列",f"有 {len(errors)} 项无法添加。\n\n"+
                   "\n".join(errors[:4])+"\n\n仅接受支持列表中的本地文件。","\n".join(errors))

    def dragEnterEvent(self,event):
        if not self.runner and event.mimeData().hasUrls():
            event.acceptProposedAction()
            self.drop_style(True)

    def drop_style(self,active):
        w=self.inputs.empty
        w.setProperty("active",active)
        w.style().unpolish(w)
        w.style().polish(w)
        w.update()

    def dragLeaveEvent(self,event):
        self.drop_style(False)

    def dropEvent(self,event):
        self.drop_style(False)
        if self.runner:
            return
        urls=event.mimeData().urls()
        paths=[Path(u.toLocalFile()) for u in urls if u.isLocalFile()]
        event.setDropAction(Qt.CopyAction)
        event.accept()
        if len(paths)!=len(urls):
            dialog(self,"无法添加链接","仅接受本地文件和文件夹，已拒绝非本地链接。")
        if paths:
            self.scan(paths)

    def remove_selected(self):
        if not self.runner:
            self.inputs.clear_rows(True)
            self.changed()

    def remove_all(self):
        if not self.runner:
            self.inputs.clear_rows()
            self.total=self.ok=self.failed=0
            self.progress.setValue(0)
            self.counts()
            self.notice("已清空待转换队列，源文件和输出均保留。")
            self.refresh()

    def organize(self):
        if self.runner:
            return
        rows=self.inputs.rows()
        paths=[r.path for r in rows if extension(r.path) in IMAGES|{"pdf"}]
        if not paths:
            return dialog(self,"请先添加材料","请将图片或 PDF 加入左侧队列。")
        self.update_out()
        if self.output_error:
            return dialog(self,"输出目录不可写",self.output_error)
        d=Organize(self,paths)
        if not d.exec():
            return
        chosen=d.selected()
        opt=d.options
        protected={key(r.path) for r in rows}
        self.batch_id+=1
        self.organized_from="、".join(display(p) for p in chosen)
        secret=d.secret.text()
        d.secret.clear()
        self.notice("正在整理，可取消当前任务。")
        self.run_job("organize",lambda w:media_outputs(self.store,chosen,opt,self.out,protected,stop=w.cancel,password=secret))

    def product(self,path,warning="",origin=None):
        source=display(origin) if origin else self.organized_from
        product=Row(path,True,warning)
        product.origin.update_text(f"批次 {self.batch_id} · {source} → {display(path.parent)}")
        product.title.setToolTip(f"批次 {self.batch_id}\n来源：{source}\n输出：{display(path)}")
        product.setToolTip(product.title.toolTip())
        product.locate.connect(self.reveal)
        self.products.append(product)
        self.products.list.scrollToBottom()
        self.right_count.setText(str(self.products.list.count()))

    def start(self):
        if self.runner or not self.inputs.list.count():
            return
        self.update_out()
        self.office=self.store.find_office(self.custom_engine)
        self.lights()
        self.refresh()
        if self.output_error:
            return dialog(self,"输出目录不可写",self.output_error)
        if not self.start_btn.isEnabled():
            return
        rows=self.inputs.rows()
        selectable,invalid=self.plan_rows()
        if not selectable:
            return
        tasks=[r.task() for r in selectable]
        notes=[]
        if invalid:
            notes.append(f"本次跳过 {len(invalid)} 个不可用文件，详情见对应行。")
        if any(t.target=="csv" for t in tasks):
            notes.append("CSV 只保存首张工作表，其他表不会导出。需要其他表请先单独另存。")
        if any(extension(t.src) in PLAIN_AUDIO_EXTS for t in tasks) and not (self.store.root/"engine/ffmpeg/bin/ffprobe.exe").is_file() and getattr(sys,"frozen",False):
            notes.append("缺少 FFprobe，无法复核时长。WAV 将回退到 16 位。")
        if any(t.audio and t.target in ("wav","flac") for t in tasks):
            notes.append("转为 WAV / FLAC 不会恢复有损音质，可能增大文件。")
        if notes and not dialog(self,"请确认本次转换","\n\n".join(notes),question=True):
            return
        try:
            preflight(self.store.tmp,[r.path for r in selectable])
        except (OSError,ValueError) as exc:
            return dialog(self,"转换前检查",readable(exc))
        passwords={}
        for row in selectable:
            if row.task().pdf and "密码" in row.failed:
                secret,ok=QInputDialog.getText(self,"授权打开 PDF",row.path.name+"\n输入打开密码。仅本次使用，输出不加密。",QLineEdit.Password)
                if not ok:
                    return
                passwords[row.task()]=secret
        self.batch_id+=1
        self.task_rows={r.task():r for r in selectable}
        for row in selectable:
            row.done=False
            row.failed=row.notice=""
            row.refresh(True,True)
        self.total=len(selectable)
        self.ok=self.failed=0
        self.progress.setRange(0,self.total)
        self.progress.setValue(0)
        self.counts()
        self.save()
        self.notice("队列顺序执行，可取消正在转换的文件。")
        self.start_btn.setText("正在转换…")
        office=self.office
        tasks=list(self.task_rows)
        protected={key(r.path) for r in rows}
        out=self.out
        overwrite=self.overwrite.isChecked()
        self.run_job("convert",lambda w:batch(tasks,self.store,office,out,overwrite,
                                              w.cancel,w.progress.emit,w.result.emit,protected,passwords))

    def progressing(self,task,msg):
        row=self.task_rows[task]
        row.set_status(msg,BLUE)
        self.msg.update_text(f"{self.ok+self.failed+1} / {self.total}  ·  {task.src.name}")
        if "OCR" in msg:
            self.notice(msg)

    def counts(self):
        self.good.setText(f"成功  {self.ok}")
        self.bad.setText(f"失败  {self.failed}")
        self.progress.setValue(self.ok+self.failed)

    def completed(self,result):
        row=self.task_rows[result.task]
        row.failed=result.error
        row.notice=result.warning
        row.done=bool(result.path)
        if row.done:
            self.ok+=1
            if result.warning and "无 OCR" in result.warning:
                self.notice(result.warning,True)
            self.product(result.path,result.warning,result.task.src)
            for p in result.extra:
                self.product(p,result.warning,result.task.src)
        else:
            self.failed+=1
        row.refresh(True,True)
        self.counts()

    def cancel(self):
        if self.runner:
            self.runner.cancel.set()
            self.cancel_btn.setEnabled(False)
            self.notice("正在停止当前转换。" if self.operation=="convert" else ("正在停止整理…" if self.operation=="organize" else "正在停止扫描…"))

    def open_output(self):
        self.update_out()
        if self.output_error:
            return dialog(self,"无法打开目录",self.output_error)
        self.open(self.out)

    def open_result(self,item):
        self.open(self.products.list.itemWidget(item).path)


    def open(self,path):
        try:
            os.startfile(str(path))
        except OSError:
            dialog(self,"打开失败","文件不存在，或 Windows 未设置相应的默认打开程序。",display(path))

    def reveal(self,path):
        if not path.exists():
            return dialog(self,"文件不存在","文件可能已移动或删除。")
        try:
            subprocess.Popen([str(Path(os.environ["SYSTEMROOT"])/"explorer.exe"),"/select,",display(path)],
                             shell=False,creationflags=subprocess.CREATE_NO_WINDOW)
        except OSError:
            dialog(self,"定位失败","无法打开资源管理器。",display(path))

    def closeEvent(self,event):
        if self.runner:
            event.ignore()
            if self.operation in ("convert","organize"):
                if not dialog(self,"转换尚未结束","立即停止当前任务并退出？已完成的输出将保留。",question=True):
                    return
            self.exit_requested=True
            self.cancel()
            if not self.runner:
                QTimer.singleShot(0,self.close)
            return
        self.save()
        event.accept()


def launch(store):
    app=QApplication([sys.argv[0]])
    app.setApplicationName(TITLE)
    app.setStyle(QStyleFactory.create("Fusion"))
    app.setStyleSheet(STYLE)
    tr=QTranslator()
    if tr.load("qtbase_zh_CN",QLibraryInfo.path(QLibraryInfo.TranslationsPath)):
        app.installTranslator(tr)
    window=Window(store)
    window.show()
    return app.exec()
