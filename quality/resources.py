"""Alternate two local runtime builds on the same public WAVs. No desktop access."""

import argparse
from array import array
import hashlib
import json
import os
from pathlib import Path
import resource
import shutil
import statistics
import subprocess
import tempfile
import time
import wave

from score import base, fixture


def memory(pid):
    """Sample process-tree PSS and anonymous PSS in KiB, including living workers."""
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


def cpu():
    usage = resource.getrusage(resource.RUSAGE_CHILDREN)
    return usage.ru_utime + usage.ru_stime


def replay_driver(app, directory):
    # Keep the packaged driver and workers. Stub recording and clipboard delivery
    # inside a private directory. The only wl-copy on PATH is a link to cat.
    directory.mkdir()
    for path in app.resolve().parent.iterdir():
        if path.name == "driver":
            shutil.copy2(path, directory / "driver")
        elif path.name not in ("record", "wl-copy"):
            (directory / path.name).symlink_to(path.resolve())
    (directory / "wl-copy").symlink_to("/usr/bin/cat")
    recorder = directory / "record"
    recorder.write_text(
        """#!/usr/bin/python3 -ISB
import os, sys, time
time.sleep(0.4)
with open("samples", "rb") as f:
    sys.stdout.buffer.write(f.read())
    sys.stdout.buffer.flush()
with open("release", "w") as f:
    f.write(str(time.monotonic_ns()))
os.write(2, b"R")
assert os.read(0, 1) == b""
"""
    )
    recorder.chmod(0o700)
    return directory / "driver"


def pcm(path):
    with wave.open(str(path), "rb") as wav:
        if (wav.getframerate(), wav.getnchannels(), wav.getsampwidth()) != (16000, 1, 2):
            raise ValueError(f"Expected mono 16 kHz PCM16 in {path}")
        samples = array("h", wav.readframes(wav.getnframes()))
    return array("f", (x / 32768 for x in samples)).tobytes()


def measure(app, path, mode, replay):
    keep = {"LULABYE_PARTIAL", "LULABYE_PARTIAL_LOG"}
    env = {k: v for k, v in os.environ.items()
           if not k.startswith("LULABYE_") or k in keep}
    env["LULABYE_NO_DUST"] = "1"
    if replay:
        env["PATH"] = str(app.parent)
        command = [app, "hold"]
        release = app.parent / "release"
        release.unlink(missing_ok=True)
    else:
        command = [app, "file", path.resolve()]
    command.extend(["--mode", mode])
    peak = private = held = 0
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
            if replay and elapsed < 380_000_000:
                held = pss
            if elapsed > 60_000_000_000:
                proc.kill()
                raise TimeoutError(str(path))
            time.sleep(0.004)
        end = time.monotonic_ns()
        output = proc.communicate()[0].rstrip(b"\n")
        if proc.returncode or not output:
            raise RuntimeError(f"Transcription failed for {path} with {app}")
    used = cpu() - before
    if replay:
        start = int(release.read_text())
    return dict(
        clip=path.stem,
        digest=hashlib.sha256(output).hexdigest(),
        wall_ms=round((end - start) / 1e6, 2),
        cpu_ms=round(used * 1000, 2),
        peak_mb=round(peak * 0.001024, 2),
        anon_mb=round(private * 0.001024, 2),
        held_mb=round(held * 0.001024, 2),
    )


def public_files():
    for row in json.loads((base / "cloud.json").read_text()):
        yield fixture(row)
    for line in Path(__file__).with_name("requests.sha256").read_text().splitlines():
        digest, path = line.split()
        if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
            raise ValueError("Changed request")
        yield Path(path)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("--replay", action="store_true")
    parser.add_argument("--mode", choices=["accurate", "fast"], default="accurate")
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--manifest", choices=["holdout", "validation", "fresh", "long", "all"])
    parser.add_argument("--log", type=Path, required=True)
    parser.add_argument("--offset", type=int, default=0)
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()
    if args.manifest == "long":
        files = [base / "long.wav"]
    elif args.manifest == "all":
        files = []
        for subset in ("", "extra-", "fresh-", "stress-"):
            for prefix in ("", "validation-"):
                manifest = base / (prefix + subset + "manifest.json")
                files.extend(fixture(r) for r in json.loads(manifest.read_text()))
        files.extend(fixture(r) for r in json.loads((base / "holdout-manifest.json").read_text()))
    elif args.manifest:
        name = base / (args.manifest + "-manifest.json")
        files = [fixture(row) for row in json.loads(name.read_text())]
    else:
        files = list(public_files())
    if args.offset:
        files = files[args.offset :]
    if args.limit:
        files = files[: args.limit]
    results = [[], []]
    with tempfile.TemporaryDirectory() as tmp, args.log.open("x", buffering=1) as log:
        apps = [args.before.resolve(), args.after.resolve()]
        if args.replay:
            apps = [replay_driver(app, Path(tmp) / str(i)) for i, app in enumerate(apps)]
        for rep in range(args.repeat):
            for idx, path in enumerate(files):
                if args.replay:
                    samples = pcm(path)
                    for app in apps:
                        (app.parent / "samples").write_bytes(samples)
                first = (idx + args.offset + rep) % 2
                for i in (first, 1 - first):
                    result = measure(apps[i], path, args.mode, args.replay)
                    log.write(json.dumps(dict(build=i, **result)) + "\n")
                    results[i].append(result)
                if results[0][-1]["digest"] != results[1][-1]["digest"]:
                    raise ValueError(f"Transcript mismatch on {path}")
    for build, rows in zip(("before", "after"), results):
        print(build, len(rows), {
            key: round(statistics.median(r[key] for r in rows), 2)
            for key in ("wall_ms", "cpu_ms", "peak_mb", "anon_mb", "held_mb")
        })


if __name__ == "__main__":
    main()
