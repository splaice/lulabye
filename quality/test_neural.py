"""Offline checks using the pinned vocabulary and saved public benchmark outputs."""

import json
import unittest
from unittest.mock import patch

from electra_runtime import encode, pieces, rescore
from neural import acceptable, choose, evaluate
from neural_candidates import fresh, splits, work
from score import base


class NeuralTest(unittest.TestCase):
    def setUp(self):
        # Keep unit checks runnable without distributing third-party data.
        if not (work / "vocab.txt").exists():
            vocab = {"hello": 7592, "world": 2088, "one": 1, "two": 2,
                     "it": 3, "'": 4, "s": 5, "word": 6}
            self.enterContext(patch("electra_runtime.vocabulary", return_value=vocab))
            self.addCleanup(pieces.cache_clear)
        if not (base / "lex/context").exists():
            freq = {"whole": 8, "hu": 1, "there": 8, "of": 8, "for": 7}
            self.enterContext(patch("neural.frequencies", return_value=freq))

    def test_protocol(self):
        for payload in ("", "incomplete", "CHUNK|one\ntwo", "CHUNK|one\nabc|two\none"):
            with self.assertRaises(ValueError):
                rescore(payload)
        self.assertEqual(rescore("CHUNK| one\nCHUNK| two\none two"), "one two")
        with patch("electra_runtime.infer", return_value=[[[0.0]], [[-3.0]]]):
            self.assertEqual(rescore("CHUNK|one\n09999000000000|two\none"), "two")

    def test_tokens(self):
        self.assertEqual(pieces("It's"), pieces("it") + pieces("'") + pieces("s"))
        self.assertEqual(pieces("hello"), [7592])
        ids, ends = encode("hello world")
        self.assertEqual(ids[:5], [101, 7592, 2088, 102, 0])
        self.assertEqual(ends, [2, 3])
        self.assertEqual(len(ids), 48)
        self.assertEqual(encode("word " * 46)[0][-1], 102)
        self.assertIsNone(encode("word " * 47))

    def test_guard_and_fallback(self):
        self.assertFalse(acceptable("whole", "hu"))
        self.assertFalse(acceptable("there", "sta"))
        self.assertTrue(acceptable("of", "for"))
        choices = {"whole": 0.0, "hu": -0.1}
        logits = {"whole": [[0.0]], "hu": [[-3.0]]}
        self.assertEqual(choose(choices, logits, 0.4, "raw"), "hu")
        self.assertEqual(choose(choices, logits, 0.4, "guarded"), "whole")
        self.assertEqual(choose(choices, {"hu": [[-3.0]]}, 0.4, "raw"), "whole")

    @unittest.skipUnless((work / "candidates.json").exists(), "requires saved benchmark predictions")
    def test_replay(self):
        seen = set()
        for split in splits + fresh:
            rows = evaluate(split, 0, "raw")
            control = json.loads((base / (split + "contextual.json")).read_text())
            for row, original in zip(rows, control, strict=True):
                self.assertEqual(row["hyp"], original["hyp"])
                self.assertNotIn(row["id"], seen)
                seen.add(row["id"])
            scores = json.loads((work / (split + "scores.json")).read_text())
            for text, logits in scores.items():
                self.assertEqual(len(text.split()), len(logits))
                self.assertEqual(
                    [len(pieces(w)) for w in text.split()], list(map(len, logits))
                )
        self.assertEqual(len(seen), 1036)


if __name__ == "__main__":
    unittest.main()
