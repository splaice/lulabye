"""Deterministic checks at the preview driver boundary; no real workers."""

import ast
from pathlib import Path
import unittest
from unittest.mock import patch

import prose
from test_verbatim import PreviewFixture


class Delivery(PreviewFixture):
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
            self.stub(f"{name}/warm", "head -c 1 >/dev/null\necho 'Do not submit.'")
        for args, output in [(("--type",), "typed"), ((), "copied")]:
            result = self.run_app("hold", *args, "--mode", "accurate")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual((self.root / output).read_bytes(), b"Do not submit.")
        (self.root / "typed").unlink()
        text = "twelve hundred dollars"
        result = self.replay(text, "--style", "prose", "--raw", "--type")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.root / "typed").read_bytes(), text.encode())

    def test_controls_never_reach_typing(self):
        result = self.replay("echo text\nexit", "--type")
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((self.root / "typed").exists())


class Workers(PreviewFixture):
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
        for path in ("preview/lulabye-preview", "preview/prose.py",
                     "quality/voting.py", "quality/electra_runtime.py"):
            with self.subTest(path=path):
                self.assertEqual(list(suspect_imports(Path(path).read_text())), [],
                                 "Review new runtime network or inference dependency")

    def test_import_examples(self):
        source = "import re\nimport requests as r\nfrom onnxruntime import InferenceSession"
        self.assertEqual(list(suspect_imports(source)), [(2, "requests"), (3, "onnxruntime")])
