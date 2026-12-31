"""Evaluate guarded explicit context terms on an acoustic fixture manifest.

The manifest uses the existing quality format: rows with id, text and sha256
under .build/quality/audio/<id>.wav. Runs the runtime driver twice per clip
(without and with a temporary [context] terms config), reports WER, changed
clips, terminology occurrences and P001 word-sequence preservation. Intended
for an approved matched terminology corpus; works on existing public fixtures
as a harness smoke check.
"""

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from score import base, errors
from voting import words


def run_clip(app, wav, config):
    env = {k: v for k, v in os.environ.items() if not k.startswith("LULABYE_")}
    if config is not None:
        env["LULABYE_CONFIG"] = str(config)
    proc = subprocess.run(
        [str(app), "file", str(wav), "--mode", "accurate", "--raw"],
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    )
    return proc.stdout.strip()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("app", type=Path)
    parser.add_argument("--manifest", type=Path, default=base / "manifest.json")
    parser.add_argument("--terms", nargs="+", required=True)
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--log", type=Path, required=True)
    args = parser.parse_args()
    rows = json.loads(args.manifest.read_text())
    if args.limit:
        rows = rows[: args.limit]
    with tempfile.TemporaryDirectory() as tmp:
        config = Path(tmp) / "vocabulary.toml"
        config.write_text(
            "[context]\nterms = "
            + json.dumps(args.terms)
            + "\n"
        )
        results = []
        for row in rows:
            wav = base / "audio" / (row["id"] + ".wav")
            if hashlib.sha256(wav.read_bytes()).hexdigest() != row["sha256"]:
                raise ValueError(f"Changed input {wav}")
            baseline = run_clip(args.app, wav, None)
            biased = run_clip(args.app, wav, config)
            ref = row["text"]
            term_hits = {
                term: (term.casefold() in baseline.casefold(), term.casefold() in biased.casefold())
                for term in args.terms
            }
            results.append(
                {
                    "id": row["id"],
                    "baseline": baseline,
                    "biased": biased,
                    "changed": baseline != biased,
                    "word_preserved": words(baseline) == words(biased),
                    "baseline_errors": errors(words(ref), words(baseline)),
                    "biased_errors": errors(words(ref), words(biased)),
                    "ref_words": len(words(ref)),
                    "term_hits": term_hits,
                }
            )
    args.log.parent.mkdir(parents=True, exist_ok=True)
    args.log.write_text(json.dumps(results, indent=2))
    total_words = sum(r["ref_words"] for r in results)
    print(
        json.dumps(
            {
                "clips": len(results),
                "changed_clips": sum(r["changed"] for r in results),
                "word_changes": sum(not r["word_preserved"] for r in results),
                "baseline_errors": sum(r["baseline_errors"] for r in results),
                "biased_errors": sum(r["biased_errors"] for r in results),
                "words": total_words,
                "baseline_wer": round(
                    100 * sum(r["baseline_errors"] for r in results) / max(1, total_words), 3
                ),
                "biased_wer": round(
                    100 * sum(r["biased_errors"] for r in results) / max(1, total_words), 3
                ),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    sys.exit(main())
