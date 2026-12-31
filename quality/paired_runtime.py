"""Alternate the order on each clip to compare two local packages."""

import os
import statistics
import subprocess
import sys
import time
from pathlib import Path

from punctuation import read
from score import fixture

apps = [Path(p).resolve() for p in sys.argv[1:]]
assert len(apps) == 2
rows = read("cloud")
assert len(rows) == 20
for mode in ("fast", "accurate"):
    times = [[], []]
    for i, row in enumerate(rows):
        path = fixture(row)
        for index in [0, 1] if i % 2 else [1, 0]:
            app = apps[index]
            env = dict(os.environ, LULABYE_CONFIG=str(app.parent / "vocabulary.toml"))
            start = time.monotonic()
            text = subprocess.check_output(
                [app, "file", path, "--mode", mode], env=env, timeout=20
            )
            times[index].append((time.monotonic() - start) * 1000)
            assert text.strip()
    print(
        mode,
        "median file ms",
        *[round(statistics.median(s), 1) for s in times],
        flush=True,
    )
