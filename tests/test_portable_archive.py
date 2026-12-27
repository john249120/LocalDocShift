"""Small synthetic packages only. No external tools or network."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from scripts import portable
from scripts.release_evidence import HEAD, REQUIRED, digest, write_inventory


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = root = Path(tmp.name) / "LocalDocShift"
        self.out = root.parent / "release"
        for name in (*HEAD, *REQUIRED, *portable.REQUIRED_FILES):
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"sample")
        (root / "release.json").write_text(json.dumps(
            {"app": "LocalDocShift", "portable": True, "version": "1.4.0"}))
        comp = root / "engine/compliance"
        (comp / "binary-pins.json").write_text(json.dumps(
            {"_internal/python314.dll": digest(root / "_internal/python314.dll")}))
        (comp / "signatures.json").write_text('{"LocalDocShift.exe":"NotSigned"}')
        (comp / "components.json").write_text(json.dumps({
            "engines": [], "environment_components": [],
            "binaries": {p: digest(root / p) for p in (*HEAD, *portable.REQUIRED_FILES)
                         if p.startswith("_internal/") or p == "LocalDocShift.exe"}}))
        write_inventory(root)

    def pack(self):
        return portable.build(self.root, self.out, "1.4.0")

    def test_missing_ffmpeg_source_rejected(self):
        (self.root / "engine/ffmpeg/FFmpeg-9.1-source.zip").unlink()
        write_inventory(self.root)
        with self.assertRaisesRegex(ValueError, "FFmpeg-9.1-source"):
            self.pack()

    def test_layout_exclusions_checksum_and_repeat(self):
        for d in ("data", "output", ".cache", ".tmp", "__pycache__", "tests"):
            (self.root / d).mkdir()
            (self.root / d / "private.txt").write_text("do not distribute")
        path = self.pack()
        sha = digest(path)
        self.assertEqual(path.name, "LocalDocShift-v1.4.0-portable.zip")
        self.assertEqual(path.with_suffix(".sha256").read_text().split()[0], sha)
        notes = path.with_suffix(".md").read_text(encoding="utf8")
        self.assertIn(sha, notes)
        self.assertIn("https://github.com/john249120/LocalDocShift/releases", notes)
        self.assertIn("未找到对应版本或附件时停止", notes)
        with ZipFile(path) as z:
            names = z.namelist()
            self.assertTrue(all(p.startswith("LocalDocShift/") for p in names))
            self.assertNotIn("private.txt", str(names))
            self.assertIn("LocalDocShift/LICENSE", names)
            self.assertIn("LocalDocShift/LocalDocShift.exe", names)
            self.assertIn("LocalDocShift/data/", names)
            self.assertIn("LocalDocShift/output/", names)
            self.assertEqual(z.testzip(), None)
        self.assertEqual(digest(self.pack()), sha)
        self.assertTrue((self.root / "data/private.txt").exists())

    def test_version_and_output_guard(self):
        with self.assertRaises(ValueError):
            portable.build(self.root, self.out, "1.4.1")
        with self.assertRaises(ValueError):
            portable.build(self.root, self.root / "data", "1.4.0")
        (self.root / "release.json").write_text('{"app":"LocalDocShift","portable":true,"version":"../../bad"}')
        with self.assertRaises(ValueError):
            self.pack()

    def test_tamper_and_missing_runtime(self):
        (self.root / "README.md").write_text("tampered")
        with self.assertRaises(ValueError):
            self.pack()
        (self.root / "engine/ffmpeg/bin/ffprobe.exe").unlink()
        write_inventory(self.root)
        with self.assertRaisesRegex(ValueError, "ffprobe"):
            self.pack()

    def test_pin_and_attachment_limit(self):
        with patch.object(portable, "LIMIT", 1024):
            with self.assertRaisesRegex(ValueError, "2 GiB"):
                self.pack()
        self.assertFalse(list(self.out.glob("*.zip")))
        (self.root / "engine/compliance/binary-pins.json").write_text('{"_internal/python314.dll":"wrong"}')
        write_inventory(self.root)
        with self.assertRaisesRegex(ValueError, "固定摘要"):
            self.pack()

    def test_unsafe_paths(self):
        for path in ("../x", "engine/../x", "data/p", "output/p", "engine/.tmp/p",
                     "_internal/__pycache__/p", "engine/cred.log", "engine/test/a",
                     "engine/settings.json", "/abs", "C:/bad", "engine\\file"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                portable.validate_names([path])
        with self.assertRaises(ValueError):
            portable.validate_names(["engine/A", "engine/a"])
