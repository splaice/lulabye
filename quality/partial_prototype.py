"""Paced opt-in NPU partial-worker prototype measurements."""

import argparse
from array import array
import json
import os
from pathlib import Path
import re
import select
import shutil
import struct
import subprocess
import tempfile
import time
import wave

ROOT = Path(__file__).resolve().parents[1]
AUDIO = Path(".build/quality/evidence/audio")
MANIFEST = Path("quality/evidence/manifest.json")
OUT = Path("quality/evidence/partial-prototype-results.json")
CLK = os.sysconf(os.sysconf_names["SC_CLK_TCK"])


def memory(pid):
    root = Path("/proc") / str(pid)
    try:
        rollup = (root / "smaps_rollup").read_text()
        pss = int(rollup.split("\nPss:")[1].split()[0])
        anon = int(rollup.split("\nPss_Anon:")[1].split()[0])
        stat = (root / "stat").read_text().split()
        ticks = int(stat[13]) + int(stat[14])
        return pss, anon, ticks
    except (OSError, IndexError, ValueError):
        return 0, 0, 0


def pcm_f32(path):
    with wave.open(str(path)) as w:
        assert (w.getframerate(), w.getnchannels(), w.getsampwidth()) == (16000, 1, 2)
        raw = w.readframes(w.getnframes())
    samples = array("h", raw)
    return array("f", (x / 32768 for x in samples)).tobytes(), len(samples) / 16000


def setup_worker(tmp):
    folder = tmp / "partial"
    folder.mkdir(parents=True, exist_ok=True)
    shutil.copy2(".build/runtime-partial", folder / "worker")
    for name in ("stage0.blob", "stage1.blob", "tokens.txt"):
        src = (Path(".build/quality/fastconformer") / name).resolve()
        link = folder / name
        if not link.exists():
            link.symlink_to(src)
    return folder / "worker"


def run_partial(worker, pcm, duration, step=None, minimum=None, window=None, feedback=0.0):
    env = {k: v for k, v in os.environ.items() if not k.startswith("LULABYE_")}
    if step is not None:
        env["LULABYE_PARTIAL_STEP"] = str(step)
    if minimum is not None:
        env["LULABYE_PARTIAL_MIN"] = str(minimum)
    if window is not None:
        env["LULABYE_PARTIAL_WINDOW"] = str(window)
    proc = subprocess.Popen(
        [str(worker)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, env=env,
    )
    os.set_blocking(proc.stdout.fileno(), False)
    lines = []
    peak = anon_peak = 0
    start = time.monotonic()
    # 20 ms real-time feed chunks, matching capture cadence.
    chunk_bytes = int(16000 * 0.02) * 4
    pos = 0
    pending = b""
    while pos < len(pcm):
        end = min(pos + chunk_bytes, len(pcm))
        try:
            proc.stdin.write(pcm[pos:end])
            proc.stdin.flush()
        except BrokenPipeError:
            break
        pos = end
        while True:
            r, _, _ = select.select([proc.stdout], [], [], 0)
            if not r:
                break
            data = proc.stdout.read() or b""
            if not data:
                break
            pending += data
            while b"\n" in pending:
                line, pending = pending.split(b"\n", 1)
                text = line.decode("utf-8", "replace")
                if text.startswith("partial "):
                    lines.append((round((time.monotonic() - start) * 1000, 1), text[8:]))
        pss, anon, _ = memory(proc.pid)
        peak = max(peak, pss)
        anon_peak = max(anon_peak, anon)
        target = start + (pos / 4 / 16000)
        delay = target - time.monotonic()
        if delay > 0:
            time.sleep(delay)
    try:
        proc.stdin.close()
    except OSError:
        pass
    while proc.poll() is None:
        pss, anon, _ = memory(proc.pid)
        peak = max(peak, pss)
        anon_peak = max(anon_peak, anon)
        time.sleep(0.002)
    out = proc.stdout.read() or b""
    err = proc.stderr.read() or b""
    pending += out
    for line in pending.split(b"\n"):
        if line.startswith(b"partial "):
            lines.append((round((time.monotonic() - start) * 1000, 1),
                          line[8:].decode("utf-8", "replace")))
    match = re.search(rb"Peak RSS ([0-9.]+) MB", err)
    rss = float(match.group(1)) if match else 0.0
    return {
        "duration_s": round(duration, 2),
        "first_partial_ms": lines[0][0] if lines else None,
        "first_text": lines[0][1] if lines else None,
        "last_text": lines[-1][1] if lines else None,
        "updates": len(lines),
        "peak_rss_mb": round(rss, 2),
        "peak_pss_mb": round(peak * 0.001024, 2),
        "peak_anon_mb": round(anon_peak * 0.001024, 2),
        "lines": lines,
        "returncode": proc.returncode,
    }


def warm_plan(frames):
    return b"\x03" + struct.pack("<QQ", 0, frames)


def concurrency(runtime, worker, clip, pcm, duration, frames, with_partial):
    env = {k: v for k, v in os.environ.items() if not k.startswith("LULABYE_")}
    partial = None
    if with_partial:
        partial = subprocess.Popen(
            [str(worker)], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, env=env,
        )
    fast = runtime / "fastconformer/warm"
    para = runtime / "parakeet/warm"
    p1 = subprocess.Popen([str(fast), str(clip)], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env)
    p2 = subprocess.Popen([str(para), str(clip)], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env)
    time.sleep(0.55)
    processes = [p for p in (partial, p1, p2) if p]
    preload = 0
    for p in processes:
        pss, _, _ = memory(p.pid)
        preload = max(preload, pss)
    peak = preload
    anon_peak = 0
    if partial:
        partial.stdin.write(pcm)
        partial.stdin.flush()
        partial.stdin.close()
        while partial.poll() is None:
            total = 0
            for p in processes:
                pss, anon, _ = memory(p.pid)
                total += pss
                anon_peak = max(anon_peak, anon)
            peak = max(peak, total)
            time.sleep(0.002)
        partial.wait()
    else:
        time.sleep(0.05)
    # Kill partial before final decode: matches short capture where recording
    # partial ends at release before final authoritative decode.
    if partial and partial.poll() is None:
        partial.kill()
        partial.wait()
    start = time.monotonic_ns()
    plan = warm_plan(frames)
    for p in (p1, p2):
        p.stdin.write(plan)
        p.stdin.flush()
        p.stdin.close()
    while p1.poll() is None or p2.poll() is None:
        total = 0
        for p in (p1, p2):
            pss, anon, _ = memory(p.pid)
            total += pss
            anon_peak = max(anon_peak, anon)
        peak = max(peak, total)
        time.sleep(0.002)
    wall = (time.monotonic_ns() - start) / 1e6
    for p in (p1, p2):
        out = p.stdout.read()
        if not out.strip():
            raise RuntimeError("final worker failed")
    return {
        "with_partial": with_partial,
        "preload_pss_mb": round(preload * 0.001024, 2),
        "final_wall_ms": round(wall, 2),
        "peak_pss_mb": round(peak * 0.001024, 2),
        "peak_anon_mb": round(anon_peak * 0.001024, 2),
    }

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--runtime", type=Path, default=Path(".build/lulabye/usr/lib/lulabye"))
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--limit", type=int, default=8)
    args = parser.parse_args()
    runtime = args.runtime.resolve()
    manifest = json.loads(MANIFEST.read_text())["rows"]
    selected = []
    for category in ("clean", "noisy", "conversational", "technical"):
        rows = [r for r in manifest if r["category"] == category]
        take = 2 if category in ("clean", "technical") else 1
        selected.extend(rows[:take])
    selected = selected[: args.limit]
    (ROOT / ".build/tmp").mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT / ".build/tmp") as tmp:
        worker = setup_worker(Path(tmp))
        results = []
        for row in selected:
            path = AUDIO / f"{row['id']}.wav"
            pcm, duration = pcm_f32(path)
            item = run_partial(worker, pcm, duration)
            item["id"] = row["id"]
            item["category"] = row["category"]
            from vad import words, errors
            ref = words(row["text"])
            hyp = words(item["last_text"] or "")
            item["last_word_errors"] = errors(ref, hyp)
            item["reference_words"] = len(ref)
            results.append(item)
            print(
                f"{row['id']} {duration:.1f}s first={item['first_partial_ms']}ms "
                f"updates={item['updates']} rss={item['peak_rss_mb']}MB",
                flush=True,
            )
        # Step/min cadence tradeoff on the first technical clip.
        tech = next(r for r in selected if r["category"] == "technical")
        path = AUDIO / f"{tech['id']}.wav"
        pcm, duration = pcm_f32(path)
        steps = []
        for step_ms in (125, 250, 500):
            samples = int(16000 * step_ms / 1000)
            item = run_partial(worker, pcm, duration, step=samples, minimum=samples)
            steps.append({
                "step_ms": step_ms,
                "first_partial_ms": item["first_partial_ms"],
                "updates": item["updates"],
                "peak_rss_mb": item["peak_rss_mb"],
                "peak_pss_mb": item["peak_pss_mb"],
                "last_text": item["last_text"],
            })
        # Concurrent final workers with/without partial resident.
        clean = next(r for r in selected if r["category"] == "clean")
        cpath = AUDIO / f"{clean['id']}.wav"
        cpcm, cduration = pcm_f32(cpath)
        with wave.open(str(cpath)) as w:
            cframes = w.getnframes()
        # Warm model page cache and NPU before repeated paired measurements.
        concurrency(runtime, worker, cpath, cpcm, cduration, cframes, False)
        runs = []
        for rep in range(3):
            for with_partial in ((False, True) if rep % 2 == 0 else (True, False)):
                runs.append(concurrency(runtime, worker, cpath, cpcm, cduration,
                                        cframes, with_partial))
        concurrent = []
        for with_partial in (False, True):
            subset = [r for r in runs if r["with_partial"] == with_partial]
            concurrent.append({
                "with_partial": with_partial,
                "preload_pss_mb": round(sorted(r["preload_pss_mb"] for r in subset)[1], 2),
                "final_wall_ms": round(sorted(r["final_wall_ms"] for r in subset)[1], 2),
                "peak_pss_mb": round(sorted(r["peak_pss_mb"] for r in subset)[1], 2),
                "peak_anon_mb": round(sorted(r["peak_anon_mb"] for r in subset)[1], 2),
                "runs": subset,
            })
    document = {
        "schema": 1,
        "generated_by": "quality/partial_prototype.py",
        "metadata": {
            "date": "2026-12-31",
            "device": "Intel NPU",
            "worker": "FastConformer stage0+stage1 resident, rolling prefix/sliding window",
            "defaults": {"step_samples": 4000, "min_samples": 4000, "window_samples": 128000},
            "method": {
                "feeding": "20 ms real-time PCM chunks over stdin; timestamps from feed start",
                "text": "raw greedy CTC output at each update; last partial compared to reference",
                "limits": [
                    "Prototype is standalone and opt-in; no driver/animation integration yet.",
                    "Partial text is local rolling-window greedy output, not final voted transcript.",
                    "Timing includes first graph load before stdin; production would preload.",
                ],
            },
        },
        "clips": results,
        "step_variants": steps,
        "concurrency": concurrent,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(document, indent=2) + "\n")
    print(json.dumps({
        "clips": [
            {k: r[k] for k in ("id", "category", "duration_s", "first_partial_ms",
                               "updates", "peak_rss_mb", "peak_pss_mb", "last_word_errors")}
            for r in results
        ],
        "steps": steps,
        "concurrency": concurrent,
    }, indent=2))


if __name__ == "__main__":
    main()
