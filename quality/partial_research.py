"""Measure NPU partial-text options 1/2 on public fixtures.

Standalone research harness: no production changes. Requires a prepared
runtime directory (default .build/lulabye/usr/lib/lulabye).
"""

import argparse
import json
import os
from pathlib import Path
import statistics
import struct
import subprocess
import tempfile
import time
import wave

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE_AUDIO = Path(".build/quality/evidence/audio")
CLIP = EVIDENCE_AUDIO / "clean-1995-1837-0018.wav"
LONG = EVIDENCE_AUDIO / "long-110s.wav"


def memory(pid):
    root = Path("/proc") / str(pid)
    try:
        children = (root / "task" / str(pid) / "children").read_text().split()
        rollup = (root / "smaps_rollup").read_text()
        pss = int(rollup.split("\nPss:")[1].split()[0])
        anon = int(rollup.split("\nPss_Anon:")[1].split()[0])
    except (OSError, IndexError):
        return 0, 0
    for child in children:
        total, private = memory(child)
        pss += total
        anon += private
    return pss, anon


def pcm16_frames(path):
    with wave.open(str(path)) as w:
        assert (w.getframerate(), w.getnchannels(), w.getsampwidth()) == (16000, 1, 2)
        return w.getnframes()


def write_wav(path, raw, channels=1, rate=16000, width=2):
    with wave.open(str(path), "wb") as w:
        w.setparams((channels, width, rate, 0, "NONE", ""))
        w.writeframes(raw)


def clip_pcm16(path, seconds=None):
    with wave.open(str(path)) as w:
        frames = w.readframes(w.getnframes() if seconds is None else int(seconds * 16000))
    return frames


def preload_pss(proc):
    # warm/vad workers import their graph before reading stdin.
    time.sleep(0.55)
    return memory(proc.pid)


def warm_run(runtime, clip, models):
    frames = pcm16_frames(clip)
    procs = []
    for model in models:
        warm = runtime / model / "warm"
        env = {k: v for k, v in os.environ.items() if not k.startswith("LULABYE_")}
        procs.append(
            subprocess.Popen(
                [str(warm), str(clip)],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                env=env,
            )
        )
    held = 0
    peak = 0
    anon_peak = 0
    for proc in procs:
        pss, anon = preload_pss(proc)
        held = max(held, pss)
        peak = max(peak, pss)
    plan = b"\x03" + struct.pack("<QQ", 0, frames)
    start = time.monotonic_ns()
    for proc in procs:
        proc.stdin.write(plan)
        proc.stdin.flush()
        proc.stdin.close()
    outputs = []
    while procs:
        for proc in list(procs):
            pss, anon = memory(proc.pid)
            peak = max(peak, pss)
            anon_peak = max(anon_peak, anon)
        for proc in list(procs):
            if proc.poll() is not None:
                outputs.append(proc.stdout.read())
                if proc.returncode != 0 or not outputs[-1].strip():
                    raise RuntimeError(f"warm worker failed: {proc.returncode}")
                procs.remove(proc)
        time.sleep(0.002)
    elapsed = (time.monotonic_ns() - start) / 1e6
    return {
        "workers": len(models),
        "models": list(models),
        "preload_pss_mb": round(held * 0.001024, 2),
        "peak_pss_mb": round(peak * 0.001024, 2),
        "peak_anon_mb": round(anon_peak * 0.001024, 2),
        "wall_ms": round(elapsed, 2),
    }


def preload_single(runtime, rel, args=()):
    path = runtime / rel
    env = {k: v for k, v in os.environ.items() if not k.startswith("LULABYE_")}
    proc = subprocess.Popen(
        [str(path), *args],
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        env=env,
    )
    pss, anon = preload_pss(proc)
    proc.kill()
    proc.wait()
    return {"worker": rel, "preload_pss_mb": round(pss * 0.001024, 2),
            "preload_anon_mb": round(anon * 0.001024, 2)}


def window_timings(runtime, repeats=3):
    worker = runtime / "fastconformer" / "worker"
    results = {}
    with tempfile.TemporaryDirectory(dir=ROOT / ".build/tmp") as tmp:
        for seconds in (0.261, 0.5, 1.0, 2.0, 4.0, 8.0):
            path = Path(tmp) / f"w{seconds}.wav"
            write_wav(path, clip_pcm16(CLIP, seconds))
            walls, s0, s1 = [], [], []
            for _ in range(repeats):
                env = {k: v for k, v in os.environ.items() if not k.startswith("LULABYE_")}
                env["LULABYE_PROFILE"] = "1"
                start = time.monotonic_ns()
                proc = subprocess.run(
                    [str(worker), "file", str(path), "--raw"],
                    capture_output=True,
                    env=env,
                    timeout=60,
                )
                walls.append((time.monotonic_ns() - start) / 1e6)
                if proc.returncode != 0:
                    raise RuntimeError("worker window failed")
                line = next(
                    l for l in proc.stderr.decode().splitlines() if l.startswith("Stage ms ")
                )
                parts = line.split()
                s0.append(float(parts[2]))
                s1.append(float(parts[3]))
            results[str(seconds)] = {
                "wall_ms": round(statistics.median(walls), 2),
                "stage0_ms": round(statistics.median(s0), 2),
                "stage1_ms": round(statistics.median(s1), 2),
            }
    return results


def streaming_chunk_stats(path):
    # Replicate the warm streaming chunker on a fixed 16 kHz PCM fixture.
    from vad import energy_cut_length
    import array

    pcm = clip_pcm16(path)
    samples = len(pcm) // 2
    audio = array.array("h", pcm)
    # Driver pump sends 64 KiB = 16384 sample chunks; stream_chunks triggers at 132000.
    pending = []
    chunks = []
    for offset in range(0, samples, 16384):
        pending.extend(audio[offset : min(offset + 16384, samples)])
        while len(pending) >= 132000:
            window = pending[:132000]
            size = energy_cut_length(window)
            if size == 0 or size > len(pending):
                raise RuntimeError("bad cut")
            chunks.append(size)
            pending = pending[size:]
    if pending:
        chunks.append(len(pending))
    first_complete_ms = round(132000 / 16000 * 1000, 1) if samples > 132000 else None
    return {
        "duration_s": round(samples / 16000, 2),
        "chunks": len(chunks),
        "first_chunk_samples": chunks[0] if chunks else 0,
        "first_chunk_complete_ms": first_complete_ms,
        "chunk_durations_s": [round(c / 16000, 2) for c in chunks],
    }

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--runtime", type=Path, default=Path(".build/lulabye/usr/lib/lulabye"))
    parser.add_argument("--out", type=Path, default=Path("quality/evidence/partial-research-results.json"))
    args = parser.parse_args()
    runtime = args.runtime.resolve()
    (ROOT / ".build/tmp").mkdir(parents=True, exist_ok=True)
    result = {
        "runtime": str(runtime),
        "clip": CLIP.name,
        "workers": [
            warm_run(runtime, CLIP, models)
            for models in (
                ("fastconformer",),
                ("fastconformer", "parakeet"),
                ("fastconformer", "parakeet", "fastconformer"),
            )
        ],
        "vad_preload": preload_single(runtime, "vad/worker", ("stream",)),
        "windows": window_timings(runtime),
        "stream_long": streaming_chunk_stats(LONG),
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
