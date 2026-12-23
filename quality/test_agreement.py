"""Word alignment tests without models or audio."""

import unittest
from itertools import product

from agreement import align, vote


class TestAgreement(unittest.TestCase):
    def test_alignment_round_trip(self):
        seqs = [list(p) for n in range(4) for p in product("ab", repeat=n)]
        for a, b in product(seqs, repeat=2):
            self.assertEqual([w for slot in align(a, b) for w in slot], b)
            self.assertEqual(vote(a, b, b), b)
            self.assertEqual(vote(a, a, b), a)
            self.assertEqual(vote(a, b, a), a)

    def test_disagreement_keeps_primary(self):
        self.assertEqual(vote(["left"], ["right"], ["up"]), ["left"])
        self.assertEqual(vote(["go"], ["we", "go"], ["they", "go"]), ["go"])

    def test_phrase_edits(self):
        self.assertEqual(vote(["up", "now"], ["go", "up"], ["go", "up"]), ["go", "up"])
        self.assertEqual(
            vote(["a", "b"], ["one", "two", "a", "b"], ["one", "two", "a", "c"]),
            ["one", "two", "a", "b"],
        )


if __name__ == "__main__":
    unittest.main()
