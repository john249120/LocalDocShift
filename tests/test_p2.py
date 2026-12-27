"""Synthetic P2 tests. No real credentials, documents, music or network."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from zipfile import ZipFile
import psutil
import pymupdf
from localdocshift.storage import Storage, ROOT, write_json
from localdocshift.process import cancel_event, run_hidden, Cancelled
from localdocshift.preflight import check_document, secure_profile, preflight
from localdocshift.convert import convert, media_outputs, batch
from localdocshift.formats import Task

class P2(unittest.TestCase):
    def setUp(self):
        base=ROOT/".tmp"
        base.mkdir(exist_ok=True)
        self.temp=tempfile.TemporaryDirectory(dir=base)
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.pkg=Storage(ROOT/"dist/LocalDocShift")
        self.store=self.pkg if getattr(sys,"frozen",False) else Storage(self.root)
        self.store.prepare()
        self.out=self.root/"out"
        self.out.mkdir()

    def task(self,path,target,**kw):
        return convert(Task(path,target),self.store,self.pkg.bundled,self.out,**kw)

    def test_pdf_password(self):
        f=self.root/"password.pdf"
        pw="Synthetic-Only-45"
        with pymupdf.open() as doc:
            doc.new_page().insert_text((50,50),"PdfOutput")
            doc.save(f,encryption=pymupdf.PDF_ENCRYPT_AES_256,user_pw=pw,owner_pw="only-test")
        for wrong in (None,"bad"):
            with self.assertRaisesRegex(RuntimeError,"密码"):
                self.task(f,"txt",password=wrong)
        self.assertIn("PdfOutput",self.task(f,"txt",password=pw).path.read_text(encoding="utf-8-sig"))
        self.assertTrue(self.task(f,"docx",password=pw).path.is_file())
        self.assertTrue(self.task(f,"png",password=pw).path.is_file())
        self.assertTrue(media_outputs(self.store,[f],{"mode":"extract"},self.out,set(),password=pw)[0].exists())
        for p in self.root.rglob("*"):
            if p.is_file() and p!=f:
                self.assertNotIn(pw.encode(),p.read_bytes())

    def test_wav(self):
        tools=self.pkg.root/"engine/ffmpeg/bin"
        f=self.root/"test.flac"
        subprocess.run([str(tools/"ffmpeg.exe"),"-v","error","-f","lavfi","-i","sine=duration=1:sample_rate=48000","-sample_fmt","s32",str(f)],check=True,creationflags=subprocess.CREATE_NO_WINDOW)
        def probe(path):
            data=subprocess.check_output([str(tools/"ffprobe.exe"),"-v","error","-show_entries","stream=codec_name,sample_rate,bits_per_raw_sample","-of","json",str(path)],creationflags=subprocess.CREATE_NO_WINDOW)
            return json.loads(data)["streams"][0]
        self.assertEqual(probe(f)["bits_per_raw_sample"],"24")
        info=probe(self.task(f,"wav").path)
        self.assertEqual((info["codec_name"],info["sample_rate"]),("pcm_s24le","48000"))
        if self.store!=self.pkg:
            write_json(self.store.settings,{"preserve_wav":False})
            self.assertEqual(probe(self.task(f,"wav").path)["codec_name"],"pcm_s16le")

    def test_no_probe(self):
        if self.store==self.pkg:
            return
        import shutil
        base=self.root/"engine/ffmpeg/bin"
        base.mkdir(parents=True)
        exe=base/"ffmpeg.exe"
        shutil.copyfile(self.pkg.root/"engine/ffmpeg/bin/ffmpeg.exe",exe)
        src=self.root/"tone.wav"
        subprocess.run([str(exe),"-v","error","-f","lavfi","-i","sine=duration=1",str(src)],creationflags=subprocess.CREATE_NO_WINDOW,check=True)
        result=self.task(src,"mp3")
        self.assertIn("FFprobe",result.warning)
        self.assertTrue(result.path.is_file())

    def test_document_guard(self):
        src=self.root/"test.html"
        for html in ['<img src="relative.png">','<link href="test.css">','<script></script>','<style>body{background:url(image)}</style>']:
            src.write_text(html)
            with self.assertRaises(ValueError):
                check_document(src)
        src.write_text("<html><body>text</body></html>")
        check_document(src)
        doc=self.root/"sample.docx"
        with ZipFile(doc,"w") as z:
            z.writestr("word/vbaProject.bin",b"synthetic")
        with self.assertRaisesRegex(ValueError,"宏"):
            check_document(doc)
        with ZipFile(doc,"w") as z:
            z.writestr("word/doc.rels",'<Relationships><Relationship TargetMode="External" Type="image"/></Relationships>')
        with self.assertRaisesRegex(ValueError,"外部"):
            check_document(doc)
        profile=secure_profile(self.root)
        self.assertIn("DisableMacrosExecution",(profile/"user/registrymodifications.xcu").read_text())
        with patch("localdocshift.preflight.shutil.disk_usage") as du:
            du.return_value.free=100
            with self.assertRaisesRegex(ValueError,"空间不足"):
                self.task(src,"pdf")
            self.assertFalse(list(self.out.iterdir()))
        with patch("localdocshift.storage.FROZEN",True),patch("localdocshift.storage.DEVELOPMENT",self.pkg.bundled):
            self.assertIsNone(Storage(self.out).find_office())

    def test_stop_and_handles(self):
        host=psutil.Process()
        exe=Path(sys.base_prefix)/"python.exe"
        event=threading.Event()
        mark=self.root/"child"
        token=cancel_event.set(event)
        timer=threading.Timer(1,event.set)
        timer.start()
        try:
            t=time.monotonic()
            with self.assertRaises(Cancelled):
                run_hidden([str(exe),"-B","-c","import time,os;open('child','w').write(str(os.getpid()));time.sleep(30)"],self.root,40)
            self.assertLess(time.monotonic()-t,6)
            self.assertFalse(psutil.pid_exists(int(mark.read_text())))
        finally:
            timer.cancel()
            cancel_event.reset(token)
        before=host.num_handles()
        for _ in range(50):
            self.assertEqual(run_hidden([str(exe),"-B","-S","-c","pass"],self.root,20),0)
        after=host.num_handles()
        print("handles before/after",before,after,flush=True)
        self.assertLessEqual(after,before+3)

    def test_ui(self):
        from localdocshift.ui import Window,Preferences,QApplication
        app=QApplication.instance() or QApplication([])
        with patch.object(Window,"probe"):
            w=Window(self.store)
        w.pdf_ok=True
        w.show()
        w.resize(680,440)
        app.processEvents()
        self.assertGreater(w.viewport_area.horizontalScrollBar().maximum(),0)
        self.assertGreater(w.viewport_area.verticalScrollBar().maximum(),0)
        prefs=Preferences(w)
        self.assertTrue(prefs.wav.isChecked())
        self.assertLessEqual(w.width(),680)
        self.assertLessEqual(w.height(),440)
        paths=[self.root/"a.txt",self.root/"b.txt"]
        for f in paths:
            f.write_text("test")
        w.add_paths(paths,[],0)
        a,b=w.inputs.rows()
        a.set_target("docx")
        a.done=True
        b.set_target("docx")
        with patch("localdocshift.ui.dialog",return_value=False):
            w.auto_formats()
        self.assertEqual(b.task().target,"docx")
        with patch("localdocshift.ui.dialog",return_value=True):
            w.auto_formats()
        self.assertTrue(a.done)
        self.assertEqual(a.task().target,"docx")
        self.assertEqual(b.task().target,"pdf")
        w.batch_id=4
        w.product(paths[0],origin=paths[1])
        self.assertIn("批次 4",w.products.rows()[0].origin.full)
        self.assertIn("b.txt",w.products.rows()[0].origin.full)
        w.close()
