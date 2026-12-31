"""Deterministic helpers for the Silero VAD prototype."""

import unittest

import vad


class VadTests(unittest.TestCase):
    def test_active_runs_require_sustained_speech_and_merge_short_pauses(self):
        probs = [0.0, 0.8, 0.9, 0.1] + [0.0] * 8 + [0.7, 0.7, 0.7]
        self.assertEqual(vad.active_runs(probs), [[1, 3], [12, 15]])
        probs = [0.0, 0.8, 0.9] + [0.1] * 5 + [0.8, 0.8, 0.8]
        self.assertEqual(vad.active_runs(probs), [[1, 11]])
        self.assertEqual(vad.active_runs([0.9]), [])
        self.assertEqual(vad.active_runs([0.1] * 10), [])

    def test_trim_bounds_adds_context_and_clamps(self):
        self.assertIsNone(vad.trim_bounds([], 16000))
        self.assertEqual(vad.trim_bounds([[2, 4]], 16000, 4000), (0, 6048))
        self.assertEqual(vad.trim_bounds([[10, 12]], 16000, 4000), (1120, 10144))
        self.assertEqual(vad.trim_bounds([[20, 23]], 16000, 4000), (6240, 15776))

    def test_conservative_trim_only_removes_long_edges(self):
        self.assertIsNone(vad.conservative_trim_bounds([], 16000))
        # First speech at 0.5 s and last 0.5 s from end: leave untouched.
        self.assertEqual(
            vad.conservative_trim_bounds([[16, 30]], 16000),
            (0, 16000),
        )
        # Long head/tail silence: trim to 0.5 s contexts.
        self.assertEqual(
            vad.conservative_trim_bounds([[40, 50]], 48000),
            (40 * 512 - 8000, 50 * 512 + 8000),
        )

    def test_segment_bounds_pads_and_merges_overlaps(self):
        segments = vad.segment_bounds([[2, 4], [5, 7]], 16000, 1600)
        self.assertEqual(len(segments), 1)
        self.assertEqual(segments[0], (0, 7 * 512 + 1600))
        self.assertEqual(
            vad.segment_bounds([[20, 22]], 16000, 1600),
            [(20 * 512 - 1600, 22 * 512 + 1600)],
        )

    def test_energy_cut_matches_blood_examples(self):
        # Mirrors blood/cut_tests.blood without importing the compiled kernel.
        self.assertEqual(vad.energy_cut_length([0.0] * 128000), 128000)
        self.assertEqual(vad.energy_cut_length([0.0] * 128001), 123521)


if __name__ == "__main__":
    unittest.main()
