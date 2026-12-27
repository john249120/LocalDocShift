"""Synthetic files only. Run in the isolated development tree."""
import json
import unittest
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory
from scripts.release_evidence import (HEAD, REQUIRED, digest, compare_zip, go_metadata,
                                      write_inventory, verify_inventory)

class EvidenceTests(unittest.TestCase):
    def setUp(self):
        folder=TemporaryDirectory(dir=Path(__file__).resolve().parents[1]/".tmp")
        self.addCleanup(folder.cleanup)
        self.root=Path(folder.name)
        for name in (*HEAD,*REQUIRED,"engine/demo.bin","_internal/test.dll"):
            path=self.root/name
            path.parent.mkdir(exist_ok=True,parents=True)
            path.write_bytes(b"synthetic")
        self.metadata=self.root/"engine/compliance/components.json"
        self.doc={"engines":[{"path":"demo.bin","name":"demo","sha256":digest(self.root/"engine/demo.bin")}],
                  "binaries":{p:digest(self.root/p) for p in ("LocalDocShift.exe","_internal/test.dll")},
                  "environment_components":[{"name":"demo","evidence":["LGPL-3.0.txt"]}]}
        self.metadata.write_text(json.dumps(self.doc))
        write_inventory(self.root)

    def test_user_directories_excluded(self):
        for folder in ("data","output"):
            (self.root/folder).mkdir()
            (self.root/folder/"example").touch()
        verify_inventory(self.root)

    def test_modified_and_extra_files(self):
        for name in ("engine/demo.bin","_internal/test.dll","LocalDocShift.exe","README.md"):
            f=self.root/name
            old=f.read_bytes()
            f.write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError,"mismatch"):
                verify_inventory(self.root)
            f.write_bytes(old)
        (self.root/"engine/extra.dll").touch()
        with self.assertRaisesRegex(ValueError,"mismatch"):
            verify_inventory(self.root)

    def test_license_required(self):
        (self.root/"engine/compliance/LGPL-3.0.txt").unlink()
        write_inventory(self.root)
        with self.assertRaisesRegex(ValueError,"Missing evidence"):
            verify_inventory(self.root)

    def test_metadata_consistency(self):
        self.doc["engines"][0]["sha256"]="0"*64
        self.metadata.write_text(json.dumps(self.doc))
        write_inventory(self.root)
        with self.assertRaisesRegex(ValueError,"Engine mismatch"):
            verify_inventory(self.root)

    def test_archive(self):
        archive=self.root/"test.zip"
        members={"demo.bin":"engine/demo.bin"}
        with zipfile.ZipFile(archive,"w") as f:
            f.write(self.root/"engine/demo.bin","bin/demo.bin")
        compare_zip(archive,self.root,members,digest(archive))
        with self.assertRaisesRegex(ValueError,"SHA-256"):
            compare_zip(archive,self.root,members,"0"*64)
        (self.root/"engine/demo.bin").write_bytes(b"different")
        with self.assertRaisesRegex(ValueError,"mismatch"):
            compare_zip(archive,self.root,members)
        with zipfile.ZipFile(archive,"a") as f:
            f.writestr("nested/demo.bin",b"synthetic")
        with self.assertRaisesRegex(ValueError,"ambiguous"):
            compare_zip(archive,self.root,members)

    def test_no_version_guess(self):
        self.assertIsNone(go_metadata(self.root/"engine/demo.bin")["version"])

