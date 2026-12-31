"""Refined Silero VAD evaluation: sustained rejection, conservative trim, pause cuts."""

import argparse
import json
import os
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
import tempfile

import vad

MANIFEST = Path("quality/evidence/manifest.json")
OUT = Path("quality/evidence/vad-refined-results.json")
REJECT_FRAMES = 8          # ~256 ms sustained speech, Silero standard
TRIM_MIN_FRAMES = 2       # bounds for edge trimming
TRIM_PAD = 8000           # 0.5 s context when long silence is trimmed
TRIM_EDGE = 16000         # only trim edges >= 1.0 s
SEGMENT_PAD = 1600        # 0.1 s context around pause-cut segments


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--device", default="NPU")
    parser.add_argument("--app", default="lulabye")
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    graph = vad.prepare_graph()
    compiled = vad.load_compiled(graph, args.device)
    app = Path(shutil.which(args.app) or args.app)
    manifest = json.loads(MANIFEST.read_text())
    audio = Path(".build/quality/evidence/audio")
    noise_only = vad.make_noise_only()

    def probs_for(path):
        raw = vad.read_pcm(path)
        return raw, vad.probabilities(compiled, raw)

    non_speech = []
    for name, path, _ in noise_only:
        raw, probs = probs_for(path)
        accepted = bool(vad.active_runs(probs, vad.THRESHOLD, REJECT_FRAMES))
        non_speech.append(
            {
                "id": name,
                "category": "noise-only",
                "duration_s": round(len(raw) / 2 / 16000, 3),
                "max_prob": round(max(probs), 4),
                "accepted": accepted,
                "false_accept": accepted,
            }
        )
    for row in manifest["rows"]:
        if row["category"] != "silence":
            continue
        raw, probs = probs_for(audio / f"{row['id']}.wav")
        accepted = bool(vad.active_runs(probs, vad.THRESHOLD, REJECT_FRAMES))
        non_speech.append(
            {
                "id": row["id"],
                "category": "silence",
                "duration_s": round(len(raw) / 2 / 16000, 3),
                "max_prob": round(max(probs), 4),
                "accepted": accepted,
                "false_accept": accepted,
            }
        )

    speech_rows = []
    speech_categories = ("clean", "noisy", "conversational", "technical")
    with tempfile.TemporaryDirectory() as tmp:
        for row in manifest["rows"]:
            category = row["category"]
            if category in speech_categories:
                path = audio / f"{row['id']}.wav"
                raw, probs = probs_for(path)
                runs = vad.active_runs(probs, vad.THRESHOLD, TRIM_MIN_FRAMES)
                sustained = vad.active_runs(probs, vad.THRESHOLD, REJECT_FRAMES)
                bounds = vad.conservative_trim_bounds(
                    runs, len(raw) // 2, TRIM_PAD, TRIM_EDGE
                )
                base_proc = subprocess.run(
                    [str(app), "file", str(path), "--mode", "accurate", "--raw"],
                    capture_output=True, text=True, timeout=80,
                )
                baseline = base_proc.stdout.strip()
                if not sustained or bounds is None:
                    trimmed_code, trimmed_text, trimmed_s = 1, "", 0.0
                else:
                    trimmed_path = Path(tmp) / f"{row['id']}.wav"
                    vad.write_wav(
                        trimmed_path,
                        raw[bounds[0] * 2 : bounds[1] * 2],
                    )
                    trim_proc = subprocess.run(
                        [
                            str(app), "file", str(trimmed_path),
                            "--mode", "accurate", "--raw",
                        ],
                        capture_output=True, text=True, timeout=80,
                    )
                    trimmed_code = trim_proc.returncode
                    trimmed_text = trim_proc.stdout.strip()
                    trimmed_s = round((bounds[1] - bounds[0]) / 16000, 3)
                ref = vad.words(row["text"])
                speech_rows.append(
                    {
                        "id": row["id"],
                        "category": category,
                        "duration_s": round(len(raw) / 2 / 16000, 3),
                        "max_prob": round(max(probs), 4),
                        "sustained": bool(sustained),
                        "trimmed_s": trimmed_s,
                        "removed_s": round(
                            len(raw) / 2 / 16000 - trimmed_s, 3
                        ),
                        "baseline_code": base_proc.returncode,
                        "trimmed_code": trimmed_code,
                        "baseline_errors": vad.errors(ref, vad.words(baseline)),
                        "trimmed_errors": vad.errors(ref, vad.words(trimmed_text)),
                        "word_changes": int(
                            vad.words(baseline) != vad.words(trimmed_text)
                        ),
                    }
                )
            elif category == "long":
                path = audio / f"{row['id']}.wav"
                raw, probs = probs_for(path)
                import numpy as np

                samples = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
                runs = vad.active_runs(probs, vad.THRESHOLD, 1)
                segments = vad.segment_bounds(runs, len(raw) // 2, SEGMENT_PAD)

                def run_chunks(chunks, label):
                    outputs = []
                    with tempfile.TemporaryDirectory() as chunk_tmp:
                        for index, (start, end) in enumerate(chunks):
                            chunk_path = Path(chunk_tmp) / f"{index}.wav"
                            vad.write_wav(chunk_path, raw[start * 2 : end * 2])
                            proc = subprocess.run(
                                [
                                    str(app), "file", str(chunk_path),
                                    "--mode", "accurate", "--raw",
                                ],
                                capture_output=True, text=True, timeout=80,
                            )
                            if proc.returncode:
                                raise SystemExit(f"chunk failed: {proc.stderr}")
                            outputs.append(proc.stdout.strip())
                    text = " ".join(outputs)
                    ref = vad.words(row["text"])
                    return {
                        "chunks": len(chunks),
                        "words": len(vad.words(text)),
                        "errors": vad.errors(ref, vad.words(text)),
                        "wer_pct": round(
                            100 * vad.errors(ref, vad.words(text)) / max(1, len(ref)), 3
                        ),
                    }

                energy = []
                pos = 0
                while pos < len(samples):
                    size = vad.energy_cut_length(samples[pos:])
                    energy.append((pos, pos + size))
                    pos += size
                speech_rows.append(
                    {
                        "id": row["id"],
                        "category": "long",
                        "duration_s": round(len(raw) / 2 / 16000, 3),
                        "max_prob": round(max(probs), 4),
                        "vad_segments": len(segments),
                        "segment_durations_s": [
                            round((end - start) / 16000, 3)
                            for start, end in segments
                        ],
                        "energy": run_chunks(energy, "energy"),
                        "vad_padded": run_chunks(segments, "vad"),
                        "vad_unpadded": run_chunks(
                            [
                                (max(0, s * 512), min(len(samples), e * 512))
                                for s, e in runs
                            ],
                            "vad-nopad",
                        ),
                    }
                )

    # Determinism and device parity on a small public clip sample.
    sample_path = audio / "clean-1995-1837-0018.wav"
    _, p1 = probs_for(sample_path)
    _, p2 = probs_for(sample_path)
    determinism_max_diff = max(abs(a - b) for a, b in zip(p1, p2, strict=True))
    cpu = vad.load_compiled(graph, "CPU")
    raw, _ = probs_for(sample_path)
    cpu_probs = vad.probabilities(cpu, raw)
    device_parity_max_diff = max(
        abs(a - b) for a, b in zip(p1, cpu_probs, strict=True)
    )

    by_category = {}
    for category in speech_categories:
        selected = [r for r in speech_rows if r["category"] == category]
        if not selected:
            continue
        words_total = 0
        baseline_errors = 0
        trimmed_errors = 0
        for item in selected:
            reference = next(
                row for row in manifest["rows"] if row["id"] == item["id"]
            )["text"]
            words_total += len(vad.words(reference))
            baseline_errors += item["baseline_errors"]
            trimmed_errors += item["trimmed_errors"]
        by_category[category] = {
            "clips": len(selected),
            "vad_rejects": sum(1 for r in selected if not r["sustained"]),
            "baseline_errors": baseline_errors,
            "trimmed_errors": trimmed_errors,
            "words": words_total,
            "baseline_wer_pct": round(100 * baseline_errors / max(1, words_total), 3),
            "trimmed_wer_pct": round(100 * trimmed_errors / max(1, words_total), 3),
            "word_changed_clips": sum(r["word_changes"] for r in selected),
            "clips_trimmed": sum(1 for r in selected if r["removed_s"] > 0.001),
            "median_removed_s": round(
                statistics.median(r["removed_s"] for r in selected), 3
            ),
        }
    speech_all = [r for r in speech_rows if r["category"] in speech_categories]
    ref_by_id = {row["id"]: row["text"] for row in manifest["rows"]}
    words_total = sum(len(vad.words(ref_by_id[r["id"]])) for r in speech_all)
    baseline_errors = sum(r["baseline_errors"] for r in speech_all)
    trimmed_errors = sum(r["trimmed_errors"] for r in speech_all)
    summary = {
        "non_speech": {
            "clips": len(non_speech),
            "false_accepts": sum(1 for r in non_speech if r["false_accept"]),
            "rows": non_speech,
        },
        "speech": by_category,
        "speech_all": {
            "clips": len(speech_all),
            "baseline_errors": baseline_errors,
            "trimmed_errors": trimmed_errors,
            "words": words_total,
            "baseline_wer_pct": round(100 * baseline_errors / words_total, 3),
            "trimmed_wer_pct": round(100 * trimmed_errors / words_total, 3),
            "word_changed_clips": sum(r["word_changes"] for r in speech_all),
            "vad_rejects": sum(1 for r in speech_all if not r["sustained"]),
        },
        "long": {
            r["id"]: {
                key: value
                for key, value in r.items()
                if key not in ("segment_durations_s",)
            }
            for r in speech_rows
            if r["category"] == "long"
        },
    }
    document = {
        "schema": 1,
        "generated_by": "quality/vad_refine.py",
        "metadata": {
            "date": "2026-12-31",
            "model": "Silero VAD",
            "repository": "https://github.com/snakers4/silero-vad",
            "revision": vad.SILERO_REV,
            "model_sha256": vad.SILERO_SHA,
            "license": "MIT",
            "device": args.device,
            "threshold": vad.THRESHOLD,
            "reject_min_speech_frames": REJECT_FRAMES,
            "trim_min_speech_frames": TRIM_MIN_FRAMES,
            "trim_pad_samples": TRIM_PAD,
            "trim_edge_samples": TRIM_EDGE,
            "segment_pad_samples": SEGMENT_PAD,
            "runtime": subprocess.check_output(
                [str(app), "--version"], text=True
            ).strip(),
            "app": str(app),
            "determinism_max_diff": determinism_max_diff,
            "device_parity_max_diff_npu_vs_cpu": device_parity_max_diff,
            "method": {
                "reject": "no active run >= 256 ms at probability >= 0.5",
                "trim": "only trim leading/trailing silence >= 1.0 s; keep 0.5 s context",
                "long_cuts": "active runs at probability >= 0.5 merged across <256 ms gaps, padded 0.1 s, decoded separately and joined",
                "asr": "installed Accurate runtime, --raw, original vs refined trim; long fixture compared with energy chunks and VAD chunks",
                "limitations": [
                    "Prototype evaluation only; production worker/RSS/preload integration not implemented.",
                    "Long fixture is synthetic concatenation of public LibriSpeech clips; one speaker technical corpus remains from M005.",
                    "NPU/CPU parity check is on one clean clip; full device matrix not repeated.",
                    "Packaging/licensing for shipping the model remains a separate decision.",
                ],
            },
        },
        "summary": summary,
        "rows": speech_rows,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(document, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
