"""Headless Qt interaction test with real conversion and simulated drops."""
import os
import time
import unittest
from pathlib import Path
from unittest.mock import patch
import sys

os.environ['QT_QPA_PLATFORM']='offscreen'
from fixtures import SAMPLES, ROOT, standard
from localdocshift.storage import Storage
store = Storage(ROOT / ".tmp" / f"gui-{time.time_ns()}")
store.prepare()

from PySide6.QtCore import QMimeData,QPoint,QPointF,Qt,QUrl
from PySide6.QtGui import QDropEvent,QDragEnterEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from localdocshift.ui import Window,Preferences,Picker,STYLE
from localdocshift.art import logo
app=QApplication([])
from PySide6.QtGui import QFontDatabase
for face in ("msyh.ttc","msyhbd.ttc","segoeui.ttf","segoeuib.ttf","seguiemj.ttf"):
    QFontDatabase.addApplicationFont(str(Path(os.environ["SYSTEMROOT"])/"Fonts"/face))
app.setStyle("Fusion")
app.setStyleSheet(STYLE)


class WindowTests(unittest.TestCase):
    def wait_for_idle(self):
        end=time.monotonic()+130
        while self.w.runner and time.monotonic()<end:
            app.processEvents()
            time.sleep(0.03)
        self.assertIsNone(self.w.runner, "runner timed out")
        QTest.qWait(120)

    def shot(self, name):
        QTest.qWait(100)
        self.w.grab().save(str(ROOT/".tmp"/(name+".png")))

    def test_conversion_ui(self):
        if not (SAMPLES/"中文 样本🧀.docx").is_file():
            standard()
        w=self.w=Window(store)
        w.show()
        self.wait_for_idle()
        self.assertTrue(w.pdf_ok,w.pdf_desc)
        self.assertTrue(w.office)
        self.assertFalse(w.start_btn.isEnabled())
        w.resize(1180,760)
        self.shot('empty')
        w.resize(980,620)
        self.shot('small')
        self.assertEqual((w.width(),w.height()),(980,620))
        d=Picker(w,"选择待转换文件",SAMPLES)
        d.show()
        QTest.qWait(280)
        d.address.setText(str(SAMPLES/"手册 04.pdf"))
        d.go()
        self.assertEqual(d.paths,[SAMPLES/"手册 04.pdf"])
        p=Preferences(w)
        p.show()
        QTest.qWait(100)
        p.close()
        data=QMimeData()
        data.setUrls([QUrl.fromLocalFile(str(SAMPLES/x)) for x in
                      ("中文 样本🧀.docx","手册 04.pdf","损坏.pdf","手册 04.pdf")])
        start=QDragEnterEvent(QPoint(80,150),Qt.CopyAction,data,Qt.LeftButton,Qt.NoModifier)
        QApplication.sendEvent(w,start)
        self.assertTrue(start.isAccepted())
        drop=QDropEvent(QPointF(80,150),Qt.CopyAction,data,Qt.LeftButton,Qt.NoModifier)
        QApplication.sendEvent(w,drop)
        self.assertTrue(drop.isAccepted())
        self.wait_for_idle()
        self.assertEqual(w.inputs.list.count(),3)
        self.assertTrue(w.start_btn.isEnabled())
        rows=w.inputs.rows()
        self.assertEqual(rows[0].target.currentData(),"pdf")
        self.assertEqual(rows[1].target.currentData(),"docx")
        self.assertEqual(rows[0].target_caption.text(),"转为")
        self.assertIn("目标格式",rows[0].target.toolTip())
        self.assertEqual(rows[0].target.findData("docx"),-1)
        self.assertEqual(rows[1].target.findData("pdf"),-1)
        rows[0].set_target("txt")
        self.assertEqual(rows[0].target.currentData(),"txt")
        with patch("localdocshift.ui.dialog",return_value=True):
            w.auto_format.click()
        rows[0].set_target("pdf")
        self.assertTrue(w.start_btn.isEnabled())
        self.shot("auto")
        w.start_btn.click()
        self.assertFalse(w.clear.isEnabled())
        self.assertFalse(w.add.isEnabled())
        self.assertFalse(rows[0].target.isEnabled())
        self.assertFalse(w.preferences.isEnabled())
        self.wait_for_idle()
        w.resize(1180,760)
        self.shot("results")
        self.assertEqual((w.ok,w.failed),(2,1))
        self.assertEqual(w.products.list.count(),2)
        self.assertTrue(rows[2].failed)
        self.assertEqual(w.start_btn.text(),"重试失败文件")
        w.inputs.list.item(2).setSelected(True)
        w.remove.click()
        self.assertEqual(w.inputs.list.count(),2)
        w.start_btn.click()
        with patch("localdocshift.ui.dialog",return_value=False):
            self.assertFalse(w.close())
        w.cancel_btn.click()
        self.wait_for_idle()
        self.assertLessEqual(w.ok,1)
        w.overwrite.setChecked(True)
        w.close()
        self.assertTrue(store.load()["overwrite"])
        self.assertEqual(store.load()["output"],"")
        self.assertTrue(store.profile.exists())
        self.assertTrue((store.root/"output"/"中文 样本🧀.pdf").is_file())
