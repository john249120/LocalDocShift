"""Common plain-audio inputs and targets, converted with the bundled FFmpeg."""
import unittest
import time
from pathlib import Path

from fixtures import ROOT, plain
from localdocshift.convert import convert
from localdocshift.formats import (AUDIO_TARGETS, FORMATS, OTHER_AUDIO_EXTS,
                                   PLAIN_AUDIO_EXTS, QQ_AUDIO_EXTS, Task,
                                   collect, default, legal_targets)
from localdocshift.storage import Storage


class PlainAudioIntegrations(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.store = Storage(ROOT / ".tmp" / f"plain-audio-{time.time_ns()}")
        cls.store.prepare()
        # Exercise the release binaries in each isolated worker root.
        import os, shutil
        package = os.environ.get("LDS_PACKAGE")
        if package:
            source = Path(package) / "engine/ffmpeg/bin"
            shutil.copytree(source, cls.store.root / "engine/ffmpeg/bin")
        cls.out = cls.store.output()
        cls.office = cls.store.find_office()
        cls.sources = plain()

    @classmethod
    def tearDownClass(cls):
        assert not any(cls.store.tmp.iterdir()), "temporary files left"

    def test_01_format_matrix(self):
        self.assertEqual(len(FORMATS), 76)
        self.assertEqual(sorted(AUDIO_TARGETS), ["flac", "m4a", "mp3", "ogg", "opus", "wav"])
        self.assertTrue(PLAIN_AUDIO_EXTS.isdisjoint(QQ_AUDIO_EXTS | OTHER_AUDIO_EXTS))
        self.assertEqual(len(PLAIN_AUDIO_EXTS), 14)
        self.assertEqual(default(Path("x.mp3")), "wav")
        self.assertNotIn("mp3", legal_targets(Path("x.mp3")))
        self.assertIn("opus", legal_targets(Path("x.mp3")))
        found, errors, duplicates = collect([next(p for p in self.sources if p.suffix == ".mp3")])
        self.assertEqual(len(found), 1)
        self.assertFalse(errors)
        self.assertEqual(duplicates, 0)
        for source in self.sources:
            self.assertIn(source.suffix[1:], FORMATS)

    def test_02_each_source_uses_valid_default(self):
        for source in self.sources:
            with self.subTest(extension=source.suffix):
                target = default(source)
                self.assertIn(target, legal_targets(source))
                self.assertNotEqual(target, source.suffix[1:])
                result = convert(Task(source, target), self.store, self.office, self.out)
                self.assertFalse(result.error, result.error)
                self.assertEqual(result.path.suffix, "." + target)
                self.assertGreater(result.path.stat().st_size, 0)

    def test_03_plain_audio_targets(self):
        source = next(path for path in self.sources if path.suffix == ".wav")
        for target in sorted(AUDIO_TARGETS - {"wav"}):
            with self.subTest(target=target):
                result = convert(Task(source, target), self.store, self.office, self.out)
                self.assertFalse(result.error, result.error)
                self.assertTrue(result.path.is_file())
                self.assertEqual(result.path.suffix, "." + target)
