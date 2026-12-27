"""Check the distributed engine in isolation, without using development fallback."""
import os
import time
from pathlib import Path
import unittest
from fixtures import ROOT, SAMPLES, standard
from localdocshift.storage import Storage, version_of
from localdocshift.formats import Task
from localdocshift.convert import convert


@unittest.skipUnless(os.environ.get('LDS_PACKAGE'),"set LDS_PACKAGE to the release folder")
class PortableEngine(unittest.TestCase):
    def test_bundled_office(self):
        bundle=Storage(Path(os.environ["LDS_PACKAGE"]).resolve())
        self.assertTrue(bundle.bundled.is_file())
        self.assertEqual(bundle.find_office(),bundle.bundled)
        self.assertEqual(version_of(bundle.bundled),"26.8.4.1")
        test=Storage(ROOT/".tmp"/("bundle-check-"+str(time.time_ns())))
        test.prepare()
        import pymupdf
        from docx import Document
        src=SAMPLES/"中文 样本🧀.docx"
        if not src.is_file():
            standard()
        out=test.output()
        r=convert(Task(src,'pdf'),test,bundle.bundled,out)
        with pymupdf.open(r.path) as pdf:
            self.assertIn("LocalDocShift",pdf[0].get_text())
        self.assertFalse((test.profile/'user').exists())
        self.assertEqual(list(test.tmp.iterdir()),[])
        print("Bundled LibreOffice passed:",bundle.bundled)
        self.assertEqual(r.path.parent, out)
