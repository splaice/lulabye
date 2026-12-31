"""Exact shortcuts must preserve the words, punctuation, and alignment tie order."""

import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import electra_runtime
from electra_runtime import parse_packet
from prose import choose_medium, render, restore
from voting import align


def _model_manifest():
    path = Path("packaging/github/model_manifest.py")
    spec = importlib.util.spec_from_file_location("model_manifest", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ResourceTests(unittest.TestCase):
    def test_invariant(self):
        # Alternatives differ outside the disputed slot. Either choice gives
        # the same majority decision and the same punctuation.
        packet = "CHUNK|go there\n09999000000000|come there\ngo there"
        with patch("electra_runtime.select_chunks", side_effect=AssertionError):
            value = choose_medium("Go here.", "Go there?", packet)
        self.assertEqual(render(restore("Go here.", "Go there?", value), raw=True), "Go there.")

    def test_material_difference(self):
        packet = "CHUNK|go there\n09999000000000|go here\ngo there"
        with patch("electra_runtime.select_chunks", return_value="go here") as score:
            self.assertEqual(choose_medium("Go here.", "Go there?", packet), "go here")
            score.assert_called_once()

    def test_multichunk(self):
        self.assertEqual(
            choose_medium("go now", "go next", "CHUNK|go\nCHUNK|now\ngo now"),
            "go now",
        )
        with self.assertRaises(ValueError):
            choose_medium("go now", "go next", "CHUNK|go\nCHUNK|now\nwrong")
        for bad in ("", "CHUNK|go\nincomplete", "not-a-packet"):
            with self.assertRaises(ValueError):
                parse_packet(bad)

    def test_alignment(self):
        self.assertEqual(align(["a", "a"], ["a"]), [[], [], [], ["a"], []])
        self.assertEqual(align(["a"], ["a", "a"]), [["a"], ["a"], []])
        self.assertEqual(align([], ["a", "b"]), [["a", "b"]])
        # The best path goes outside the initial band, then returns.
        a = list(range(60))
        b = a[15:] + list(range(60, 75))
        slots = align(a, b)
        self.assertEqual(slots[31], [15])
        self.assertEqual(slots[-1], list(range(60, 75)))
        self.assertEqual([x for slot in slots for x in slot], b)

    def test_model_manifest_write_verify_and_tamper(self):
        manifest = _model_manifest()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "fastconformer").mkdir()
            (root / "fastconformer/stage0.blob").write_bytes(b"blob")
            (root / "fastconformer/tokens.txt").write_text("tokens\n")
            (root / "context").write_bytes(b"context")
            self.assertEqual(manifest.write_manifest(root), 3)
            self.assertEqual(manifest.verify_manifest(root), 3)
            (root / "context").write_bytes(b"tampered")
            with self.assertRaises(SystemExit):
                manifest.verify_manifest(root)

    def test_guarded_context_selection(self):
        chunks = [{"push to get hub now": 0.5, "push to github now": 0.2}]
        texts = list(chunks[0])
        with patch.object(electra_runtime, "alternatives", return_value=texts), patch.object(
            electra_runtime, "infer", return_value=[[[0.0]], [[0.0]]]
        ):
            self.assertEqual(
                electra_runtime.select_chunks(chunks), "push to get hub now"
            )
            self.assertEqual(
                electra_runtime.select_chunks(chunks, ("GitHub",)),
                "push to github now",
            )
            self.assertEqual(
                electra_runtime.select_chunks(chunks, ("GitLab",)),
                "push to get hub now",
            )

    def test_choose_medium_passes_context_phrases(self):
        packet = (
            "CHUNK|push to get hub now\n"
            "09999000000000|push to github now\n"
            "push to get hub now"
        )
        with patch.object(
            electra_runtime,
            "alternatives",
            return_value=["push to get hub now", "push to github now"],
        ), patch.object(electra_runtime, "infer", return_value=[[[0.0]], [[0.0]]]):
            self.assertEqual(
                choose_medium("push to get hub now", "push to get hug now", packet),
                "push to get hub now",
            )
            self.assertEqual(
                choose_medium(
                    "push to get hub now", "push to get hug now", packet, ("GitHub",)
                ),
                "push to github now",
            )

    def test_context_guard_keeps_unrelated_default_selection(self):
        # Medium argmax is the disfluent "speak", while ELECTRA and the other
        # anchors repair it to "speaker". A non-empty context list must not
        # freeze the bad Medium baseline or change an unrelated word.
        packet = (
            "CHUNK|i want long form synthesis that keeps the same speak identity\n"
            "09999200364006|i want long form synthesis that keeps the same speaker identity\n"
            "i want long form synthesis that keeps the same speak identity"
        )
        chunks = [{"i want long form synthesis that keeps the same speak identity": 0.0,
                   "i want long form synthesis that keeps the same speaker identity": -0.08}]
        with patch.object(
            electra_runtime,
            "alternatives",
            return_value=list(chunks[0]),
        ), patch.object(
            electra_runtime,
            "infer",
            return_value=[[[-42.092]], [[-44.8242]]],
        ):
            for phrases in ((), ("long-form synthesis",), ("GitHub",)):
                with self.subTest(phrases=phrases):
                    self.assertEqual(
                        electra_runtime.select_chunks(chunks, phrases),
                        "i want long form synthesis that keeps the same speaker identity",
                    )
            self.assertEqual(
                choose_medium(
                    "I want long form synthesis that keeps the same speeder identity.",
                    "I want long form synthesis that keeps the same speaker identity",
                    packet,
                    ("long-form synthesis",),
                ),
                "i want long form synthesis that keeps the same speaker identity",
            )

    def test_context_handles_hyphenated_phrases_and_negations(self):
        phrases = ("long-form synthesis",)
        self.assertTrue(
            electra_runtime.context_allowed(
                "I want long formed synthesis", "I want long form synthesis", phrases
            )
        )
        self.assertTrue(
            electra_runtime.context_allowed(
                "use long form synthesis", "use long-form synthesis", phrases
            )
        )
        self.assertFalse(
            electra_runtime.context_allowed(
                "do not use long form synthesis", "use long-form synthesis", phrases
            )
        )

    def test_context_guard_rejects_negation_deletion(self):
        chunks = [{"do not push to get hub": 0.5, "do push to github": 0.2}]
        texts = list(chunks[0])
        with patch.object(electra_runtime, "alternatives", return_value=texts), patch.object(
            electra_runtime, "infer", return_value=[[[0.0]], [[0.0]]]
        ):
            self.assertEqual(
                electra_runtime.select_chunks(chunks, ("GitHub",)),
                "do not push to get hub",
            )
