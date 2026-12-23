"""Compare two trusted local packages on identical PCM before deploying."""

import json
import subprocess as sp
import sys
import tempfile
from pathlib import Path

from compare import compare
from score import base, errors, measure, report, words

prefix = "validation-" if sys.argv[1:] == ["--validation"] else ""
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    workers = []
    for i, name in enumerate(("BLOOD-9-SHA256SUMS", "BLOOD-SHA256SUMS")):
        sp.run(["sha256sum", "-c", name], cwd="dist", check=True)
        archive = (Path("dist") / name).read_text().split()[1]
        dest = root / str(i)
        dest.mkdir()
        sp.run(["bsdtar", "-xf", Path("dist") / archive, "-C", dest], check=True)
        workers.append(dest / "usr/bin/lulabye")
    rows = [
        json.loads((base / (prefix + "manifest.json")).read_text()) for _ in workers
    ]
    for index in range(len(rows[0])):
        for i in (index % 2, 1 - index % 2):
            r = rows[i][index]
            r.update(measure(r, workers[i]))
    names = [prefix + "baseline", prefix + "release"]
    totals = []
    for name, data in zip(names, rows):
        print(name)
        report(data)
        if len(data) != 146 or max(r["mb"] for r in data) > 200:
            raise SystemExit("Corpus size or memory gate failed")
        totals.append(sum(errors(words(r["text"]), words(r["hyp"])) for r in data))
        (base / (name + ".json")).write_text(json.dumps(data, indent=2))
    compare(*names)
    if totals[1] >= totals[0]:
        raise SystemExit("No improvement over the current package")
