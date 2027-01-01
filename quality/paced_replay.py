"""Paced replay for capture latency work: streams WAV samples at recording pace.

This is a variant of quality/resources.py for evaluating H2 streaming
integration. Both builds run the real runtime driver/workers with a stub
recorder that writes PCM progressively to the capture memfd, sleeps at the
requested simulation speed, then marks release and signals readiness.
"""

import argparse
import hashlib
import json
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
import wave
from pathlib import Path

from resources import base, cpu, fixture, memory, pcm, public_files

RECORDER = """#!/usr/bin/python3 -ISB
import os, sys, time
speed = float({speed!r})
with open("samples", "rb") as f:
    data = f.read()
step = 6400  # 100 ms of mono f32 at 16 kHz
start = time.monotonic()
pos = 0
while pos < len(data):
    end = min(pos + step, len(data))
    os.write(1, data[pos:end])
    pos = end
    target = start + (pos / 4 / 16000) / speed
    delay = target - time.monotonic()
    if delay > 0:
        time.sleep(delay)
with open("release", "w") as f:
    f.write(str(time.monotonic_ns()))
os.write(2, b"R")
assert os.read(0, 1) == b""
"""


def paced_driver(app, directory, speed):
    directory.mkdir()
    for path in app.resolve().parent.iterdir():
        if path.name == "driver":
            shutil.copy2(path, directory / "driver")
        elif path.name not in ("record", "wl-copy"):
            (directory / path.name).symlink_to(path.resolve())
    (directory / "wl-copy").symlink_to("/usr/bin/cat")
    recorder = directory / "record"
    recorder.write_text(RECORDER.format(speed=speed))
    recorder.chmod(0o700)
    return directory / "driver"


def measure(app, path, mode):
    env = {k: v for k, v in os.environ.items() if not k.startswith("LULABYE_")}
    env["LULABYE_NO_DUST"] = "1"
    env["PATH"] = str(app.parent)
    release = app.parent / "release"
    release.unlink(missing_ok=True)
    command = [app, "hold", "--mode", mode]
    peak = private = held = pre_release = pre_release_anon = 0
    before = cpu()
    start = time.monotonic_ns()
    with subprocess.Popen(
        command, cwd=app.parent, env=env, stdout=subprocess.PIPE
    ) as proc:
        while proc.poll() is None:
            pss, anon = memory(proc.pid)
            peak = max(peak, pss)
            private = max(private, anon)
            elapsed = time.monotonic_ns() - start
            if elapsed < 380_000_000:
                held = pss
            if release.exists():
                pre_release = max(pre_release, pss)
                pre_release_anon = max(pre_release_anon, anon)
            if elapsed > 180_000_000_000:
                proc.kill()
                raise TimeoutError(str(path))
            time.sleep(0.004)
        end = time.monotonic_ns()
        output = proc.communicate()[0].rstrip(b"\n")
        if proc.returncode or not output:
            raise RuntimeError(f"Transcription failed for {path} with {app}")
    used = cpu() - before
    if not release.exists():
        raise RuntimeError(f"Recorder did not mark release for {path}")
    release_ns = int(release.read_text())
    return dict(
        clip=path.stem,
        digest=hashlib.sha256(output).hexdigest(),
        release_to_output_ms=round((end - release_ns) / 1e6, 2),
        recording_ms=round((release_ns - start) / 1e6, 2),
        total_ms=round((end - start) / 1e6, 2),
        cpu_ms=round(used * 1000, 2),
        peak_mb=round(peak * 0.001024, 2),
        anon_mb=round(private * 0.001024, 2),
        held_mb=round(held * 0.001024, 2),
        pre_release_mb=round(pre_release * 0.001024, 2),
        pre_release_anon_mb=round(pre_release_anon * 0.001024, 2),
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("--mode", choices=["accurate", "fast"], default="accurate")
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--speed", type=float, default=1.0,
                        help="Recording simulation speed multiplier (1.0 = real time)")
    parser.add_argument("--manifest", choices=["holdout", "validation", "fresh", "long", "all"])
    parser.add_argument("--log", type=Path, required=True)
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()
    if args.speed <= 0:
        parser.error("--speed must be positive")
    if args.manifest == "long":
        files = [base / "long.wav"]
    elif args.manifest == "all":
        files = []
        for subset in ("", "extra-", "fresh-", "stress-"):
            for prefix in ("", "validation-"):
                manifest = base / (prefix + subset + "manifest.json")
                files.extend(fixture(r) for r in json.loads(manifest.read_text()))
        files.extend(
            fixture(r) for r in json.loads((base / "holdout-manifest.json").read_text())
        )
    elif args.manifest:
        name = base / (args.manifest + "-manifest.json")
        files = [fixture(row) for row in json.loads(name.read_text())]
    else:
        files = list(public_files())
    if args.limit:
        files = files[: args.limit]
    results = [[], []]
    with tempfile.TemporaryDirectory() as tmp, args.log.open("x", buffering=1) as log:
        apps = [paced_driver(path.resolve(), Path(tmp) / str(i), args.speed)
                for i, path in enumerate((args.before, args.after))]
        for rep in range(args.repeat):
            for idx, path in enumerate(files):
                samples = pcm(path)
                for app in apps:
                    (app.parent / "samples").write_bytes(samples)
                first = (idx + rep) % 2
                for i in (first, 1 - first):
                    result = measure(apps[i], path, args.mode)
                    log.write(json.dumps(dict(build=i, **result)) + "\n")
                    results[i].append(result)
                if results[0][-1]["digest"] != results[1][-1]["digest"]:
                    raise ValueError(f"Transcript mismatch on {path}")
    for build, rows in zip(("before", "after"), results):
        print(build, len(rows), {
            key: round(statistics.median(r[key] for r in rows), 2)
            for key in (
                "recording_ms",
                "release_to_output_ms",
                "total_ms",
                "cpu_ms",
                "peak_mb",
                "anon_mb",
                "held_mb",
                "pre_release_mb",
                "pre_release_anon_mb",
            )
        })


if __name__ == "__main__":
    sys.exit(main())
