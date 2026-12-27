import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from localdocshift import vc_consent as vc

PROJECT = Path(__file__).resolve().parents[1]


class RuntimeConsent(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(patch.object(vc, "protect", lambda raw: raw))
        self.enterContext(patch.object(vc, "unprotect", lambda raw: raw))
        self.root = Path(tmp.name)
        self.assertEqual(vc.local_receipt(self.root), self.root / "data/consent/runtime.bin")
        self.path = self.root / vc.RELATIVE
        self.path.parent.mkdir(parents=True)
        self.path.write_bytes((PROJECT / "licenses/VC-RUNTIME.txt").read_bytes())
        self.receipt = self.root / "example" / "receipt.json"

    def test_pins(self):
        self.assertEqual(hashlib.sha256(self.path.read_bytes()).hexdigest(), vc.DIGEST)
        script = (PROJECT / "scripts/install-release.ps1").read_text(encoding="utf-8-sig")
        self.assertIn(vc.DIGEST, script)
        self.assertLess(script.index("$answer ="), script.index("::ExtractToDirectory"))

    def test_refusal(self):
        for result in (False, None, 1):
            self.assertFalse(vc.confirm(self.root, self.receipt, Mock(return_value=result)))
            self.assertFalse(self.receipt.exists())

    def test_dialog(self):
        with patch.object(vc.ctypes, "windll", create=True) as api:
            for result in (0, 2, 7, 6):
                dialog = api.user32.MessageBoxW
                dialog.return_value = result
                self.assertEqual(vc.prompt("test"), result == 6)
                self.assertEqual(dialog.call_args.args[-1], 0x143)

    def test_worker(self):
        self.assertFalse(vc.confirm(self.root, self.receipt, self.fail, True))
        self.assertFalse(self.receipt.exists())

    def test_accept_and_change(self):
        self.assertTrue(vc.confirm(self.root, self.receipt, lambda text: text == self.path.read_text(encoding="utf8")))
        data = json.loads(self.receipt.read_bytes())
        self.assertEqual(set(data), {"revision", "sha256", "accepted_utc"})
        for worker in (False, True):
            self.assertTrue(vc.confirm(self.root, self.receipt, self.fail, worker))
        self.assertFalse(vc.confirm(self.root, self.root / "other", self.fail, True))
        for value in ("{", "null", json.dumps(dict(data, revision="old")),
                      json.dumps(dict(data, sha256="old"))):
            self.receipt.write_text(value)
            self.assertFalse(vc.confirm(self.root, self.receipt, self.fail, True))

    def test_tamper(self):
        self.path.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            vc.confirm(self.root, self.receipt, self.fail)
        self.path.unlink()
        with self.assertRaises(FileNotFoundError):
            vc.confirm(self.root, self.receipt, self.fail)
