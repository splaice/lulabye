"""Corpus WER, raw English, identical public PCM inputs for all engines."""

import hashlib
import json
import re
import statistics
import subprocess
import sys
import time
from pathlib import Path

base = Path(".build/quality")


def words(s):
    return re.findall("[a-z0-9]+", s.lower().replace("’", "").replace("'", ""))


def errors(ref, hyp):
    row = list(range(len(hyp) + 1))
    for i, x in enumerate(ref, 1):
        new = [i]
        for j, y in enumerate(hyp, 1):
            new.append(min(new[-1] + 1, row[j] + 1, row[j - 1] + (x != y)))
        row = new
    return row[-1]


def fixture(r):
    path = base / "audio" / (r["id"] + ".wav")
    if hashlib.sha256(path.read_bytes()).hexdigest() != r["sha256"]:
        raise ValueError("Changed input")
    return path


def measure(r, worker):
    path = fixture(r)
    start = time.monotonic()
    proc = subprocess.run(
        [worker, "file", path, "--raw"],
        check=False,
        capture_output=True,
        text=True,
        timeout=40,
    )
    elapsed = (time.monotonic() - start) * 1000
    rss = re.search(r"Peak RSS ([0-9.]+) MB", proc.stderr)
    if not rss or proc.returncode:
        raise RuntimeError((r["id"], proc.stderr))
    return {"hyp": proc.stdout.strip(), "ms": elapsed, "mb": float(rss[1])}


def report(data):
    for name, rows in [
        ("clean", [r for r in data if r["split"] == "clean"]),
        ("other", [r for r in data if r["split"] == "other"]),
        ("all", data),
        ("paired20", data[:20]),
    ]:
        n = sum(len(words(r["text"])) for r in rows)
        e = sum(errors(words(r["text"]), words(r["hyp"])) for r in rows)
        print(f"{name} {len(rows)} clips {e}/{n} = {100 * e / n:.2f}%")
    if "ms" in data[0]:
        print(
            "median ms",
            round(statistics.median(r["ms"] for r in data), 1),
            "peak MB",
            max(r["mb"] for r in data),
        )


if __name__ == "__main__":
    assert errors(words("It's fine today"), words("its good today!")) == 1
    assert errors([], ["a"]) == errors(["a"], []) == 1
    assert errors(["a", "b", "c"], ["b", "c", "d"]) == 2
    dest = base / (sys.argv[1] + ".json")
    if len(sys.argv) == 3:
        rows = json.loads((base / "manifest.json").read_text())
        for r in rows:
            r.update(measure(r, sys.argv[2]))
        dest.write_text(json.dumps(rows, indent=2))
    report(json.loads(dest.read_text()))
