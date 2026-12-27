"""P0 regressions: synthetic CSV and mocked HTTPS only."""
import csv
import io
import ssl
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch, MagicMock

from openpyxl import load_workbook
from localdocshift.audio_engine import qqmusic_decrypt as core
from localdocshift.convert import convert
from localdocshift.formats import Task
from localdocshift.storage import Storage, ROOT


class TrustTests(unittest.TestCase):
    def test_certificate_errors_are_terminal(self):
        failure = ssl.SSLCertVerificationError("synthetic")
        for exc in (failure, urllib.error.URLError(failure)):
            with self.subTest(kind=type(exc)), \
                    patch.object(core.urllib.request, "build_opener") as build, \
                    patch.object(core.time, "sleep") as sleep:
                build.return_value.open.side_effect = exc
                with self.assertRaisesRegex(core.CertificateError, "证书验证失败"):
                    core._http_post_json("https://example.invalid/", {})
                build.assert_called_once()
                build.return_value.open.assert_called_once()
                sleep.assert_not_called()
                ctx = build.call_args.args[1]._context
                self.assertTrue(ctx.check_hostname)
                self.assertEqual(ctx.verify_mode, ssl.CERT_REQUIRED)

    def test_verified_response(self):
        with patch.object(core.urllib.request, "build_opener") as build:
            response = MagicMock()
            response.read.return_value = b'{"ok":true}'
            build.return_value.open.return_value.__enter__.return_value = response
            self.assertEqual(core._http_post_json("https://example.invalid/", {}), {"ok": True})


class CSVTests(unittest.TestCase):
    def test_import(self):
        root = ROOT / ".tmp"
        root.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=root) as folder:
            store = Storage(Path(folder))
            store.prepare()
            office = Storage(ROOT / "dist/LocalDocShift").bundled
            self.assertTrue(office.is_file())
            src = store.root / "中文 编号.CSV"
            for encoding in ("gbk", "utf-8", "utf-8-sig", "gb18030"):
                with self.subTest(encoding=encoding):
                    fields = ["张三", "000007", "123456789012345678", "00123", "=1+2",
                              'a,"b"', "2026-01-02", "  空格  ", "第一行\n第二行", "1.20"]
                    if encoding == "gb18030":
                        fields.append("😀")
                    stream = io.StringIO(newline="")
                    writer = csv.writer(stream)
                    writer.writerow(["字段"+str(n) for n in range(len(fields))])
                    writer.writerow(fields)
                    raw = stream.getvalue().encode(encoding)
                    src.write_bytes(raw)
                    result = convert(Task(src, "xlsx"), store, office, store.output())
                    self.assertEqual(src.read_bytes(), raw)
                    self.assertIn("文本", result.warning)
                    book = load_workbook(result.path)
                    self.assertEqual(list(book.active.values)[1], tuple(fields))
                    self.assertTrue(all(c.data_type == "s" for c in book.active[2]))
                    book.close()
            for raw in (b"\xff\xff", b"\xef\xbb\xbf\xff", b'a,"bad', b"x\x00y"):
                src.write_bytes(raw)
                with self.assertRaises(ValueError):
                    convert(Task(src, "xlsx"), store, office, store.output())
            self.assertEqual(list(store.tmp.iterdir()), [])
            self.assertEqual(len(list(store.output().iterdir())), 4)
