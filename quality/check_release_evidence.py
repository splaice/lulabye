"""Validate the recorded release evidence summary against approved limits."""

import json
import math
from pathlib import Path
import sys


def main():
    evidence = json.loads(
        Path(".agents/research/evidence/release-evidence.json").read_text()
    )
    p003 = evidence["p003"]
    m = p003["metrics"]
    limits = {
        "peak_pss_mb": 150,
        "peak_anon_mb": 25,
        "preload_pss_mb": 25,
        "cpu_ms": 275,
        "wall_ms": 300,
        "wall_p95_ms": 500,
        "long_peak_pss_mb": 200,
        "long_cpu_ms": 450,
        "long_wall_ms": 1500,
    }
    for key, limit in limits.items():
        if m[key] > limit:
            sys.exit(f"P003 evidence over limit: {key} {m[key]} > {limit}")
    if p003["short_clips"] != 1182 or p003["long_pairs"] != 10:
        sys.exit("P003 evidence has wrong matrix size")
    if not p003["budgets_passed"] or not p003["idle_cleanup"]:
        sys.exit("P003 evidence incomplete")
    if not evidence["g004"]["private_sway_foot_typing"]:
        sys.exit("G004 delivery evidence incomplete")
    g6 = evidence["g006"]
    cap = g6["capture_sessions"]
    rec = g6["recovery_sessions"]
    if cap["passed"] != cap["total"] or cap["total"] <= 0:
        raise SystemExit("G006 capture sessions not all successful")
    if rec["passed"] != rec["total"] or rec["total"] <= 0:
        raise SystemExit("G006 recovery sessions not all successful")
    if cap["passed"] / cap["total"] < 0.995:
        sys.exit("G006 capture success below 99.5%")
    if rec["passed"] / rec["total"] < 0.99:
        sys.exit("G006 recovery below 99%")
    if not all(g6["failure_checks"].values()):
        sys.exit("G006 failure matrix incomplete")
    if not all(g6["upgrade_preservation"].values()):
        sys.exit("G006 upgrade preservation incomplete")
    if not g6["offline_prepared"]:
        sys.exit("G006 offline evidence incomplete")
    print("Release evidence summary validates against P003/G004/G006 gates")


if __name__ == "__main__":
    main()
