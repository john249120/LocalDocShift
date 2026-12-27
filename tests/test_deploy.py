import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from scripts.deploy import install, PROJECT, PAYLOAD


class Deployment(unittest.TestCase):
    def test_upgrade_and_refusal(self):
        with TemporaryDirectory(dir=PROJECT/".tmp") as tmp:
            root=Path(tmp)
            src=root/"dist"
            dest=root/"test"
            src.mkdir()
            for name in PAYLOAD:
                if name in ("engine","_internal"):
                    (src/name).mkdir()
                    (src/name/"test.dll").write_bytes(b'1')
                else:
                    (src/name).write_bytes(b'1')
            (src/"release.json").write_text(json.dumps({"app":"LocalDocShift"}))
            install(src,dest)
            docs=("data/settings.json","data/logs/a.txt","output/user.pdf","notes.txt")
            for name in docs:
                (dest/name).write_bytes(b'keep')
            (src/"LocalDocShift.exe").write_bytes(b'updated')
            original=(dest/"engine/test.dll").stat().st_ino
            install(src,dest)
            self.assertEqual((dest/"engine/test.dll").stat().st_ino,original)
            self.assertEqual((dest/"LocalDocShift.exe").read_bytes(),b'updated')
            for name in docs:
                self.assertEqual((dest/name).read_bytes(),b'keep')
            other=root/"other"
            other.mkdir()
            (other/"README.md").write_bytes(b'do not touch')
            with self.assertRaises(RuntimeError):
                install(src,other)
            self.assertEqual((other/"README.md").read_bytes(),b'do not touch')
