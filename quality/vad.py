"""Silero VAD NPU prototype and public-fixture evaluation.

Not production runtime code. Uses the local OpenVINO SDK, a pinned public
Silero VAD model and the public fixture matrix from quality/evidence.py.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
import tempfile
import wave

ROOT = Path(__file__).resolve().parents[1]
BASE = Path(".build/quality")
VAD_DIR = BASE / "vad"
EVIDENCE_AUDIO = BASE / "evidence/audio"
MANIFEST = Path("quality/evidence/manifest.json")
OUT = Path("quality/evidence/vad-results.json")
SDK = ROOT / "sdk"
SILERO_REV = "446da2ad95fc90d67a3b12e12ea3f5410b9b3ec4"
SILERO_URL = (
    "https://raw.githubusercontent.com/snakers4/silero-vad/"
    f"{SILERO_REV}/src/silero_vad/data/silero_vad.onnx"
)
SILERO_SHA = "f6f4407b41e05e277e7f5cfd9b9ae957b1dfe763c6076a934734c0b448e09b31"
WINDOW = 512
CONTEXT = 64
THRESHOLD = 0.5
MIN_SPEECH_FRAMES = 2
MIN_PAUSE_FRAMES = 8  # ~256 ms of silence separates speech segments


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def ensure_openvino_runtime():
    lib = SDK / "runtime/lib/intel64"
    tbb = SDK / "runtime/3rdparty/tbb/lib"
    if lib.is_dir():
        current = os.environ.get("LD_LIBRARY_PATH", "")
        if str(lib) not in current.split(":"):
            env = os.environ.copy()
            env["LD_LIBRARY_PATH"] = f"{lib}:{tbb}" + (
                f":{current}" if current else ""
            )
            os.execvpe(sys.executable, [sys.executable, *sys.argv], env)
    python = SDK / "python"
    if python.is_dir() and str(python) not in sys.path:
        sys.path.insert(0, str(python))


def prepare_graph():
    VAD_DIR.mkdir(parents=True, exist_ok=True)
    source = VAD_DIR / "silero_vad.onnx"
    if not source.is_file():
        tmp = source.with_suffix(".partial")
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
                SILERO_URL,
                "-o",
                str(tmp),
            ],
            check=True,
        )
        tmp.replace(source)
    if digest(source) != SILERO_SHA:
        raise SystemExit("Silero VAD model SHA-256 mismatch")
    target = VAD_DIR / "silero_vad_16k.onnx"
    import onnx
    from onnx import TensorProto, helper

    model = onnx.load(source)
    if_node = next(node for node in model.graph.node if node.op_type == "If")
    branch = next(
        attr.g for attr in if_node.attribute if attr.name == "then_branch"
    )
    nodes = []
    for node in branch.node:
        copy = onnx.NodeProto()
        copy.CopyFrom(node)
        for index, output in enumerate(copy.output):
            if output == "16k/output":
                copy.output[index] = "output"
            elif output == "16k/stateN":
                copy.output[index] = "stateN"
        nodes.append(copy)
    graph = helper.make_graph(
        nodes,
        "silero_vad_16k",
        [
            helper.make_tensor_value_info(
                "input", TensorProto.FLOAT, ["batch", "n"]
            ),
            helper.make_tensor_value_info(
                "state", TensorProto.FLOAT, [2, "batch", 128]
            ),
        ],
        [
            helper.make_tensor_value_info(
                "output", TensorProto.FLOAT, ["batch", 1]
            ),
            helper.make_tensor_value_info(
                "stateN", TensorProto.FLOAT, [2, "batch", 128]
            ),
        ],
        initializer=list(branch.initializer),
        value_info=list(branch.value_info),
    )
    extracted = helper.make_model(
        graph,
        opset_imports=list(model.opset_import),
        producer_name="lulabye-vad-prototype",
    )
    extracted.ir_version = model.ir_version
    onnx.checker.check_model(extracted)
    onnx.save(extracted, target)
    return target


def load_compiled(graph, device):
    ensure_openvino_runtime()
    import openvino as ov

    core = ov.Core()
    if device not in core.available_devices:
        raise SystemExit(f"Device {device} not available: {core.available_devices}")
    model = core.read_model(graph)
    model.reshape({"input": [1, WINDOW + CONTEXT], "state": [2, 1, 128]})
    return core.compile_model(model, device)


def read_pcm(path):
    with wave.open(str(path), "rb") as handle:
        if (
            handle.getframerate(),
            handle.getnchannels(),
            handle.getsampwidth(),
        ) != (16000, 1, 2):
            raise ValueError(f"Expected mono 16 kHz PCM16 in {path}")
        return handle.readframes(handle.getnframes())


def write_wav(path, raw):
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as handle:
        handle.setparams((1, 2, 16000, 0, "NONE", ""))
        handle.writeframes(raw)


def probabilities(compiled, pcm16):
    import numpy as np

    audio = np.frombuffer(pcm16, dtype="<i2").astype(np.float32) / 32768.0
    if len(audio) == 0:
        return []
    request = compiled.create_infer_request()
    state = np.zeros((2, 1, 128), dtype=np.float32)
    context = np.zeros(CONTEXT, dtype=np.float32)
    output = []
    for start in range(0, len(audio), WINDOW):
        chunk = audio[start : start + WINDOW]
        if len(chunk) < WINDOW:
            chunk = np.pad(chunk, (0, WINDOW - len(chunk)))
        joined = np.concatenate([context, chunk])[None, :].astype(np.float32)
        result = request.infer({"input": joined, "state": state})
        state = result[compiled.output("stateN")]
        output.append(float(result[compiled.output("output")][0, 0]))
        context = joined[0, -CONTEXT:]
    return output


def active_runs(probs, threshold=THRESHOLD, min_frames=MIN_SPEECH_FRAMES):
    runs = []
    start = None
    for index, value in enumerate(probs):
        if value >= threshold:
            if start is None:
                start = index
        elif start is not None:
            if index - start >= min_frames:
                runs.append([start, index])
            start = None
    if start is not None and len(probs) - start >= min_frames:
        runs.append([start, len(probs)])
    merged = []
    for run in runs:
        if merged and run[0] - merged[-1][1] < MIN_PAUSE_FRAMES:
            merged[-1][1] = run[1]
        else:
            merged.append(run)
    return merged


def trim_bounds(runs, total_samples, pad_samples=4000):
    if not runs:
        return None
    start = max(0, runs[0][0] * WINDOW - pad_samples)
    end = min(total_samples, runs[-1][1] * WINDOW + pad_samples)
    if end <= start:
        return None
    return start, end


def conservative_trim_bounds(
    runs, total_samples, pad_samples=8000, edge_samples=16000
):
    """Trim only long leading/trailing silence, leaving short margins intact."""
    if not runs:
        return None
    first = runs[0][0] * WINDOW
    last = runs[-1][1] * WINDOW
    start = max(0, first - pad_samples) if first >= edge_samples else 0
    end = min(total_samples, last + pad_samples) if total_samples - last >= edge_samples else total_samples
    if end <= start:
        return None
    return start, end


def segment_bounds(runs, total_samples, pad_samples=1600):
    """Turn active runs into non-overlapping segments padded into pauses."""
    segments = []
    for start_frame, end_frame in runs:
        start = max(0, start_frame * WINDOW - pad_samples)
        end = min(total_samples, end_frame * WINDOW + pad_samples)
        if segments and start <= segments[-1][1]:
            segments[-1] = (segments[-1][0], max(segments[-1][1], end))
        else:
            segments.append((start, end))
    return segments


def energy_cut_length(samples):
    length = len(samples)
    if length <= 128000:
        return length
    tail = length - 4000
    start = min(128000, tail)
    def energy(end):
        return sum(x * x for x in samples[end - 960 : end])
    best_end = start
    best_energy = energy(start)
    end = start - 160
    while end > 96000:
        value = energy(end)
        if value < best_energy:
            best_energy = value
            best_end = end
        end -= 160
    return best_end - 480


def energy_chunks(samples):
    chunks = []
    pos = 0
    while pos < len(samples):
        size = energy_cut_length(samples[pos:])
        chunks.append(size)
        pos += size
    return chunks


def make_noise_only():
    import numpy as np

    folder = VAD_DIR / "noise"
    folder.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(20261231)
    samples = 16000 * 3
    specs = {
        "noise-white-low": (rng.normal(0, 1, samples) * 0.003).astype(np.float32),
        "noise-white-mid": (rng.normal(0, 1, samples) * 0.03).astype(np.float32),
        "noise-hum": (
            (0.02 * np.sin(2 * np.pi * 120 * np.arange(samples) / 16000)
             + 0.01 * np.sin(2 * np.pi * 240 * np.arange(samples) / 16000))
        ).astype(np.float32),
    }
    out = []
    for name, audio in specs.items():
        raw = (np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes()
        path = folder / f"{name}.wav"
        write_wav(path, raw)
        out.append((name, path, raw))
    return out


def words(text):
    import re

    return re.findall(r"[^\W_]+", text.casefold().replace("’", "").replace("'", ""))


def errors(ref, hyp):
    row = list(range(len(hyp) + 1))
    for i, item in enumerate(ref, 1):
        new = [i]
        for j, candidate in enumerate(hyp, 1):
            new.append(min(new[-1] + 1, row[j] + 1, row[j - 1] + (item != candidate)))
        row = new
    return row[-1]


def run_app(app, path, timeout=80):
    proc = subprocess.run(
        [str(app), "file", str(path), "--mode", "accurate", "--raw"],
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    return proc.returncode, proc.stdout.strip()


def percentile(values, fraction):
    values = sorted(values)
    if not values:
        return 0
    return values[max(0, int(fraction * len(values) + 0.999) - 1)]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--device", default="NPU")
    parser.add_argument("--app", default="lulabye")
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--skip-asr", action="store_true")
    args = parser.parse_args()
    graph = prepare_graph()
    compiled = load_compiled(graph, args.device)
    app = Path(shutil.which(args.app) or args.app)
    manifest = json.loads(MANIFEST.read_text())
    rows = []
    noise_only = make_noise_only()

    def evaluate(path, category, row_id=None):
        raw = read_pcm(path)
        probs = probabilities(compiled, raw)
        runs = active_runs(probs)
        bounds = trim_bounds(runs, len(raw) // 2)
        return {
            "id": row_id or path.stem,
            "category": category,
            "duration_s": round(len(raw) / 2 / 16000, 3),
            "max_prob": round(max(probs) if probs else 0.0, 4),
            "mean_prob": round(statistics.mean(probs) if probs else 0.0, 4),
            "frames": len(probs),
            "speech_frames": sum(p >= THRESHOLD for p in probs),
            "runs": len(runs),
            "first_speech_s": round(runs[0][0] * WINDOW / 16000, 3) if runs else None,
            "last_speech_s": round(runs[-1][1] * WINDOW / 16000, 3) if runs else None,
            "trim_start_s": round(bounds[0] / 16000, 3) if bounds else None,
            "trim_end_s": round(bounds[1] / 16000, 3) if bounds else None,
            "raw": raw,
            "runs_px": runs,
        }

    noise_folder = VAD_DIR / "noise"
    non_speech = []
    for name, path, raw in noise_only:
        result = evaluate(path, "noise-only", name)
        result["false_accept"] = bool(result["runs"])
        noise_only_result = {k: v for k, v in result.items() if k not in ("raw", "runs_px")}
        non_speech.append(noise_only_result)
    for row in manifest["rows"]:
        if row["category"] == "silence":
            result = evaluate(EVIDENCE_AUDIO / f"{row['id']}.wav", "silence", row["id"])
            result["false_accept"] = bool(result["runs"])
            non_speech.append({k: v for k, v in result.items() if k not in ("raw", "runs_px")})

    speech_categories = ("clean", "noisy", "conversational", "technical")
    speech_rows = {}
    asr_stats = {}
    with tempfile.TemporaryDirectory() as tmp:
        for row in manifest["rows"]:
            category = row["category"]
            if category not in speech_categories and category != "long":
                continue
            path = EVIDENCE_AUDIO / f"{row['id']}.wav"
            result = evaluate(path, category, row["id"])
            raw = result.pop("raw")
            runs = result.pop("runs_px")
            result["text"] = row["text"]
            if category == "long":
                import numpy as np

                samples = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
                result["energy_chunks"] = len(energy_chunks(samples))
                result["vad_segments"] = len(runs)
                result["segment_durations_s"] = [
                    round((end - start) * WINDOW / 16000, 3) for start, end in runs
                ]
                speech_rows[row["id"]] = result
                continue
            if not args.skip_asr:
                baseline_code, baseline = run_app(app, path)
                bounds = trim_bounds(runs, len(raw) // 2)
                if bounds is None:
                    result["asr"] = {
                        "baseline_code": baseline_code,
                        "trimmed_code": 1,
                        "vad_reject": True,
                        "word_changes": 0,
                        "release_errors": 0,
                    }
                else:
                    trimmed = Path(tmp) / f"{row['id']}.wav"
                    write_wav(trimmed, raw[bounds[0] * 2 : bounds[1] * 2])
                    trimmed_code, trimmed_text = run_app(app, trimmed)
                    ref = words(row["text"])
                    result["asr"] = {
                        "baseline_code": baseline_code,
                        "trimmed_code": trimmed_code,
                        "vad_reject": False,
                        "baseline_errors": errors(ref, words(baseline)),
                        "trimmed_errors": errors(ref, words(trimmed_text)),
                        "word_changes": int(words(baseline) != words(trimmed_text)),
                        "trimmed_s": round((bounds[1] - bounds[0]) / 16000, 3),
                        "text_changed": baseline != trimmed_text,
                    }
            speech_rows[row["id"]] = result

    summary = {"non_speech": {}, "speech": {}, "long": {}}
    false_accepts = sum(1 for row in non_speech if row["false_accept"])
    summary["non_speech"] = {
        "clips": len(non_speech),
        "false_accepts": false_accepts,
        "false_accept_rate": round(100 * false_accepts / max(1, len(non_speech)), 2),
        "max_prob": round(max(row["max_prob"] for row in non_speech), 4),
        "rows": non_speech,
    }
    for category in speech_categories:
        selected = [
            row for row in speech_rows.values() if row["category"] == category
        ]
        if not selected:
            continue
        entry = {
            "clips": len(selected),
            "duration_s": round(sum(row["duration_s"] for row in selected), 2),
            "vad_rejects": sum(1 for row in selected if row["runs"] == 0),
            "median_max_prob": round(
                statistics.median(row["max_prob"] for row in selected), 4
            ),
            "median_speech_frame_pct": round(
                100
                * statistics.median(
                    row["speech_frames"] / max(1, row["frames"]) for row in selected
                ),
                2,
            ),
            "median_leading_speech_s": round(
                statistics.median(
                    row["first_speech_s"] for row in selected if row["first_speech_s"] is not None
                )
                if any(row["first_speech_s"] is not None for row in selected)
                else 0,
                3,
            ),
        }
        if selected and "asr" in selected[0]:
            baseline_errors = sum(row["asr"].get("baseline_errors", 0) for row in selected)
            trimmed_errors = sum(row["asr"].get("trimmed_errors", 0) for row in selected)
            total_words = sum(len(words(row["text"])) for row in selected)
            entry.update(
                {
                    "baseline_errors": baseline_errors,
                    "trimmed_errors": trimmed_errors,
                    "baseline_wer_pct": round(100 * baseline_errors / max(1, total_words), 3),
                    "trimmed_wer_pct": round(100 * trimmed_errors / max(1, total_words), 3),
                    "word_changed_clips": sum(
                        row["asr"].get("word_changes", 0) for row in selected
                    ),
                    "vad_reject_clips": sum(
                        1 for row in selected if row["asr"].get("vad_reject")
                    ),
                }
            )
        summary["speech"][category] = entry
    for row in speech_rows.values():
        if row["category"] == "long":
            summary["long"][row["id"]] = {
                "duration_s": row["duration_s"],
                "energy_chunks": row["energy_chunks"],
                "vad_segments": row["vad_segments"],
                "segment_durations_s": row["segment_durations_s"],
                "first_speech_s": row["first_speech_s"],
                "last_speech_s": row["last_speech_s"],
            }

    document = {
        "schema": 1,
        "generated_by": "quality/vad.py",
        "metadata": {
            "date": "2026-12-31",
            "model": "Silero VAD",
            "repository": "https://github.com/snakers4/silero-vad",
            "revision": SILERO_REV,
            "model_sha256": SILERO_SHA,
            "license": "MIT",
            "device": args.device,
            "window_samples": WINDOW,
            "context_samples": CONTEXT,
            "threshold": THRESHOLD,
            "min_speech_frames": MIN_SPEECH_FRAMES,
            "min_pause_frames": MIN_PAUSE_FRAMES,
            "runtime": subprocess.check_output(
                [str(app), "--version"], text=True
            ).strip(),
            "app": str(app),
            "method": {
                "model_preparation": "extract the 16 kHz branch from the pinned ONNX model; fix input [1,576] and state [2,1,128]",
                "trim": "first active frame minus 0.25 s through last active frame plus 0.25 s",
                "false_accept": "a non-speech clip with any active run (>=2 frames at 0.5)",
                "asr": "installed Accurate runtime, --raw, original fixture vs VAD-trimmed WAV",
                "limitations": [
                    "Prototype evaluation only; no production driver/worker changes.",
                    "Synthetic noise-only probes are deterministic but not a broad noise corpus.",
                    "ASR comparison trims edges only; pause-splitting re-decode and paragraphing are not yet evaluated end to end.",
                    "Silero model source is pinned but production packaging/licensing changes are not made in this mandate.",
                ],
            },
        },
        "summary": summary,
        "rows": list(speech_rows.values()),
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(document, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
