"""Synthetic P1 cases, also run against the staged package."""
import json
import tempfile
import unittest
from pathlib import Path
from threading import Event
from unittest.mock import patch
import pymupdf as fitz
from PIL import Image
from localdocshift.convert import convert, media_outputs, record, Result, batch
from localdocshift.formats import Task, legal_targets, default
from localdocshift.storage import ROOT, Storage, write_json


class P1(unittest.TestCase):
    def setUp(self):
        import sys
        self.pkg=Storage(ROOT/"dist/LocalDocShift" if getattr(sys,"frozen",False) else ROOT/".tmp/p1")
        self.pkg.prepare()
        self.tmp=tempfile.TemporaryDirectory(dir=self.pkg.tmp,prefix="case-")
        self.addCleanup(self.tmp.cleanup)
        self.base=Path(self.tmp.name)
        self.out=self.base/"out"
        self.out.mkdir()
        self.img=self.base/"透明.png"
        Image.new("RGBA",(180,90),(255,0,0,0)).save(self.img)
        self.pdf=self.base/"混合.pdf"
        with fitz.open() as doc:
            doc.new_page().insert_text((40,50),"text")
            page=doc.new_page()
            page.insert_image(page.rect,filename=str(self.img))
            doc.save(self.pdf)

    def run_task(self,src,dst):
        return convert(Task(src,dst),self.pkg,Storage(ROOT/"dist/LocalDocShift").bundled,self.out)

    def media(self,mode,*paths,**kwargs):
        return media_outputs(self.pkg,paths,dict(mode=mode,**kwargs),self.out,set())

    def test_pages(self):
        result=self.run_task(self.pdf,"txt")
        self.assertIn("第 2 页",result.warning)
        self.assertIn("text",result.path.read_text(encoding="utf-8-sig"))
        out=self.run_task(self.pdf,"png")
        self.assertEqual(len(out.extra),1)
        for path in (out.path,*out.extra):
            with Image.open(path) as im:
                im.load()
                self.assertEqual(im.format,"PNG")
        self.assertEqual(len(self.media("jpg",self.pdf,pages="2")),1)
        self.assertEqual(len(self.media("split",self.pdf)),2)
        with fitz.open(self.media("extract",self.pdf,pages="2,1")[0]) as doc:
            self.assertFalse(doc[0].get_text().strip())
            self.assertIn("text",doc[1].get_text())
        with self.assertRaises(ValueError):
            self.media("split",self.pdf,pages="3")
        with fitz.open(self.media("merge",self.img,self.pdf,self.img)[0]) as doc:
            self.assertEqual(len(doc),4)
            self.assertIn("text",doc[1].get_text())
        big=self.base/"big.pdf"
        with fitz.open() as doc:
            pg=doc.new_page()
            pix=fitz.Pixmap(fitz.csRGB,fitz.IRect(0,0,800,600),False)
            pix.clear_with(230)
            pg.insert_image(pg.rect,pixmap=pix)
            doc.save(big)
        smaller=self.media("compress",big)[0]
        self.assertLess(smaller.stat().st_size,big.stat().st_size)

    def test_images(self):
        for fmt in ("jpg","webp","bmp","tiff"):
            with self.subTest(fmt=fmt):
                path=self.run_task(self.img,fmt).path
                with Image.open(path) as im:
                    self.assertEqual(im.size,(180,90))
                self.assertTrue(self.run_task(path,"png").path.exists())
        with Image.open(self.media("jpg",self.img,edge=60,kb=10,background="black")[0]) as im:
            self.assertEqual(im.size,(60,30))
            self.assertLess(max(im.getpixel((0,0))),5)
        self.assertNotIn("jpg",legal_targets(Path("x.jpeg")))
        self.assertNotIn("tiff",legal_targets(Path("x.tif")))
        with fitz.open(self.run_task(self.img,"pdf").path) as doc:
            self.assertEqual(len(doc),1)

    def test_guard_and_log(self):
        bad=self.base/"private_marker.docx"
        bad.write_bytes(b"not a docx")
        with self.assertRaisesRegex(RuntimeError,"文档包不完整"):
            self.run_task(bad,"pdf")
        store=Storage(self.base)
        store.prepare()
        record(store,Result(Task(bad,"pdf"),error="private_marker",warning="private_marker"))
        log=next((store.data/"logs").glob("*.jsonl"))
        data=log.read_bytes()
        self.assertNotIn(b"private_marker",data)
        write_json(store.settings,{"log_enabled":False})
        record(store,Result(Task(bad,"pdf")))
        self.assertEqual(log.read_bytes(),data)
        for name in ["job-owned","job-unknown"]:
            (store.tmp/name).mkdir()
        (store.tmp/"job-owned/.lds-job").touch()
        store.recover_jobs()
        self.assertFalse((store.tmp/"job-owned").exists())
        self.assertTrue((store.tmp/"job-unknown").exists())
        self.assertEqual(default(Path("test.mp3")),"wav")

    def test_ui(self):
        from localdocshift.ui import Window,Organize,QApplication
        from PySide6.QtCore import QTimer
        app=QApplication.instance() or QApplication([])
        with patch.object(Window,"probe"):
            w=Window(self.pkg)
        w.office=None
        w.pdf_ok=False
        wav=self.base/"tone.wav"
        wav.touch()
        w.add_paths([wav,self.pdf,self.img],[],0)
        w.refresh()
        rows=w.inputs.rows()
        self.assertTrue(w.start_btn.isEnabled())
        self.assertTrue(rows[1].invalid)
        rows[2].set_target("jpg")
        self.assertFalse(rows[2].invalid)
        d=Organize(w,[self.img,self.pdf])
        self.assertEqual(d.selected(),[self.img,self.pdf])
        d.accept()
        self.assertEqual(d.options["mode"],"merge")
        self.assertIn("进程内存",w.support_text())
        for ext,dst,word in [("xlsx","csv","首张"),("mp3","wav","音质")]:
            w.remove_all()
            f=self.base/("mock."+ext)
            f.touch()
            w.add_paths([f],[],0)
            w.inputs.rows()[0].set_target(dst)
            with patch("localdocshift.ui.dialog",return_value=False) as question,patch.object(w,"run_job") as run:
                w.start()
                self.assertIn(word,question.call_args.args[2])
                run.assert_not_called()
        for ext,dst in [("mgg","mp3"),("kgg","mp3")]:
            w.remove_all()
            f=self.base/("mock."+ext)
            f.touch()
            w.add_paths([f],[],0)
            w.inputs.rows()[0].set_target(dst)
            with patch("localdocshift.ui.dialog") as question,patch.object(w,"run_job") as run:
                w.start()
                question.assert_not_called()
                run.assert_called_once()
        w.cfg["disable_special"]=True
        w.remove_all()
        w.add_paths([self.base/"mock.mgg"],[],0)
        w.refresh()
        self.assertFalse(w.start_btn.isEnabled())
        w.cfg["disable_special"]=False
        w.close()
