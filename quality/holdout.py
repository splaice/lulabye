"""Compare vote anchors on the same three public-file worker outputs."""

import os
import subprocess
import sys
from pathlib import Path

from punctuation import read
from score import errors, fixture
from voting import vote, words


def compare(app):
    root = app.resolve().parent
    sys.path.insert(0, str(root))
    from electra_runtime import rescore

    before = after = total = wins = losses = 0
    for row in read("holdout-manifest"):
        path = fixture(row)

        def worker(name):
            env = {k: v for k, v in os.environ.items() if not k.startswith("LULABYE_")}
            if name == "medium":
                env.update(LULABYE_DECODE="context", LULABYE_CONTEXT=str(root / "context"))
            return subprocess.check_output(
                [root / name / "worker", "file", path, "--raw"],
                text=True, timeout=40, env=env, stderr=subprocess.DEVNULL,
            ).strip()

        a = words(worker("fastconformer"))
        b = words(worker("parakeet"))
        c = words(rescore(worker("medium")))
        ref = words(row["text"])
        old = errors(ref, vote(c, a, b))
        new = errors(ref, vote(a, b, c))
        total += len(ref)
        before += old
        after += new
        wins += new < old
        losses += new > old
    print(f"{total} words, Medium {before}, FastConformer {after}, {wins} better, {losses} worse")


if __name__ == "__main__":
    compare(Path(sys.argv[1]))
