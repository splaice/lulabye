"""Deterministic helpers for the public evidence matrix."""

import tempfile
import unittest
from pathlib import Path

import evidence


class EvidenceTests(unittest.TestCase):
    def test_term_hits_use_contiguous_normalized_phrases(self):
        self.assertEqual(evidence.observe("Push to GitHub now.", ["GitHub"]), (1, 1))
        self.assertEqual(
            evidence.observe("The autoregressive TTS output.", ["autoregressive TTS"]),
            (1, 1),
        )
        self.assertEqual(
            evidence.observe("Push to get hub now.", ["GitHub"]), (0, 1)
        )
        self.assertEqual(
            evidence.observe("Check LAION-5B.", ["LAION-5B"]), (1, 1)
        )

    def test_summary_separates_modes_and_rejections(self):
        rows = [
            {
                "id": "clean-a",
                "category": "clean",
                "text": "hello world",
                "terms": [],
                "runs": {
                    "fast": {
                        "returncode": 0,
                        "timed_out": False,
                        "stdout": "hello world",
                        "wall_ms": 10,
                        "cpu_ms": 5,
                        "peak_mb": 20,
                    },
                    "accurate": {
                        "returncode": 0,
                        "timed_out": False,
                        "stdout": "hello word",
                        "wall_ms": 20,
                        "cpu_ms": 10,
                        "peak_mb": 30,
                    },
                },
            }
        ]
        summary = evidence.summarize(rows)
        self.assertEqual(summary["groups"]["clean:fast"]["wer_pct"], 0.0)
        self.assertEqual(summary["groups"]["clean:accurate"]["wer_pct"], 50.0)
        self.assertEqual(summary["groups"]["clean:accurate"]["max_peak_mb"], 30)

    def test_deterministic_wav_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "clip.wav"
            evidence.write_wav(path, [0] * 4000)
            frames, duration = evidence.wav_info(path)
            self.assertEqual(frames, 4000)
            self.assertEqual(duration, 0.25)

    def test_committed_manifest_has_expected_public_matrix(self):
        manifest = __import__("json").loads(
            Path("quality/evidence/manifest.json").read_text()
        )
        rows = manifest["rows"]
        ids = [row["id"] for row in rows]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(manifest["sources"]["technical"]["license"], "CC-BY-4.0")
        counts = {}
        for row in rows:
            counts[row["category"]] = counts.get(row["category"], 0) + 1
            self.assertRegex(row["sha256"], r"^[0-9a-f]{64}$")
            self.assertGreater(row["duration_s"], 0)
        self.assertEqual(
            counts,
            {
                "technical": 100,
                "clean": 20,
                "noisy": 20,
                "conversational": 15,
                "silence": 3,
                "boundary": 2,
                "long": 2,
            },
        )


if __name__ == "__main__":
    unittest.main()
