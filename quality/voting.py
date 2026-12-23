"""Shared English word alignment for inference and scoring."""

import re


def words(s):
    return re.findall("[a-z0-9]+", s.lower().replace("’", "").replace("'", ""))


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
