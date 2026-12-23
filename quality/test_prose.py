import tomllib
import unittest
from pathlib import Path

from prose import render, restore
from punctuation import counts


class Prose(unittest.TestCase):
    def test_vote(self):
        self.assertEqual(
            render(
                restore(
                    "We'll meet Lou, today.",
                    "We'll meet Sue today.",
                    "well meet sue today",
                ),
                raw=True,
            ),
            "We'll meet Sue, today.",
        )
        self.assertEqual(
            render(restore("Are we ready", "Are we ready?", "are we ready"), raw=True),
            "Are we ready?",
        )
        self.assertEqual(
            render(restore("We're very late.", "We're late.", "were late")),
            "We're late.",
        )

    def test_fast_anchor(self):
        self.assertEqual(
            render(restore("Take three.", "Take two.", "take four"), raw=True),
            "Take three.",
        )
        self.assertEqual(
            render(restore("Take three.", "Take two.", load_medium=lambda: "take two"), raw=True),
            "Take two.",
        )

    def test_agreement_skips_rescoring(self):
        seq = restore("Are we ready", "are we ready?", load_medium=self.fail)
        self.assertEqual(render(seq, raw=True), "Are we ready?")

    def test_presentation(self):
        cfg = tomllib.loads(Path("preview/vocabulary.toml").read_text())
        for source, expected in [
            ("yes i can. can you hear me", "Yes, I can. Can you hear me?"),
            ("however i'm late", "However, I'm late."),
            (
                "we're ready new paragraph are you there",
                "We're ready.\n\nAre you there?",
            ),
            (
                "write a new paragraph about penguins",
                "Write a new paragraph about penguins.",
            ),
            ("on march twenty first twenty twenty six", "On March 21, 2026."),
            ("on february thirtieth", "On february thirtieth."),
            ("five hundred dollars and nine cents", "$500.09."),
            ("twenty five percent in ten minutes", "25% in 10 minutes."),
            ("version two point three point one", "Version 2.3.1."),
            (
                "Doctor Smith uses open ai and git hub",
                "Dr. Smith uses OpenAI and GitHub.",
            ),
            ("check the n p u and wi fi", "Check the NPU and Wi-Fi."),
            ("what's the price.", "What's the price?"),
            ("hi, can you check Thank you", "Hi, can you check? Thank you."),
            ("it looks very good How do I pay", "It looks very good. How do I pay?"),
            ("what time is it", "What time is it?"),
            ("when we finish we'll call", "When we finish we'll call."),
            (
                "please email me the report However i may be late",
                "Please email me the report. However, I may be late.",
            ),
        ]:
            with self.subTest(source=source):
                self.assertEqual(render(restore(source), cfg), expected)

    def test_control(self):
        seq = restore("hello, world!")
        self.assertEqual(render(seq, raw=True), "hello, world!")
        self.assertEqual(
            render(seq, {"capitalize": False, "punctuate": False}), "hello world"
        )
        with self.assertRaises(ValueError):
            render(seq, {"replacements": {"world": "bad\ntext"}})

    def test_metric(self):
        self.assertEqual(counts("Hi, Sam!", "Hi, Sam?"), (1, 2, 2, 0, 2))
        self.assertEqual(counts("Hi Sam.", "Hi, dear, Sam."), (1, 3, 1, 1, 2))
        self.assertEqual(counts("Hi, Sam.", "Sam."), (1, 1, 2, 1, 2))


if __name__ == "__main__":
    unittest.main()
