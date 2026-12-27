"""Real audio conversion tests using synthetic, locally generated QTag input."""
import hashlib
import os
import time
import unittest
from pathlib import Path

from fixtures import ROOT, audio
from localdocshift.convert import convert
from localdocshift.formats import (AUDIO_TARGETS, FORMATS, OTHER_AUDIO_EXTS,
                                   PLAIN_AUDIO_EXTS, QQ_AUDIO_EXTS, Task, collect, default)
from localdocshift.storage import Storage


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class AudioIntegrations(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.store = Storage(ROOT / ".tmp" / f"audio-{time.time_ns()}")
        cls.store.prepare()
        # Exercise the release binaries in each isolated worker root.
        import os, shutil
        package = os.environ.get("LDS_PACKAGE")
        if package:
            source = Path(package) / "engine/ffmpeg/bin"
            shutil.copytree(source, cls.store.root / "engine/ffmpeg/bin")
        cls.out = cls.store.output()
        cls.office = cls.store.find_office()
        cls.src = audio()
        cls.original = digest(cls.src)

    @classmethod
    def tearDownClass(cls):
        assert digest(cls.src) == cls.original, "source changed"
        assert not any(cls.store.tmp.iterdir()), "temporary files left"

    def test_01_format_matrix(self):
        self.assertEqual(len(FORMATS), 76)
        self.assertEqual(default(self.src), "mp3")
        self.assertEqual(sorted(AUDIO_TARGETS), ["flac", "m4a", "mp3", "ogg", "opus", "wav"])
        self.assertIn("mgg", QQ_AUDIO_EXTS)
        self.assertIn("ncm", OTHER_AUDIO_EXTS)
        self.assertIn("kgm", OTHER_AUDIO_EXTS)
        self.assertIn("kwm", OTHER_AUDIO_EXTS)
        self.assertIn("mp3", PLAIN_AUDIO_EXTS)
        self.assertEqual(default(Path("x.mp3")), "wav")
        found, errors, dups = collect([self.src])
        self.assertEqual(found, [self.src.resolve()])
        self.assertFalse(errors)
        self.assertEqual(dups, 0)
        self.assertTrue(Task(self.src, "pdf").error())
        self.assertTrue(Task(self.src, "mp3").error(audio=False))

    def test_02_all_targets(self):
        for target in sorted(AUDIO_TARGETS):
            with self.subTest(target=target):
                result = convert(Task(self.src, target), self.store, self.office, self.out)
                self.assertFalse(result.error, result.error)
                self.assertTrue(result.path.is_file())
                self.assertEqual(result.path.suffix, "." + target)
                self.assertGreater(result.path.stat().st_size, 0)

    def test_03_batch_collision(self):
        result = convert(Task(self.src, "mp3"), self.store, self.office, self.out)
        self.assertFalse(result.error, result.error)
        self.assertTrue(result.path.is_file())

    @unittest.skipUnless(os.environ.get("LDS_NCM_SAMPLE"), "set LDS_NCM_SAMPLE to a test NCM file")
    def test_04_other_platform_ncm(self):
        source = Path(os.environ["LDS_NCM_SAMPLE"])
        for target in ("mp3", "flac"):
            with self.subTest(target=target):
                result = convert(Task(source, target), self.store, self.office, self.out)
                self.assertFalse(result.error, result.error)
                self.assertEqual(result.path.suffix, "." + target)
