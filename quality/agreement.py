"""Offline word voting using saved public predictions. Never read reference words to vote."""

import json
import sys

from score import base, report, words


def align(primary, other):
    """Even slots hold insertions, odd slots hold replacements or deletions."""
    n, m = len(primary), len(other)
    cost = [list(range(m + 1))]
    for i, a in enumerate(primary, 1):
        row = [i]
        for j, b in enumerate(other, 1):
            row.append(min(cost[-1][j - 1] + (a != b), row[-1] + 1, cost[-1][j] + 1))
        cost.append(row)
    slots = [[] for _ in range(2 * n + 1)]
    i, j = n, m
    while i or j:
        if (
            i
            and j
            and cost[i][j] == cost[i - 1][j - 1] + (primary[i - 1] != other[j - 1])
        ):
            slots[2 * i - 1] = [other[j - 1]]
            i -= 1
            j -= 1
        elif i and cost[i][j] == cost[i - 1][j] + 1:
            i -= 1
        else:
            slots[2 * i].insert(0, other[j - 1])
            j -= 1
    return slots


def vote(primary, first, second):
    out = []
    for i, (a, b) in enumerate(
        zip(align(primary, first), align(primary, second), strict=True)
    ):
        if a == b:
            out.extend(a)
        elif i % 2:
            out.append(primary[i // 2])
    return out


def run(split, anchor):
    sources = [
        json.loads((base / (split + name + ".json")).read_text())
        for name in (anchor, "fastconformer-greedy", "parakeet-greedy")
    ]
    rows = []
    for trio in zip(*sources, strict=True):
        if len({(r["sha256"], r["id"], r["text"]) for r in trio}) != 1:
            raise ValueError("Mismatched fixtures")
        result = vote(*(words(r["hyp"]) for r in trio))
        row = {k: v for k, v in trio[0].items() if k not in ("ms", "mb")}
        rows.append({**row, "hyp": " ".join(result)})
    (base / (split + anchor + "-agreement.json")).write_text(json.dumps(rows))
    report(rows)


if __name__ == "__main__":
    for split in sys.argv[2:] or [""]:
        run(split, sys.argv[1])
