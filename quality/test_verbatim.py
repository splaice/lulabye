"""Replay fixed model output, independent of the audio device or model files."""

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


class RuntimeFixture(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.app = self.root / "lulabye"
        shutil.copy("runtime/launcher", self.app)
        shutil.copy(".build/runtime-driver", self.root / "driver")
        shutil.copy("runtime/vocabulary.toml", self.root)
        for model in ("fastconformer", "parakeet", "medium"):
            worker = self.root / model / "worker"
            worker.parent.mkdir()
            worker.write_text('#!/bin/sh\ncat "$2"\n')
            worker.chmod(0o700)
        vad = self.root / "vad/worker"
        vad.parent.mkdir()
        vad.write_text(
            '#!/bin/sh\n'
            'if [ "${1-}" = stream ]; then cat >/dev/null; fi\n'
            'printf "0 4000\\n"\n'
        )
        vad.chmod(0o700)
        partial = self.root / "fastconformer/partial"
        partial.write_text('#!/bin/sh\ncat >/dev/null\nexit 1\n')
        partial.chmod(0o700)

    def run_app(self, *args, style="email", extra_env=None):
        env = dict(
            HOME=str(self.root),
            PATH=f"{self.root}:/usr/bin",
            LANG="C.UTF-8",
            LULABYE_STYLE=style,
            LULABYE_MODE="fast",
            LULABYE_CONFIG=str(self.root / "vocabulary.toml"),
        )
        if extra_env:
            env.update(extra_env)
        return subprocess.run(
            [self.app, *args],
            capture_output=True,
            text=True,
            env=env,
            timeout=5,
            check=False,
        )

    def replay(self, text, *args, style="email", extra_env=None):
        path = self.root / "words"
        path.write_text(text + "\n")
        return self.run_app("file", path, *args, style=style, extra_env=extra_env)


class Verbatim(RuntimeFixture):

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

    def test_short_agreement_needs_no_medium(self):
        (self.root / "medium/worker").unlink()
        result = self.replay("Um, go now.", "--mode", "accurate")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "Um, go now.\n")

    def test_disagreement_runs_medium(self):
        (self.root / "parakeet/worker").write_text("#!/bin/sh\necho Take two.\n")
        (self.root / "medium/worker").write_text(
            "#!/bin/sh\necho 'CHUNK|take two'\necho 'take two'\n"
        )
        result = self.replay("Take three.", "--mode", "accurate")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "Take two.\n")
        (self.root / "medium/worker").write_text("#!/bin/sh\nexit 1\n")
        result = self.replay("Take three.", "--mode", "accurate")
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(result.stdout)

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

    def test_accurate_preserves_symbols_and_quotes(self):
        text = 'Check foo-bar $1,200 N.P.U. café C++ and "go now".'
        for args in (("--mode", "accurate"), ("--mode", "accurate", "--raw")):
            with self.subTest(args=args):
                result = self.replay(text, *args)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout, text + "\n")

    def test_ellipsis_and_abbreviations(self):
        for text in (
            "I think so...",
            "Wait... what happened?",
            "Use e.g. the API. Then stop.",
        ):
            with self.subTest(text=text):
                for args in ((), ("--mode", "accurate")):
                    result = self.replay(text, *args)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(result.stdout, text + "\n")
                self.assertEqual(self.replay(text, "--raw").stdout, text + "\n")

    def test_duplicate_punctuation(self):
        self.assertEqual(
            self.replay("hello,, world..").stdout,
            "Hello, world.\n",
        )
        self.assertEqual(
            self.replay("wait?? stop.. now").stdout,
            "Wait? Stop. Now.\n",
        )
        self.assertEqual(
            self.replay("hello,, world..", "--raw").stdout,
            "hello,, world..\n",
        )

    def test_vad_rejection_fails_closed(self):
        (self.root / "vad/worker").write_text("#!/bin/sh\nexit 1\n")
        result = self.replay("hello", "--mode", "accurate")
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(result.stdout)

    def test_invalid_context_config_fails_closed(self):
        (self.root / "vocabulary.toml").write_text('[context]\nterms = "GitHub"\n')
        result = self.replay("hello", "--mode", "accurate")
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(result.stdout)

    def test_camel_case_identifier(self):
        result = self.replay("iPhone is ready")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "iPhone is ready.\n")

    def test_long_transcript_sentences(self):
        text = (
            "Check the deployment path /srv/app, the port 8080 and the NPU driver. "
            "Do not remove the backup, and preserve \"Friday, I mean Saturday\" exactly. "
            "Use e.g. the API when the cache is warm. "
            "Report the result without rewriting any words."
        )
        for args in ((), ("--mode", "accurate")):
            result = self.replay(text, *args)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout, text + "\n")
