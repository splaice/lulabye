"""Offline word voting using saved public predictions. Never read reference words to vote."""

import json
import sys

from score import base, report, words
from voting import vote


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
