"""Screen existing paired Accurate capture logs. No inference or release approval."""
import json
import math
from pathlib import Path
import re
from statistics import median
import sys


def candidate_rows(lines, count):
    rows = [json.loads(line) for line in lines]
    if len(rows) != 2 * count:
        raise ValueError(f"expected {count} pairs, got {len(rows)} rows")
    candidates = []
    for a, b in zip(rows[::2], rows[1::2]):
        if {a["build"], b["build"]} != {0, 1} or not a["clip"] or a["clip"] != b["clip"]:
            raise ValueError("unmatched build or clip")
        if not a["digest"] or a["digest"] != b["digest"]:
            raise ValueError("transcripts differ; use a separate accuracy assessment")
        for row in (a, b):
            for key in ("peak_mb", "held_mb", "anon_mb", "cpu_ms", "wall_ms"):
                value = row[key]
                if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
                    raise ValueError(f"missing or invalid capture metric: {key}")
        candidates.append(a if a["build"] else b)
    return candidates


def assess(short, long, goals):
    # Read the constraint column, never the target or aspiration.
    limits = {}
    for line in goals.splitlines():
        if line.startswith("| "):
            cells = [cell.strip() for cell in line.strip("|").split("|")]
            if len(cells) == 5 and cells[2].isdigit():
                limits[cells[0]] = int(cells[2])
    times = sorted(row["wall_ms"] for row in short)
    metrics = {
        "Peak PSS (MB)": median(r["peak_mb"] for r in short),
        "Peak anonymous PSS (MB)": median(r["anon_mb"] for r in short),
        "Preload PSS (MB)": median(r["held_mb"] for r in short),
        "CPU time (ms)": median(r["cpu_ms"] for r in short),
        "Long peak PSS (MB)": median(r["peak_mb"] for r in long),
        "Long CPU time (ms)": median(r["cpu_ms"] for r in long),
        "Median release to output": median(times),
        "P95 release to output": times[math.ceil(.95 * len(times)) - 1],
        "Two-minute release to output (median)": median(r["wall_ms"] for r in long),
    }
    return [f"{key}: {value:g} > {limits[key]}" for key, value in metrics.items()
            if value > limits[key]]


if __name__ == "__main__":
    try:
        with open(sys.argv[1]) as source:
            short = candidate_rows(source, 1182)
        with open(sys.argv[2]) as source:
            long = candidate_rows(source, 10)
        if {r["clip"] for r in long} != {"long"}:
            raise ValueError("expected long.wav replays")
        breaches = assess(short, long, Path(".agents/goals.md").read_text())
    except (KeyError, ValueError, TypeError, IndexError, OSError) as error:
        sys.exit(f"G002/G003 unverified: {error}")
    if breaches:
        sys.exit("G002/G003 over limit; review measurement reliability:\n" + "\n".join(breaches))
    print("G002/G003: nine sampled metrics within limits. Confirm candidate, mode and conditions separately.")
