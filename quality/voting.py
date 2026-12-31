"""Shared English word alignment for inference and scoring."""

import re


def words(s):
    return re.findall(r"[^\W_]+", s.casefold().replace("’", "").replace("'", ""))


def _band(primary, other, radius):
    """Keep only cells within radius of the diagonal, plus two sentinels."""
    n, m = len(primary), len(other)
    width = 2 * radius + 3
    inf = n + m + 1
    previous = [inf] * width
    for j in range(min(m, radius) + 1):
        previous[j + radius + 1] = j
    trace = []
    for i, a in enumerate(primary, 1):
        row = [inf] * width
        moves = bytearray(width)
        if i <= radius:
            row[radius + 1 - i] = i
        for j in range(max(1, i - radius), min(m, i + radius) + 1):
            k = j - i + radius + 1
            # Preserve diagonal, deletion, insertion tie order.
            best = previous[k] + (a != other[j - 1])
            if previous[k + 1] + 1 < best:
                best = previous[k + 1] + 1
                moves[k] = 1
            if row[k - 1] + 1 < best:
                best = row[k - 1] + 1
                moves[k] = 2
            row[k] = best
        trace.append(moves)
        previous = row
    return trace if previous[m - n + radius + 1] <= radius else None


def align(primary, other):
    """Even slots hold insertions, odd slots hold replacements or deletions."""
    i, j = len(primary), len(other)
    slots = [[] for _ in range(2 * i + 1)]
    while i and j and primary[i - 1] == other[j - 1]:
        slots[2 * i - 1] = [other[j - 1]]
        i -= 1
        j -= 1
    if not i or not j:
        slots[0] = list(other[:j])
        return slots
    # A path costing at most radius edits cannot leave this band.
    radius = min(max(i, j), max(8, abs(i - j)))
    while (trace := _band(primary[:i], other[:j], radius)) is None:
        radius = min(max(i, j), radius * 2)
    while i and j:
        move = trace[i - 1][j - i + radius + 1]
        if move == 0:
            slots[2 * i - 1] = [other[j - 1]]
            i -= 1
            j -= 1
        elif move == 1:
            i -= 1
        else:
            slots[2 * i].insert(0, other[j - 1])
            j -= 1
    slots[0] = list(other[:j])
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
