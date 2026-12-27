"""P3 matrix, Qt interactions and an offline HTML conversion."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QPlainTextEdit
from localdocshift.formats import Task, legal_targets, FORMATS
from localdocshift.convert import convert
from localdocshift.storage import ROOT,Storage,display
from localdocshift.ui import Window,STYLE

class P3(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])
        cls.app.setStyleSheet(STYLE)

    def setUp(self):
        folder=ROOT/".tmp"
        folder.mkdir(exist_ok=True)
        tmp=tempfile.TemporaryDirectory(dir=folder)
        self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name)
        self.store=Storage(self.base)
        self.store.prepare()
        self.office=Storage(ROOT/"dist/LocalDocShift").bundled
        with patch.object(Window,"probe"):
            self.w=Window(self.store)
        self.addCleanup(self.w.close)
        self.w.pdf_ok=True
        self.w.office=self.office
        self.w.resize(980,620)
        self.w.show()
        self.w.refresh()
        self.app.processEvents()

    def add(self,names):
        files=[self.base/name for name in names]
        for f in files:
            f.write_text("<html><body>P3 HTML test</body></html>",encoding="utf8")
        self.w.add_paths(files,[],0)
        self.w.refresh()
        self.app.processEvents()
        return self.w.inputs.rows()

    def test_alias_and_html(self):
        row=self.add(["网页.HTM"])[0]
        self.assertNotIn("html",legal_targets(row.path))
        self.assertIn("相同",Task(row.path,"html").error())
        self.assertEqual(row.target.findData("html"),-1)
        self.assertIn("html",legal_targets(self.base/"text.docx"))
        result=convert(Task(row.path,"pdf"),self.store,self.office,self.store.output())
        import pymupdf
        with pymupdf.open(result.path) as doc:
            self.assertIn("P3 HTML test",doc[0].get_text())

    def test_selection_and_width(self):
        rows=self.add(["网页.htm","图片.jpeg","样例.pdf"])
        w=self.w
        for i in range(2):
            w.inputs.list.item(i).setSelected(True)
        text=w.support_text().split("格式范围")[0]
        self.assertIn("已选 2 个文件",text)
        self.assertNotIn("HTML",text)
        self.assertNotIn("JPG",text)
        self.assertNotIn("样例.pdf",text)
        w.pdf_ok=False
        w.refresh()
        self.assertNotIn("可选 PDF",w.support_text().split("格式范围")[0].split("图片.jpeg")[1])
        combo=rows[0].target
        old=combo.width()
        name="LONG-FORMAT"
        combo.addItem(name,"dummy")
        self.app.processEvents()
        self.assertGreater(combo.width(),old)
        self.assertGreaterEqual(combo.width(),combo.fontMetrics().horizontalAdvance(name)+38)

    def test_full_plan(self):
        w=self.w
        self.assertFalse(w.plan_button.isEnabled())
        rows=self.add([f"样本 {i:02d}.txt" for i in range(33)]+["缺失.pdf"])
        for i,r in enumerate(rows[:-1]):
            r.set_target(legal_targets(r.path)[i%len(legal_targets(r.path))])
        rows[0].done=True
        rows[1].failed="上次未成功"
        rows[-1].path.unlink()
        w.refresh()
        self.app.processEvents()
        self.assertTrue(w.plan_button.isVisible())
        captured=[]
        def inspect():
            modal=self.app.activeModalWidget()
            if modal:
                view=modal.findChild(QPlainTextEdit)
                if view:
                    captured.append((view.toPlainText(),view.isReadOnly(),view.verticalScrollBar().maximum()))
                modal.reject()
        QTimer.singleShot(40,inspect)
        w.plan_button.click()
        text,readonly,maximum=captured[0]
        self.assertTrue(readonly)
        self.assertGreater(maximum,0)
        self.assertNotIn("样本 00",text)
        self.assertIn("跳过 1 项",text)
        self.assertIn("缺失.pdf",text)
        self.assertIn("找不到源文件",text)
        self.assertIn(display(w.out),text)
        ready,skip=w.plan_rows()
        self.assertEqual(len(ready),32)
        self.assertEqual(len(skip),1)
        for row in ready:
            self.assertIn(display(row.path),text)
        for row in rows:
            row.done=True
        w.refresh()
        self.assertIn("再次转换",w.plan_text())
        w.remove_all()
        self.assertFalse(w.plan_button.isEnabled())
