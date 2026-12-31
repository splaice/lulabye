"""Prepare and run the public same-audio evidence fixture matrix.

The manifest is committed; audio is regenerated under .build/quality/evidence
from existing public fixtures and pinned public datasets. No private audio is
used.
"""

import argparse
from array import array
import hashlib
import json
import os
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
import wave

from resources import cpu, memory
from score import errors
from voting import words

ROOT = Path(__file__).resolve().parents[1]
BASE = Path(".build/quality")
EVIDENCE = BASE / "evidence"
AUDIO = EVIDENCE / "audio"
TECH = BASE / "technical"
MANIFEST = Path("quality/evidence/manifest.json")
SOURCES = Path("quality/technical_sources.json")
SAMPLE_RATE = 16000
TIMEOUT_S = 80


def digest(data):
    return hashlib.sha256(data).hexdigest()


def wav_info(path):
    with wave.open(str(path), "rb") as handle:
        if (handle.getframerate(), handle.getnchannels(), handle.getsampwidth()) != (
            SAMPLE_RATE,
            1,
            2,
        ):
            raise ValueError(f"Expected mono 16 kHz PCM16 in {path}")
        frames = handle.getnframes()
        return frames, frames / SAMPLE_RATE


def write_wav(path, samples):
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as handle:
        handle.setparams((1, 2, SAMPLE_RATE, 0, "NONE", ""))
        handle.writeframes(array("h", samples).tobytes())


def read_pcm(path):
    with wave.open(str(path), "rb") as handle:
        if (handle.getframerate(), handle.getnchannels(), handle.getsampwidth()) != (
            SAMPLE_RATE,
            1,
            2,
        ):
            raise ValueError(f"Expected mono 16 kHz PCM16 in {path}")
        return array("h", handle.readframes(handle.getnframes()))


def copy_checked(src, dest, expected_sha=None):
    if not src.is_file():
        raise SystemExit(
            f"Missing public fixture {src}; prepare the existing quality fixtures first."
        )
    raw = src.read_bytes()
    if expected_sha is not None and digest(raw) != expected_sha:
        raise SystemExit(f"Digest mismatch for public fixture {src}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and digest(dest.read_bytes()) == digest(raw):
        return
    shutil.copyfile(src, dest)


def download(url, path, expected_sha):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if digest(path.read_bytes()) != expected_sha:
            raise SystemExit(f"SHA-256 mismatch for cached {path}")
        return
    tmp = path.with_suffix(path.suffix + ".partial")
    subprocess.run(
        [
            "curl",
            "-q",
            "-fsSL",
            "--proto",
            "=https",
            "--retry",
            "3",
            "--retry-all-errors",
            "--connect-timeout",
            "30",
            url,
            "-o",
            str(tmp),
        ],
        check=True,
    )
    if digest(tmp.read_bytes()) != expected_sha:
        tmp.unlink(missing_ok=True)
        raise SystemExit(f"SHA-256 mismatch for downloaded {path}")
    tmp.replace(path)


def technical_rows():
    sources = json.loads(SOURCES.read_text())
    for entry in sources["files"]:
        download(
            f"{sources['url']}/resolve/{sources['revision']}/{entry['path']}",
            TECH / Path(entry["path"]).name,
            entry["sha256"],
        )
    try:
        import pyarrow.parquet as pq
    except ImportError as exc:
        raise SystemExit("pyarrow is required for fixture preparation") from exc
    rows = []
    for entry in sources["files"]:
        table = pq.read_table(
            TECH / Path(entry["path"]).name,
            columns=[
                "id",
                "text",
                "target_terms",
                "duration_s",
                "clipped",
                "audio",
                "speaker",
                "environment",
                "prompt_kind",
                "categories",
            ],
        )
        for row in table.to_pylist():
            audio = row.get("audio")
            if (
                not row.get("text")
                or not row.get("target_terms")
                or row.get("clipped")
                or not isinstance(audio, dict)
                or not audio.get("bytes")
                or not 2.0 <= float(row.get("duration_s") or 0) <= 12.0
            ):
                continue
            row["source_file"] = Path(entry["path"]).name
            rows.append(row)
    rows.sort(key=lambda row: hashlib.sha256(row["id"].encode()).hexdigest())
    return sources, rows[:100]


def add_row(rows, path, identifier, category, text, terms, expected, source, subcategory=""):
    frames, duration = wav_info(path)
    rows.append(
        {
            "id": identifier,
            "category": category,
            "subcategory": subcategory,
            "text": text,
            "terms": terms,
            "expected": expected,
            "duration_s": round(duration, 3),
            "frames": frames,
            "sha256": digest(path.read_bytes()),
            "source": source,
        }
    )


def prepare():
    AUDIO.mkdir(parents=True, exist_ok=True)
    rows = []
    sources, tech = technical_rows()
    for row in tech:
        identifier = "tech-" + row["id"]
        dest = AUDIO / f"{identifier}.wav"
        raw = row["audio"]["bytes"]
        suffix = Path(row["audio"].get("path", "audio.flac")).suffix or ".flac"
        if not dest.exists():
            with tempfile.NamedTemporaryFile(suffix=suffix) as tmp:
                tmp.write(raw)
                tmp.flush()
                subprocess.run(
                    [
                        "ffmpeg",
                        "-loglevel",
                        "error",
                        "-y",
                        "-i",
                        tmp.name,
                        "-ar",
                        str(SAMPLE_RATE),
                        "-ac",
                        "1",
                        "-sample_fmt",
                        "s16",
                        str(dest),
                    ],
                    check=True,
                )
        add_row(
            rows,
            dest,
            identifier,
            "technical",
            row["text"],
            list(row["target_terms"]),
            "accept",
            f"danielrosehill/ASR-Technical-Sentences@{sources['revision']}/{row['source_file']}#{row['id']}",
            subcategory="technical-asr",
        )

    holdout = json.loads((BASE / "holdout-manifest.json").read_text())
    clean = sorted(
        holdout, key=lambda r: hashlib.sha256(r["id"].encode()).hexdigest()
    )
    clean_selected = clean[:20]
    for row in clean_selected:
        identifier = "clean-" + row["id"]
        dest = AUDIO / f"{identifier}.wav"
        copy_checked(BASE / "audio" / f"{row['id']}.wav", dest, row["sha256"])
        add_row(
            rows,
            dest,
            identifier,
            "clean",
            row["text"],
            [],
            "accept",
            f"LibriSpeech holdout/{row['id']}",
            subcategory=row.get("split", "clean"),
        )

    stress = json.loads((BASE / "stress-manifest.json").read_text())
    for noise in ("hiss", "hum"):
        chosen = sorted(
            [row for row in stress if row.get("noise") == noise],
            key=lambda r: hashlib.sha256(r["id"].encode()).hexdigest(),
        )[:10]
        for row in chosen:
            identifier = "noisy-" + row["id"]
            dest = AUDIO / f"{identifier}.wav"
            copy_checked(BASE / "audio" / f"{row['id']}.wav", dest, row["sha256"])
            add_row(
                rows,
                dest,
                identifier,
                "noisy",
                row["text"],
                [],
                "accept",
                f"LibriSpeech stress (10 dB SNR {noise})/{row['id']}",
                subcategory=noise,
            )

    request_hashes = {}
    for line in Path("quality/requests.sha256").read_text().splitlines():
        sha, path = line.split()
        request_hashes[Path(path).name] = sha
    refs = json.loads((BASE / "requests/refs.json").read_text())
    for number, text in refs:
        name = f"{number}.wav"
        dest = AUDIO / f"conv-{number}.wav"
        copy_checked(BASE / "requests" / name, dest, request_hashes[name])
        add_row(
            rows,
            dest,
            f"conv-{number}",
            "conversational",
            text,
            [],
            "accept",
            f"MINDS-14 request/{number}",
            subcategory="banking-request",
        )

    for seconds in (1, 3, 8):
        path = AUDIO / f"silence-{seconds}s.wav"
        write_wav(path, [0] * (seconds * SAMPLE_RATE))
        add_row(
            rows,
            path,
            f"silence-{seconds}s",
            "silence",
            "",
            [],
            "reject",
            "deterministic digital silence",
            subcategory="digital-silence",
        )

    # 0.25 s and 0.24 s windows from the highest-energy speech region of a
    # public clip. Observed accept/reject is recorded; a fragment may contain
    # no complete word, so rejection is not by itself a contract violation.
    boundary_source = AUDIO / f"clean-{clean_selected[0]['id']}.wav"
    pcm = read_pcm(boundary_source)
    best_offset = max(
        range(0, max(1, len(pcm) - 4000 + 1), 160),
        key=lambda start: sum(sample * sample for sample in pcm[start : start + 4000]),
    )
    for label, frames in (("250ms", 4000), ("240ms", 3840)):
        path = AUDIO / f"boundary-{label}.wav"
        write_wav(path, pcm[best_offset : best_offset + frames])
        add_row(
            rows,
            path,
            f"boundary-{label}",
            "boundary",
            "",
            [],
            "observe",
            f"highest-energy {frames}-frame window at offset {best_offset} of clean-{clean_selected[0]['id']}",
            subcategory=label,
        )

    # Concatenated public sentences: one within the 120 s contract and one past it.
    long_pcm = []
    long_texts = []
    target = 0
    for target_seconds, name in ((110, "long-110s"), (150, "long-150s")):
        while len(long_pcm) / SAMPLE_RATE < target_seconds:
            row = clean[len(long_texts) % len(clean)]
            path = BASE / "audio" / f"{row['id']}.wav"
            pcm = read_pcm(path)
            long_pcm.extend(pcm)
            long_pcm.extend([0] * int(0.15 * SAMPLE_RATE))
            long_texts.append(row["text"])
        path = AUDIO / f"{name}.wav"
        write_wav(path, long_pcm)
        add_row(
            rows,
            path,
            name,
            "long",
            " ".join(long_texts),
            [],
            "accept" if target_seconds <= 120 else "reject",
            "concatenated LibriSpeech holdout clips with 0.15 s gaps",
            subcategory=f"{target_seconds}s-target",
        )

    manifest = {
        "schema": 1,
        "generated_by": "quality/evidence.py prepare",
        "sources": {
            "technical": {
                "dataset": sources["dataset"],
                "url": sources["url"],
                "revision": sources["revision"],
                "license": sources["license"],
                "attribution": sources["attribution"],
                "selection": "first 100 deterministic id-hash rows with target terms",
                "limitations": "single speaker, quiet-indoor recordings, technical ASR domains",
            },
            "clean": "existing LibriSpeech holdout fixtures",
            "noisy": "existing LibriSpeech stationary hiss/hum stress fixtures at 10 dB SNR",
            "conversational": "existing MINDS-14 public banking requests",
            "silence": "deterministic digital silence",
            "boundary": "highest-energy 0.25 s and 0.24 s windows of a public clean clip; observed accept/reject",
            "long": "concatenated public LibriSpeech holdout clips",
        },
        "rows": sorted(rows, key=lambda row: (row["category"], row["id"])),
    }
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST.write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"Prepared {len(rows)} evidence rows in {AUDIO}")
    from collections import Counter

    print(dict(Counter(row["category"] for row in rows)))


def observe(text, terms):
    hyp = words(text)
    hits = 0
    for term in terms:
        target = words(term)
        if target and any(
            hyp[index : index + len(target)] == target
            for index in range(len(hyp) - len(target) + 1)
        ):
            hits += 1
    return hits, len(terms)


def measure(app, path, mode, config=None):
    env = {key: value for key, value in os.environ.items() if not key.startswith("LULABYE_")}
    if config is not None:
        env["LULABYE_CONFIG"] = str(config)
    command = [str(app), "file", str(path), "--mode", mode, "--raw"]
    before = cpu()
    start = time.monotonic_ns()
    peak = private = 0
    timed_out = False
    with subprocess.Popen(
        command, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE
    ) as proc:
        while proc.poll() is None:
            pss, anon = memory(proc.pid)
            peak = max(peak, pss)
            private = max(private, anon)
            if (time.monotonic_ns() - start) / 1e9 > TIMEOUT_S:
                proc.kill()
                timed_out = True
                break
            time.sleep(0.004)
        end = time.monotonic_ns()
        out, err = proc.communicate()
    return {
        "returncode": proc.returncode,
        "timed_out": timed_out,
        "stdout": out.decode("utf-8", "replace").strip(),
        "stderr": err.decode("utf-8", "replace").strip()[-400:],
        "wall_ms": round((end - start) / 1e6, 2),
        "cpu_ms": round((cpu() - before) * 1000, 2),
        "peak_mb": round(peak * 0.001024, 2),
        "anon_mb": round(private * 0.001024, 2),
    }


def p95(values):
    ordered = sorted(values)
    if not ordered:
        return 0
    return ordered[max(0, int(0.95 * len(ordered) + 0.999) - 1)]


def summarize(rows):
    groups = {}
    for row in rows:
        for key, run in row["runs"].items():
            if key not in ("fast", "accurate", "context_accurate"):
                continue
            category = row["category"]
            label = f"{category}:{key}"
            group = groups.setdefault(
                label,
                {
                    "clips": 0,
                    "accepted": 0,
                    "failed": 0,
                    "words": 0,
                    "errors": 0,
                    "term_hits": 0,
                    "term_total": 0,
                    "wall_ms": [],
                    "cpu_ms": [],
                    "peak_mb": 0,
                    "changed_clips": 0,
                    "word_preserved_false": 0,
                },
            )
            group["clips"] += 1
            accepted = run["returncode"] == 0 and bool(run["stdout"]) and not run["timed_out"]
            group["accepted"] += int(accepted)
            group["failed"] += int(not accepted)
            group["wall_ms"].append(run["wall_ms"])
            group["cpu_ms"].append(run["cpu_ms"])
            group["peak_mb"] = max(group["peak_mb"], run["peak_mb"])
            if key == "context_accurate":
                group["changed_clips"] += int(bool(run.get("changed")))
                group["word_preserved_false"] += int(run.get("word_preserved") is False)
            if accepted and row["text"]:
                ref = words(row["text"])
                hyp = words(run["stdout"])
                group["words"] += len(ref)
                group["errors"] += errors(ref, hyp)
                hits, total = observe(run["stdout"], row["terms"])
                group["term_hits"] += hits
                group["term_total"] += total
    out = {}
    for label, group in sorted(groups.items()):
        entry = {
            "clips": group["clips"],
            "accepted": group["accepted"],
            "failed": group["failed"],
            "median_wall_ms": round(statistics.median(group["wall_ms"]), 2),
            "p95_wall_ms": p95(group["wall_ms"]),
            "median_cpu_ms": round(statistics.median(group["cpu_ms"]), 2),
            "max_peak_mb": group["peak_mb"],
        }
        if label.endswith(":context_accurate"):
            entry.update(
                {
                    "changed_clips": group["changed_clips"],
                    "word_preserved_false": group["word_preserved_false"],
                }
            )
        if group["words"]:
            entry.update(
                {
                    "words": group["words"],
                    "errors": group["errors"],
                    "wer_pct": round(100 * group["errors"] / group["words"], 3),
                }
            )
        if group["term_total"]:
            entry.update(
                {
                    "term_hits": group["term_hits"],
                    "term_total": group["term_total"],
                    "term_accuracy_pct": round(
                        100 * group["term_hits"] / group["term_total"], 2
                    ),
                }
            )
        out[label] = entry
    special = {}
    for category in ("silence", "boundary", "long"):
        selected = [row for row in rows if row["category"] == category]
        if selected:
            special[category] = {
                row["id"]: {
                    "expected": row["expected"],
                    "accepted": row["runs"]["accurate"]["returncode"] == 0
                    and bool(row["runs"]["accurate"]["stdout"]),
                    "returncode": row["runs"]["accurate"]["returncode"],
                    "timed_out": row["runs"]["accurate"]["timed_out"],
                    "wall_ms": row["runs"]["accurate"]["wall_ms"],
                }
                for row in selected
            }
    return {"groups": out, "special": special}


def run(app, manifest_path, out_path, force=False):
    if out_path.exists() and not force:
        raise SystemExit(f"{out_path} exists; choose a new path or pass --force")
    app = Path(shutil.which(str(app)) or str(app))
    if not app.is_file() or not os.access(app, os.X_OK):
        raise SystemExit(f"Runtime not executable: {app}")
    manifest = json.loads(manifest_path.read_text())
    rows = manifest["rows"]
    results = []
    with tempfile.TemporaryDirectory() as tmp:
        config = Path(tmp) / "vocabulary.toml"
        for number, row in enumerate(rows, 1):
            path = AUDIO / f"{row['id']}.wav"
            if not path.is_file():
                raise SystemExit(f"Missing prepared audio {path}; run prepare first.")
            if digest(path.read_bytes()) != row["sha256"]:
                raise SystemExit(f"Changed prepared audio {path}")
            runs = {}
            if row["category"] in ("clean", "noisy", "conversational", "technical"):
                for mode in ("fast", "accurate"):
                    runs[mode] = measure(app, path, mode)
                if row["category"] == "technical" and row["terms"]:
                    config.write_text(
                        "[context]\nterms = " + json.dumps(row["terms"]) + "\n"
                    )
                    context_run = measure(app, path, "accurate", config)
                    context_run["terms"] = row["terms"]
                    context_run["word_preserved"] = words(context_run["stdout"]) == words(
                        runs["accurate"]["stdout"]
                    )
                    context_run["changed"] = context_run["stdout"] != runs["accurate"]["stdout"]
                    runs["context_accurate"] = context_run
            else:
                runs["accurate"] = measure(app, path, "accurate")
            result = {
                "id": row["id"],
                "category": row["category"],
                "subcategory": row["subcategory"],
                "duration_s": row["duration_s"],
                "expected": row["expected"],
                "sha256": row["sha256"],
                "text": row["text"],
                "terms": row["terms"],
                "source": row["source"],
                "runs": runs,
            }
            results.append(result)
            print(f"{number}/{len(rows)} {row['category']} {row['id']}", file=sys.stderr)
    version = subprocess.check_output([str(app), "--version"], text=True).strip()
    commit = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True
    ).stdout.strip()
    dirty = subprocess.run(
        ["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True
    ).stdout.strip()
    cpu_model = ""
    for line in Path("/proc/cpuinfo").read_text().splitlines():
        if line.startswith("model name"):
            cpu_model = line.split(":", 1)[1].strip()
            break
    models_manifest = ROOT / "runtime/models.sha256"
    document = {
        "schema": 1,
        "generated_by": "quality/evidence.py run",
        "metadata": {
            "date": "2026-12-31",
            "runtime_version": version,
            "runtime_commit": commit,
            "working_tree_dirty_at_run": bool(dirty),
            "runtime_sha256": digest(app.read_bytes()),
            "models_manifest_sha256": digest(models_manifest.read_bytes())
            if models_manifest.is_file()
            else None,
            "cpu_model": cpu_model,
            "npu": "Intel NPU",
            "app": str(app),
            "manifest_sha256": digest(manifest_path.read_bytes()),
            "fixtures": manifest["sources"],
            "method": {
                "mode": "file CLI, --raw, float32 16 kHz mono fixture audio",
                "latency": "wall time around CLI invocation; not desktop release-to-output",
                "text_metric": "casefolded/punctuation-stripped WER via quality/voting.py",
                "term_metric": "contiguous normalized target-term phrase present in hypothesis",
                "context": "per-clip oracle target_terms in explicit [context] terms, guarded selection only",
                "limitations": [
                    "Technical fixture is one speaker, quiet indoor, read technical sentences; not representative of all accents or agent-directed speech.",
                    "No TinyASR comparison in this pass; page comparison remains unmeasured here.",
                    "Latency is cold file CLI, not capture release-to-output or desktop typing.",
                    "Oracle hotwords use each clip's reference terms, an upper-bound mechanism check rather than a realistic vocabulary extraction test.",
                    "Boundary fixtures are speech fragments and record observed accept/reject; 150 s long fixture tests the documented 120 s limit.",
                ],
            },
        },
        "summary": summarize(results),
        "rows": results,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(document, indent=2) + "\n")
    print(f"Wrote {out_path}")


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("prepare")
    runner = sub.add_parser("run")
    runner.add_argument("--app", default="lulabye")
    runner.add_argument("--manifest", type=Path, default=MANIFEST)
    runner.add_argument("--out", type=Path, required=True)
    runner.add_argument("--force", action="store_true")
    args = parser.parse_args()
    if args.command == "prepare":
        prepare()
    else:
        run(args.app, args.manifest, args.out, args.force)


if __name__ == "__main__":
    main()
