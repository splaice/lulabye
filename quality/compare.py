"""Paired speaker bootstrap. The test sets are sampled by reader."""

import json
import random
import sys
from collections import defaultdict

from score import base, errors, words


def compare(left, right):
    a, b = [json.loads((base / (name + ".json")).read_text()) for name in (left, right)]
    readers = defaultdict(lambda: [0, 0, 0])
    assert len(a) == len(b)
    for x, y in zip(a, b):
        assert x["sha256"] == y["sha256"] and x["text"] == y["text"]
        ref = words(x["text"])
        row = readers[x["reader"]]
        row[0] += len(ref)
        row[1] += errors(ref, words(x["hyp"]))
        row[2] += errors(ref, words(y["hyp"]))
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
    compare(*sys.argv[1:3])
