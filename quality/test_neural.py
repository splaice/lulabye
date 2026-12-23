"""Offline checks using the pinned vocabulary and saved public benchmark outputs."""

import json
import unittest

from neural import acceptable, choose, encode, evaluate, pieces
from neural_candidates import fresh, splits, work
from score import base


class NeuralTest(unittest.TestCase):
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
