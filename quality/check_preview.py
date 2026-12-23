"""Compare the extracted preview to saved public worker predictions."""

import os
import resource
import statistics
import subprocess
import sys
import time
import tomllib
from pathlib import Path

from prose import render, restore
from punctuation import read, summarize
from score import base, fixture

exe = Path(sys.argv[1]).resolve()
cfg = exe.parent / "vocabulary.toml"
config = tomllib.loads(cfg.read_text())
env = dict(os.environ, LULABYE_CONFIG=str(cfg))
refs = Path("quality/punctuation.txt").read_text().splitlines()
rows = read("cloud")
inputs = [read(n) for n in ("fastconformer-greedy", "parakeet-greedy", "contextual")]
for mode in ("fast", "accurate"):
    hyps = []
    timings = []
    for i, row in enumerate(rows):
        path = fixture(row)
        a, b, c = [src[i]["hyp"] for src in inputs]
        expected = render(restore(a) if mode == "fast" else restore(a, b, c), config)
        start = time.monotonic()
        hyp = subprocess.check_output(
            [exe, "file", path, "--mode", mode], env=env, text=True, timeout=15
        ).strip()
        timings.append((time.monotonic() - start) * 1000)
        assert hyp == expected, (i, hyp, expected)
        hyps.append(hyp)
    summarize(mode, refs, hyps)
    print(
        mode,
        "median ms",
        round(statistics.median(timings), 1),
        "max ms",
        round(max(timings), 1),
    )
    for args in (["file", "/dev/null"], ["file", path, "--device", "CPU"]):
        result = subprocess.run(
            [exe, *args, "--mode", mode],
            env=env,
            capture_output=True,
            timeout=10,
            check=False,
        )
        assert result.returncode and not result.stdout
    long = subprocess.check_output(
        [exe, "file", base / "long.wav", "--mode", mode], env=env, text=True, timeout=60
    )
    assert long.strip()
    print(
        "long words",
        len(long.split()),
        "peak child MB",
        resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss * 0.001024,
    )
