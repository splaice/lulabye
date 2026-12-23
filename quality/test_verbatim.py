"""Replay fixed model output, independent of the audio device or model files."""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


class Verbatim(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.app = self.root / "lulabye-preview"
        shutil.copy("preview/launcher", self.app)
        shutil.copy("preview/lulabye-preview", self.root / "driver")
        shutil.copy("preview/prose.py", self.root)
        shutil.copy("quality/voting.py", self.root)
        shutil.copy("preview/vocabulary.toml", self.root)
        (self.root / "electra_runtime.py").write_text(
            "def rescore(text): return text\n"
        )
        for model in ("fastconformer", "parakeet", "medium"):
            worker = self.root / model / "worker"
            worker.parent.mkdir()
            worker.write_text('#!/bin/sh\ncat "$2"\n')
            worker.chmod(0o700)

    def replay(self, text, *args, style="email"):
        path = self.root / "words"
        path.write_text(text + "\n")
        return subprocess.run(
            [self.app, "file", path, *args],
            capture_output=True,
            text=True,
            env=dict(
                os.environ,
                LULABYE_STYLE=style,
                LULABYE_MODE="fast",
                LULABYE_CONFIG=str(self.root / "vocabulary.toml"),
            ),
            timeout=5,
            check=False,
        )

    def test_default_keeps_words(self):
        text = "Um, I, I said Friday, I mean Saturday at three. Actually, make that four. New paragraph. Twelve hundred dollars."
        for args in (
            (),
            ("--mode", "fast"),
            ("--mode", "accurate"),
            ("--raw",),
            ("--style", "prose", "--raw"),
        ):
            with self.subTest(args=args):
                p = self.replay(text, *args)
                self.assertEqual(p.returncode, 0, p.stderr)
                self.assertEqual(p.stdout, text + "\n")

    def test_explicit_style(self):
        self.assertEqual(
            self.replay("twelve hundred dollars", "--style", "prose").stdout,
            "$1,200.\n",
        )

    def test_default_rejects_controls(self):
        p = self.replay("one\n\ntwo")
        self.assertNotEqual(p.returncode, 0)
        self.assertFalse(p.stdout)

    def test_only_sentence_case_and_punctuation(self):
        text = "can you say new paragraph and then make that four"
        self.assertEqual(
            self.replay(text).stdout,
            "Can you say new paragraph and then make that four?\n",
        )
        self.assertEqual(self.replay(text, "--raw").stdout, text + "\n")
        for word in ("foo-bar", "$1,200", "N.P.U.", "café", "C++"):
            self.assertEqual(self.replay(word).stdout, word + "\n")
