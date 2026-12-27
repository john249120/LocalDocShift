"""Real engine integration tests. All generated documents stay under .tmp on D:."""
import hashlib
import os
from pathlib import Path
import sys
from threading import Event
import time
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from fixtures import standard, SAMPLES, ROOT, TEXT
from localdocshift.storage import Storage, write_json, extended, display
from localdocshift.formats import Task, default, collect, key, FORMATS, TARGETS, extension, legal_targets
from localdocshift.convert import batch, convert, probe_pdf, run_hidden


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def check_text(case, p):
    import pymupdf
    if p.suffix.lower() == '.pdf':
        with pymupdf.open(p) as doc:
            case.assertIn('LocalDocShift', ''.join(pg.get_text() for pg in doc), p)
    elif p.suffix == '.txt':
        case.assertIn(TEXT, p.read_text(encoding="utf-8-sig"))
    else:
        with ZipFile(p) as z:
            case.assertTrue(any(b'LocalDocShift' in z.read(n) for n in z.namelist() if n.endswith('.xml')), p)


class Integrations(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.store = Storage(ROOT/".tmp"/f"run-{time.time_ns()}")
        cls.store.prepare()
        cls.out = cls.store.output()
        cls.office = cls.store.find_office()
        assert cls.office, 'LibreOffice missing'
        standard()
        cls.doc = SAMPLES/"中文 样本🧀.docx"
        cls.pdf = SAMPLES/"手册 04.pdf"
        cls.orig = {p:digest(p) for p in SAMPLES.rglob("*") if p.is_file()}

    @classmethod
    def tearDownClass(cls):
        for p, sig in cls.orig.items():
            assert digest(p) == sig, p
        assert not any(cls.store.tmp.iterdir()), "temporary files left"
        for log in (cls.store.data/'logs').glob('*'):
            info = log.read_text(encoding="utf8")
            assert TEXT not in info and 'DeepSeek' not in info, "log content"

    def run_batch(self, tasks, **kw):
        return batch(tasks, self.store, self.office, self.out, False, Event(), **kw)

    def test_01_probe(self):
        self.assertEqual(probe_pdf(self.store)["version"],"0.5.13")

    def test_02_mixed(self):
        tasks = [Task(p,default(p)) for p in
                 (self.doc, SAMPLES/"发布会 03.pptx", SAMPLES/"清单 02.XLSX", self.pdf)]
        tasks.append(Task(self.pdf,"txt"))
        for r in self.run_batch(tasks):
            with self.subTest(src=r.task.src.name, dst=r.task.target):
                self.assertFalse(r.error, r.error)
                check_text(self, r.path)

    @unittest.skipUnless((SAMPLES / 'wps').exists(), '需先用 WPS 生成真实样本')
    def test_03_wps(self):
        tasks = []
        for src, ext in [('wps','docx'), ('et','xlsx'), ('dps','pptx')]:
            p = SAMPLES/'wps'/f'原生 {src}.{src}'
            tasks.extend([Task(p,'pdf'),Task(p,ext)])
        for r in self.run_batch(tasks):
            with self.subTest(src=r.task.src.name, dst=r.task.target):
                self.assertFalse(r.error, r.error)
                check_text(self, r.path)

    def test_04_password_corrupt_scan_continue(self):
        tasks = [Task(SAMPLES/n,'docx') for n in ('加密.pdf','损坏.pdf','图片.pdf')]
        tasks.append(Task(self.pdf,'txt'))
        a,b,c,d = self.run_batch(tasks)
        self.assertIn("密码", a.error)
        self.assertTrue(b.error)
        self.assertIn("无 OCR", c.warning)
        self.assertTrue(c.path)
        check_text(self, d.path)

    def test_05_cancel_after_current(self):
        event = Event()
        results = batch([Task(self.pdf,'txt'),Task(self.doc,'pdf')], self.store,
                        self.office, self.out, False, event, started=lambda *_:event.set())
        self.assertEqual(len(results),1)
        check_text(self, results[0].path)

    def test_06_collision_and_source_guard(self):
        out = self.store.output(str(self.store.root/'collisions'))
        task = Task(self.pdf, 'txt')
        before = out / (self.pdf.stem+'.txt')
        before.write_bytes(b'keep')
        call = lambda **kwargs: convert(task,self.store,self.office,out,**kwargs)
        for idx in [2,3]:
            self.assertEqual(call().path.name,f"{self.pdf.stem} ({idx}).txt")
        self.assertEqual(before.read_bytes(),b'keep')
        r = call(overwrite=True,protected={key(before)})
        self.assertNotEqual(r.path,before)
        self.assertEqual(before.read_bytes(),b'keep')
        self.assertEqual(call(overwrite=True).path,before)
        check_text(self,before)

    def test_07_unsupported(self):
        self.assertEqual(len(FORMATS), 76)
        for ext,dst in [('docx','docx'), ('xlsx','docx'),('pdf','pptx'),('docm','pdf'),
                        ('txt','exe'),('pptx','xls'),('ods','ods')]:
            self.assertTrue(Task(Path("x."+ext),dst).error())
        self.assertTrue(Task(self.doc,'pdf').error(False,True))
        self.assertTrue(Task(self.pdf,'txt').error(True,False))
        found, errors, dups = collect([SAMPLES, self.doc, self.pdf])
        self.assertIn(self.doc,found)
        self.assertIn(self.pdf,found)
        self.assertEqual(dups,2)
        self.assertTrue(any('docm' in e for e in errors))
        with self.assertRaises(ValueError):
            self.store.output(r'C:\not-allowed')

    def test_08_long_path(self):
        deep = extended(self.store.root / ('长目录'*40) / ('路径'*65))
        deep.mkdir(parents=True)
        src = deep / "中文 and emoji 🧀.DOCX"
        src.write_bytes(self.doc.read_bytes())
        found,errors,_=collect([display(src),deep.parent.parent / ('长目录'*40)])
        self.assertFalse(errors, errors)
        self.assertEqual(found,[src])
        r = convert(Task(found[0],'pdf'),self.store,self.office,self.store.output(display(deep)))
        self.assertGreater(len(str(r.path)),260)
        import pymupdf
        with pymupdf.open(stream=r.path.read_bytes(),filetype="pdf") as doc:
            self.assertIn(TEXT, doc[0].get_text())
        self.assertEqual(digest(src), digest(self.doc))

    def test_09_timeout_resume(self):
        with self.assertRaises(TimeoutError):
            run_hidden([sys.executable,'-B','-c','import time; time.sleep(15)'],self.store.tmp,1)
        with patch("localdocshift.convert.OFFICE_TIMEOUT",0):
            a,b=self.run_batch([Task(self.doc,'pdf'),Task(self.pdf,'txt')])
        self.assertIn("秒",a.error)
        check_text(self,b.path)

    def test_10_settings(self):
        write_json(self.store.settings, {"overwrite":True, "output":""})
        self.assertTrue(self.store.load()['overwrite'])
        self.assertEqual(self.store.output(),self.store.root/"output")
        self.assertEqual(self.store.find_office("bad"),self.office)

    @unittest.skipUnless(os.environ.get("LDS_MATRIX"), "扩展矩阵测试")
    def test_11_all_exports(self):
        for p in (self.doc,SAMPLES/"清单 02.XLSX",SAMPLES/"发布会 03.pptx"):
            for target in FORMATS[extension(p)]:
                if target in ("pdf",extension(p)):
                    continue
                with self.subTest(target=target):
                    r=convert(Task(p,target),self.store,self.office,self.out)
                    self.assertGreater(r.path.stat().st_size,0)

    def test_12_legal_targets(self):
        self.assertTrue(set(TARGETS) <= set(FORMATS))
        for ext, targets in FORMATS.items():
            allowed = legal_targets(Path("x." + ext))
            self.assertNotIn(ext, allowed)
            self.assertEqual(set(allowed), set(targets) - {{"jpeg":"jpg","tif":"tiff","htm":"html"}.get(ext,ext)})
            self.assertIn(default(Path("x." + ext)), allowed)
