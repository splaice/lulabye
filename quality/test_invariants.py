"""Deterministic checks at the runtime driver boundary; no real workers."""

import ast
from pathlib import Path
import unittest
from unittest.mock import patch

import neural
import prose
from test_verbatim import RuntimeFixture


class Delivery(RuntimeFixture):
    def setUp(self):
        super().setUp()
        # Capture bytes, including any accidental terminal newline. Never type.
        self.stub("wtype", 'test "$#" = 1 && test "$1" = - || exit 2\ncat >> "$HOME/typed"')
        self.stub("wl-copy", 'cat >> "$HOME/copied"')

    def stub(self, name, body):
        path = self.root / name
        path.write_text("#!/bin/sh\nset -eu\n" + body + "\n")
        path.chmod(0o700)

    def test_reject_lexical_changes(self):
        original = "do not delete it"
        for changed in ("Do delete it.", "Do not delete them.", "Do not ever delete it."):
            with self.subTest(changed=changed), patch.object(prose, "render", return_value=changed):
                self.assertEqual(prose.faithful(original), original)

    def test_destination_cannot_enable_rewriting(self):
        text = "um do not delete it actually do not delete it"
        for style in ("email", "code"):
            with self.subTest(style=style):
                expected = self.replay(text, style=style)
                self.assertEqual(expected.returncode, 0, expected.stderr)
                self.assertEqual(expected.stdout.lower().replace(",", "").rstrip(".?!\n"), text)
                result = self.replay(text, "--type", style=style)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual((self.root / "typed").read_bytes(),
                                 expected.stdout.removesuffix("\n").encode())
                (self.root / "typed").unlink()
        self.assertFalse((self.root / "copied").exists())

    def test_capture_routes_and_raw(self):
        self.stub("record", "head -c 16000 /dev/zero\nprintf R >&2")
        for name in ("fastconformer", "parakeet"):
            self.stub(f"{name}/warm", "cat >/dev/null\necho 'Do not submit.'")
        for args, output in [(("--type",), "typed"), ((), "copied")]:
            result = self.run_app("hold", *args, "--mode", "accurate")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual((self.root / output).read_bytes(), b"Do not submit.")
        (self.root / "typed").unlink()
        text = "twelve hundred dollars"
        result = self.replay(text, "--style", "prose", "--raw", "--type")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.root / "typed").read_bytes(), text.encode())

    def test_capture_stream_failure_falls_back(self):
        self.stub("record", "head -c 16000 /dev/zero\nprintf R >&2")
        for name in ("fastconformer", "parakeet"):
            self.stub(f"{name}/warm", "exit 1")
            self.stub(f"{name}/worker", "echo 'Fallback text.'")
        result = self.run_app("hold", "--mode", "accurate")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.root / "copied").read_bytes(), b"Fallback text.")

    def test_partial_failure_does_not_block_capture(self):
        self.stub("record", "head -c 16000 /dev/zero\nprintf R >&2")
        for name in ("fastconformer", "parakeet"):
            self.stub(f"{name}/warm", "cat >/dev/null\necho 'Partial final.'")
        result = self.run_app("hold", "--mode", "accurate")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.root / "copied").read_bytes(), b"Partial final.")

    def test_controls_never_reach_typing(self):
        result = self.replay("echo text\nexit", "--type")
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((self.root / "typed").exists())


class Workers(RuntimeFixture):
    def test_cpu_device_is_rejected(self):
        result = self.replay("hello", "--device", "CPU")
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(result.stdout)

    def test_failed_worker_cannot_commit_output(self):
        worker = self.root / "fastconformer/worker"
        worker.write_text("#!/bin/sh\necho partial\nexit 1\n")
        for mode in ("fast", "accurate"):
            result = self.replay("hello", "--mode", mode)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(result.stdout)

    def test_empty_worker_cannot_commit_output(self):
        for model in ("fastconformer", "parakeet", "medium"):
            (self.root / model / "worker").write_text("#!/bin/sh\nexit 0\n")
        for mode in ("fast", "accurate"):
            result = self.replay("hello", "--mode", mode)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(result.stdout)
        (self.root / "fastconformer/worker").write_text("#!/bin/sh\necho ' '\n")
        result = self.replay("hello", "--mode", "fast")
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(result.stdout)

    def test_guard_handles_word_count_and_unicode(self):
        with patch.object(
            neural,
            "frequencies",
            return_value={"hello": 0, "world": 0, "cafe": 0, "café": 0},
        ):
            self.assertFalse(neural.acceptable("hello world", "hello"))
            self.assertFalse(neural.acceptable("hello", "hello world"))
            self.assertTrue(neural.acceptable("café", "cafe"))
            self.assertFalse(neural.acceptable("hello", "worlds"))
            self.assertTrue(
                neural.acceptable("push to get hub", "push to github", ("GitHub",))
            )
            self.assertFalse(
                neural.acceptable("push to get hub", "push to github", ("GitLab",))
            )
            self.assertFalse(
                neural.acceptable("do not push to get hub", "do push to github", ("GitHub",))
            )

    def test_budget_flag_and_worker_exit(self):
        for model in ("fastconformer", "parakeet"):
            (self.root / model / "worker").write_text(
                '#!/bin/sh\ntest "$LULABYE_CHECK_BUDGET" = 1 || exit 2\n'
                f'echo $$ > "$HOME/{model}.pid"\ncat "$2"\n'
            )
        result = self.replay("Go now.", "--mode", "accurate")
        self.assertEqual(result.returncode, 0, result.stderr)
        for model in ("fastconformer", "parakeet"):
            pid = (self.root / f"{model}.pid").read_text().strip()
            self.assertFalse((Path("/proc") / pid).exists())


def suspect_imports(source):
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            names = [node.module or ""]
        else:
            continue
        for name in names:
            if (name.split(".")[0] in {"requests", "httpx", "torch", "onnxruntime", "openvino"}
                    or name in {"urllib.request", "http.client"}):
                yield node.lineno, name


class RuntimeImports(unittest.TestCase):
    def test_runtime_dependencies(self):
        for path in ("runtime/lulabye_launcher.py", "runtime/prose.py",
                     "quality/voting.py", "quality/electra_runtime.py"):
            with self.subTest(path=path):
                self.assertEqual(list(suspect_imports(Path(path).read_text())), [],
                                 "Review new runtime network or inference dependency")

    def test_import_examples(self):
        source = "import re\nimport requests as r\nfrom onnxruntime import InferenceSession"
        self.assertEqual(list(suspect_imports(source)), [(2, "requests"), (3, "onnxruntime")])
