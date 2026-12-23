"""Compare formatted packaged output with existing public cloud results offline."""

import json
import os
import subprocess as sp
import tempfile
from pathlib import Path

from score import base, fixture, report

paired = json.loads((base / "cloud.json").read_text())
assert len(paired) == 20
with tempfile.TemporaryDirectory() as tmp:
    dest = Path(tmp)
    sp.run(["sha256sum", "-c", "BLOOD-SHA256SUMS"], cwd="dist", check=True)
    archive = Path("dist/BLOOD-SHA256SUMS").read_text().split()[1]
    sp.run(["bsdtar", "-xf", Path("dist") / archive, "-C", dest], check=True)
    env = dict(os.environ, HOME=tmp, XDG_CONFIG_HOME=tmp, XDG_CACHE_HOME=tmp)
    env.pop("LULABYE_CONFIG", None)
    rows = json.loads((base / "release.json").read_text())[:20]
    for r, cloud in zip(rows, paired, strict=True):
        r.pop("ms")
        r.pop("mb")
        assert r["sha256"] == cloud["sha256"] and r["text"] == cloud["text"]
        r["hyp"] = sp.check_output(
            [dest / "usr/bin/lulabye", "file", fixture(r)],
            text=True,
            env=env,
            stderr=sp.PIPE,
            timeout=30,
        ).strip()
    for name, data in [("Medium formatted", rows), ("Cloud saved", paired)]:
        print(name)
        report(data)
