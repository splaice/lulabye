"""Alternate local decoder order on the exact saved Cloud sample. No network."""

import json
import os
import statistics
import sys

from score import base, measure, report

rows = json.loads((base / "manifest.json").read_text())[:20]
cloud = json.loads((base / "cloud.json").read_text())
if len(rows) != 20 or len(cloud) != 20:
    raise SystemExit("Expected 20 paired recordings")
for row, saved in zip(rows, cloud, strict=True):
    if any(row[k] != saved[k] for k in ("sha256", "text", "id", "split")):
        raise SystemExit("Cloud sample mismatch")

modes = ("greedy", "lex", "vote")
if os.environ.get("LULABYE_CONTEXT"):
    modes += ("context",)
results = {mode: [] for mode in modes}
os.environ.pop("LULABYE_NOISE", None)
os.environ["LULABYE_CHECK_BUDGET"] = "1"
for i, row in enumerate(rows):
    start = i % len(modes)
    for mode in modes[start:] + modes[:start]:
        os.environ["LULABYE_DECODE"] = mode
        results[mode].append({**row, **measure(row, sys.argv[1])})

for mode, data in results.items():
    print(mode)
    report(data)
    delta = [a["ms"] - b["ms"] for a, b in zip(data, results["greedy"], strict=True)]
    print("median paired ms vs greedy", round(statistics.median(delta), 1))
print("Cloud (saved)")
report(cloud)
