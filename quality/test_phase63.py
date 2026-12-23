"""Reported recognizer outputs, plus controls for ambiguous language."""

import tomllib
import unittest
from pathlib import Path

from prose import render, restore, typing_text

CASES = [
    (
        "Hey, how's it going? I was just thinking about the project and I wanted to ask you something. Do you think we're ready to ship it or shoud we wait another week?",
        "Hey, how's it going? I was just thinking about the project, and I wanted to ask you something. Do you think we're ready to ship it, or should we wait another week?",
    ),
    (
        "I was thinking that, ah, we should probably take a break because I really need another coffee.",
        "I was thinking that we should probably take a break because I really need another coffee.",
    ),
    (
        "Let's meet on Saturday, at three in the afternoon. Actually. Make that four.",
        "Let's meet on Saturday at four in the afternoon.",
    ),
    (
        "We need to order six laptops. Each one costs twelve hundred dollars That's a 25% discount.",
        "We need to order six laptops. Each one costs $1,200. That's a 25% discount.",
    ),
    (
        "Let's push the changes to geub and check the OpenAI API. Can you make sure that the MP is working correcty right",
        "Let's push the changes to GitHub and check the OpenAI API. Can you make sure that the NPU is working correctly, right?",
    ),
    # The typed result had already lost the break. Exercise the spoken command before delivery.
    (
        "I finished the first draft. New paragraph. Could you review it before lunch?",
        "I finished the first draft.\n\nCould you review it before lunch?",
    ),
    (
        "So, yeah, I think we're making some really good progress here. What do you reckon? Is there anything else? We should e looking at?",
        "So, yeah, I think we're making some really good progress here. What do you reckon? Is there anything else we should be looking at?",
    ),
]


class ReportedCases(unittest.TestCase):
    def test_dictation(self):
        config = tomllib.loads(Path("preview/vocabulary.toml").read_text())
        for source, expected in CASES:
            with self.subTest(source=source):
                self.assertEqual(render(restore(source), config), expected)

    def test_controls(self):
        for text in [
            "Ah, now I understand.",
            "Say ah, please.",
            "Our MP is working for the town.",
            "Is there anything else? We should go.",
            "Meet at three or at four. Actually. Make that five.",
            "Call me at three. Make that four copies.",
            "We paid at three. Make that four.",
            "We need three. Actually. Make that four.",
            "The letter e is missing.",
        ]:
            with self.subTest(text=text):
                self.assertEqual(render(restore(text)), text)

    def test_variants(self):
        self.assertEqual(
            render(
                restore(
                    "Let's meet on Friday, I mean Saturday, at three in the afternoon. Actually, make that four."
                )
            ),
            CASES[2][1],
        )
        self.assertEqual(
            render(restore("Each costs fifteen hundred and twenty euros.")),
            "Each costs €1,520.",
        )
        self.assertEqual(
            render(
                restore(
                    "We need to order five, sorry, six laptops. Each one costs twelve hundred dollars. That's a twenty five percent discount."
                )
            ),
            CASES[3][1],
        )
        self.assertEqual(render(restore("Meet at 2. Make that 5.")), "Meet at 5.")
        self.assertEqual(
            render(restore("Call at three. Make that four."), {"self_correct": False}),
            "Call at three. Make that four.",
        )
        self.assertEqual(
            render(restore("Shoud we leave."), {"repair_spelling": False}),
            "Shoud we leave.",
        )
        self.assertEqual(
            render(restore(CASES[1][0]), {"remove_fillers": False}), CASES[1][0]
        )
        self.assertEqual(render(restore(CASES[2][0]), raw=True), CASES[2][0])
        self.assertEqual(render(restore("shoud we"), {"style": "code"}), "shoud we")

    def test_delivery(self):
        text = CASES[5][1]
        self.assertEqual(typing_text(text, {}), text.replace("\n\n", "\u2029"))
        self.assertEqual(
            typing_text(text, {"paragraph_separator": "space"}),
            text.replace("\n\n", " "),
        )
        for bad in ["a\rb", "a\nb", "a\tb", "a\x00b", "a\u2029b"]:
            with self.assertRaises(ValueError):
                typing_text(bad, {})
