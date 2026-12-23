"""Deterministic speech cleanup checks independent of the acoustic models."""

import unittest

from prose import render, restore


class Conversation(unittest.TestCase):
    def check_cases(self, cases):
        for text, expected in cases:
            with self.subTest(text=text):
                seq = restore(text)
                self.assertEqual(render(seq), expected)
                self.assertEqual(render(seq, raw=True), text)

    def test_turns(self):
        self.check_cases(
            [
                (
                    "Okay, I'm talking right now, how's it going.",
                    "Okay, I'm talking right now. How's it going?",
                ),
                (
                    "hey, how’s it going, are you there",
                    "Hey, how’s it going? Are you there?",
                ),
                (
                    "we finished early, could you review it.",
                    "We finished early. Could you review it?",
                ),
                ("we're leaving now, right.", "We're leaving now, right?"),
                ("if you're free, can you call.", "If you're free, can you call?"),
                ("that, after all, is the point.", "That, after all, is the point."),
                ("she's the one, who was there.", "She's the one, who was there."),
                ("let me know, when you get here.", "Let me know, when you get here."),
                ("I was wondering how it works.", "I was wondering how it works."),
            ]
        )

    def test_hesitation(self):
        self.check_cases(
            [
                ("um, are you there.", "Are you there?"),
                ("well, uh, how are you", "Well, how are you?"),
                ("we, um, we should go.", "We should go."),
                ("I, uh, I think so.", "I think so."),
                ("please, um, send this", "Please send this."),
                ("yeah, I like it, you know.", "Yeah, I like it, you know."),
                ("uh oh, it's late", "Uh oh, it's late."),
                ("uh huh, I'm listening.", "Uh huh, I'm listening."),
                ("the word um is a filler.", "The word um is a filler."),
                ("I really really like that.", "I really really like that."),
                ("UM is an acronym.", "UM is an acronym."),
            ]
        )

    def test_repairs(self):
        self.check_cases(
            [
                ("meet Friday, I mean Saturday.", "Meet Saturday."),
                ("call at three, sorry, four", "Call at four."),
                ("choose red, no, make that blue.", "Choose blue."),
                ("I need five scratch that six tickets", "I need six tickets."),
                (
                    "we can meet Friday. I mean Saturday works too.",
                    "We can meet Friday. I mean Saturday works too.",
                ),
                ("I mean every word.", "I mean every word."),
                ("send it to Sam, I mean Alex.", "Send it to Sam, I mean Alex."),
                ("twenty three sorry four", "Twenty three sorry four."),
                ("blue, I mean the sky.", "Blue, I mean the sky."),
                ("I don't want it, sorry.", "I don't want it, sorry."),
            ]
        )

    def test_settings(self):
        seq = restore("um, meet Friday, I mean Saturday.")
        self.assertEqual(render(seq, {"remove_fillers": False}), "Um, meet Saturday.")
        self.assertEqual(
            render(seq, {"self_correct": False}), "Meet Friday, I mean Saturday."
        )
        for k in ("remove_fillers", "self_correct"):
            with self.assertRaises(ValueError):
                render(seq, {k: "no"})

    def test_styles(self):
        for style, text, expected in [
            ("chat", "that worked really well.", "That worked really well"),
            ("chat", "how's it going.", "How's it going?"),
            ("chat", "we came. we saw.", "We came. We saw."),
            (
                "email",
                "Hi Alex, can you review this? Thanks, Sam.",
                "Hi Alex,\n\nCan you review this?\n\nThanks, Sam",
            ),
            (
                "code",
                "user underscore name dot lower open paren close paren.",
                "user_name.lower()",
            ),
            ("code", "um slash three dot py", "um/three.py"),
        ]:
            with self.subTest(style=style, text=text):
                self.assertEqual(render(restore(text), {"style": style}), expected)
                self.assertEqual(
                    render(restore(text), {"style": style}, raw=True), text
                )
        with self.assertRaises(ValueError):
            render(restore("hello"), {"style": "bogus"})
