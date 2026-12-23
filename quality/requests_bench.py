"""Score saved Superwhisper Cloud and local outputs on the same public requests."""

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

from punctuation import summarize
from score import base
from voting import words

folder = base / "requests"
exe = Path(sys.argv[1]).resolve()
rows = json.loads((folder / "refs.json").read_text())
refs = Path(__file__).with_name("requests.txt").read_text().splitlines()
assert len(rows) == len(refs) == 15
assert all(words(t) == words(ref) for (_, t), ref in zip(rows, refs, strict=True))
for line, (i, _) in zip(
    Path(__file__).with_name("requests.sha256").read_text().splitlines(),
    rows,
    strict=True,
):
    assert (
        line.split()[0]
        == hashlib.sha256((folder / f"{i}.wav").read_bytes()).hexdigest()
    )
for mode in ("cloud", "fast", "accurate"):
    hyps = []
    for i, t in rows:
        if mode == "cloud":
            hyp = json.loads((folder / f"{i}.json").read_text())
        else:
            hyp = subprocess.check_output(
                [exe, "file", folder / f"{i}.wav", "--mode", mode],
                text=True,
                timeout=15,
                env=dict(
                    os.environ, LULABYE_CONFIG=str(exe.parent / "vocabulary.toml")
                ),
            ).strip()
        hyps.append(hyp)
    summarize(mode, refs, hyps)
