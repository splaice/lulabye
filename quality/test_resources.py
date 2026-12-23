"""Exact shortcuts must preserve the words, punctuation, and alignment tie order."""

import unittest
from unittest.mock import patch

from prose import choose_medium, render, restore
from voting import align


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
