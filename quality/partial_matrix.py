"""Full paired capture matrix with partial off/on.

Uses the same replay driver/measurement as quality/resources.py, alternating
partial-off and partial-on per fixture and assessing G002/G003 limits.
"""

import argparse
import datetime
import json
import os
from pathlib import Path
import sys
import tempfile
import time

from resources import base, fixture, measure, pcm, replay_driver
from budgets import assess

ROOT = Path(__file__).resolve().parents[1]
GOALS = (ROOT / ".agents/goals.md").read_text()


def files_for_all():
    files = []
    for subset in ("", "extra-", "fresh-", "stress-"):
        for prefix in ("", "validation-"):
            manifest = base / (prefix + subset + "manifest.json")
            files.extend(fixture(r) for r in json.loads(manifest.read_text()))
    files.extend(fixture(r) for r in json.loads((base / "holdout-manifest.json").read_text()))
    return files


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--runtime", type=Path, default=Path(".build/lulabye/usr/lib/lulabye/lulabye"))
    parser.add_argument("--out", type=Path, default=Path("quality/evidence/partial-matrix-results.json"))
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--long-repeats", type=int, default=10)
    parser.add_argument("--mode", choices=["accurate", "fast"], default="accurate")
    args = parser.parse_args()
    runtime = args.runtime.resolve()
    clips = files_for_all()
    if args.limit:
        clips = clips[: args.limit]
    long_clips = [base / "long.wav"]
    print(f"fixtures short={len(clips)} long_repeats={args.long_repeats} mode={args.mode}", flush=True)
    with tempfile.TemporaryDirectory(dir=ROOT / ".build/tmp") as tmp:
        drivers = {
            "off": replay_driver(runtime, Path(tmp) / "off"),
            "on": replay_driver(runtime, Path(tmp) / "on"),
        }
        results = {"off": [], "on": []}
        mismatches = 0
        start = time.monotonic()

        def run_pair(path, rep):
            nonlocal mismatches
            samples = pcm(path)
            for driver in drivers.values():
                (driver.parent / "samples").write_bytes(samples)
            order = ("off", "on") if (rep % 2 == 0) else ("on", "off")
            pair = {}
            for key in order:
                if key == "off":
                    os.environ["LULABYE_PARTIAL"] = "0"
                else:
                    os.environ.pop("LULABYE_PARTIAL", None)
                result = measure(drivers[key], path, args.mode, True)
                pair[key] = result
                results[key].append(result)
            if pair["off"]["digest"] != pair["on"]["digest"]:
                mismatches += 1
                print(f"TRANSCRIPT MISMATCH {path.name}", flush=True)

        for index, path in enumerate(clips):
            run_pair(path, index)
            if (index + 1) % 50 == 0:
                elapsed = time.monotonic() - start
                print(f"short {index + 1}/{len(clips)} elapsed={elapsed:.1f}s", flush=True)
        long_results = {"off": [], "on": []}
        for repeat in range(args.long_repeats):
            samples = pcm(long_clips[0])
            for driver in drivers.values():
                (driver.parent / "samples").write_bytes(samples)
            order = ("off", "on") if repeat % 2 == 0 else ("on", "off")
            pair = {}
            for key in order:
                if key == "off":
                    os.environ["LULABYE_PARTIAL"] = "0"
                else:
                    os.environ.pop("LULABYE_PARTIAL", None)
                result = measure(drivers[key], long_clips[0], args.mode, True)
                pair[key] = result
                long_results[key].append(result)
            if pair["off"]["digest"] != pair["on"]["digest"]:
                mismatches += 1
                print("TRANSCRIPT MISMATCH long.wav", flush=True)
        os.environ.pop("LULABYE_PARTIAL", None)

    profile = Path("/sys/firmware/acpi/platform_profile")
    governor = Path("/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor")
    summary = {"metadata": {
        "date": datetime.date.today().isoformat(),
        "runtime": str(runtime),
        "mode": args.mode,
        "short_clips": len(clips) if not args.limit else len(clips),
        "long_repeats": args.long_repeats,
        "long_pairs": args.long_repeats,
        "elapsed_s": round(time.monotonic() - start, 1),
        "transcript_mismatches": mismatches,
        "platform_profile": profile.read_text().strip() if profile.exists() else "unknown",
        "cpu0_governor": governor.read_text().strip() if governor.exists() else "unknown",
    }, "modes": {}}
    for key in ("off", "on"):
        short = results[key]
        long = long_results[key]
        breaches = assess(short, long, GOALS)
        times = sorted(r["wall_ms"] for r in short)
        summary["modes"][key] = {
            "breaches": breaches,
            "metrics": {
                "short_clips": len(short),
                "long_pairs": len(long),
                "peak_pss_mb": round(sorted(r["peak_mb"] for r in short)[len(short)//2], 2),
                "peak_anon_mb": round(sorted(r["anon_mb"] for r in short)[len(short)//2], 2),
                "preload_pss_mb": round(sorted(r["held_mb"] for r in short)[len(short)//2], 2),
                "cpu_ms": round(sorted(r["cpu_ms"] for r in short)[len(short)//2], 2),
                "wall_ms": round(times[len(times)//2], 2),
                "wall_p95_ms": round(times[max(0, int(0.95 * len(times) + 0.999) - 1)], 2),
                "long_peak_pss_mb": round(sorted(r["peak_mb"] for r in long)[len(long)//2], 2),
                "long_cpu_ms": round(sorted(r["cpu_ms"] for r in long)[len(long)//2], 2),
                "long_wall_ms": round(sorted(r["wall_ms"] for r in long)[len(long)//2], 2),
            },
        }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2), flush=True)


if __name__ == "__main__":
    main()
