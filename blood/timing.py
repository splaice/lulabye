"""Alternate matched NPU file runs. Include model load in process wall time."""
import argparse
import os
from pathlib import Path
from statistics import median
import subprocess
from time import perf_counter

root = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument("--reference", type=Path, default=root / "lulabye")
parser.add_argument("--candidate", type=Path, default=root / "lulabye-blood")
parser.add_argument("audio", nargs="+", type=Path)
args = parser.parse_args()
env = dict(os.environ, LULABYE_PROFILE="1", LULABYE_CHECK_BUDGET="1",
           LULABYE_CONFIG=str(root / "vocabulary.toml"))
for filename in args.audio:
    expected = None
    times = [[], []]
    stages = [[], []]
    lifecycle = [[], []]
    binaries = [args.reference.resolve(), args.candidate.resolve()]
    for trial in range(7):
        for index in ([1, 0] if trial % 2 else [0, 1]):
            start = perf_counter()
            run = subprocess.run([binaries[index], "file", filename, "--raw"],
                                 env=env, capture_output=True, check=True)
            elapsed = (perf_counter() - start) * 1000
            if not run.stdout.strip() or (expected is not None and expected != run.stdout):
                raise SystemExit("Transcript mismatch")
            expected = run.stdout
            if trial:
                times[index].append(elapsed)
                metrics = {}
                for line in run.stderr.splitlines():
                    if line.startswith(b"NPU-ms "):
                        fields = line.split()[1:]
                        metrics.update(zip(fields[::2], map(float, fields[1::2]), strict=True))
                    if line.startswith(b"CTC-ms "):
                        stages[index].append(list(map(float, line.split()[1:])))
                if metrics:
                    lifecycle[index].append([metrics[key] for key in (b"connect", b"create", b"setup", b"close")])
    reference, candidate = map(median, times)
    print(f"{filename.name} median ms over six runs after warmup")
    print(f"Wall time {reference:.1f} -> {candidate:.1f} ({candidate/reference-1:+.1%})")
    print("                          Cut  FFT+mel Norm+copy   Infer  Decode")
    for label, rows in zip(("Reference", "Candidate"), stages):
        if rows:
            if len(rows) != 6 or any(len(row) != 5 for row in rows):
                raise SystemExit("Incomplete CTC timing data")
            print(f"{label:20}" + "".join(f"{median(col):8.2f}" for col in zip(*rows)))
    for label, rows in zip(("Reference", "Candidate"), lifecycle):
        if rows:
            if len(rows) != 6:
                raise SystemExit("Incomplete NPU lifecycle timings")
            print(label, "NPU ms", " ".join(
                f"{key}={median(col):.2f}" for key, col in
                zip(("connect", "create", "setup", "close"), zip(*rows))))
