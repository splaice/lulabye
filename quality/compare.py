"""Paired speaker bootstrap. The test sets are sampled by reader."""

import json
import random
import sys
from collections import defaultdict

from score import base, errors, words


def compare(left, right, combined=False, fresh=False):
    splits = ("", "validation-", "extra-", "validation-extra-") if combined else ()
    if fresh:
        splits += ("fresh-", "validation-fresh-")
    if not splits:
        splits = ("",)
    a, b = [
        [
            row
            for split in splits
            for row in json.loads((base / (split + name + ".json")).read_text())
        ]
        for name in (left, right)
    ]
    if combined or fresh:
        count = 146 * len(splits)
        if len(a) != count or len({row["id"] for row in a}) != count:
            raise ValueError(f"Expected {count} distinct recordings")
    readers = defaultdict(lambda: [0, 0, 0])
    if len(a) != len(b):
        raise ValueError("Unequal sample sizes")
    for x, y in zip(a, b):
        if any(x[k] != y[k] for k in ("sha256", "text", "reader", "id")):
            raise ValueError("Mismatched recording or reader")
        ref = words(x["text"])
        row = readers[x["reader"]]
        row[0] += len(ref)
        row[1] += errors(ref, words(x["hyp"]))
        row[2] += errors(ref, words(y["hyp"]))
    if combined or fresh:
        total, before, after = map(sum, zip(*readers.values()))
        print(
            f"{len(readers)} readers, {total} words, {left} {before} vs {right} {after}"
        )
    rng = random.Random(36)
    delta = []
    for _ in range(10000):
        n, old, new = map(
            sum, zip(*rng.choices(list(readers.values()), k=len(readers)))
        )
        delta.append(100 * (old - new) / n)
    delta.sort()
    print(
        "Paired change in WER, 95% speaker bootstrap interval (points)",
        round(delta[250], 2),
        round(delta[9749], 2),
    )


if __name__ == "__main__":
    compare(
        *sys.argv[1:3],
        combined="--combined" in sys.argv[3:],
        fresh="--fresh" in sys.argv[3:],
    )
