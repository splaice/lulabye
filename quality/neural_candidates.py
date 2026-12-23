"""Collect local NPU alternatives on public fixtures using a temporary test build."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from score import base, fixture, measure

work = base / "electra"
fresh = ("fresh-", "validation-fresh-")
splits = (
    "",
    "validation-",
    "extra-",
    "validation-extra-",
    "stress-",
    "validation-stress-",
)


def instrument(folder):
    # Never log candidates from a normal worker. Use a private test copy and
    # capture stderr only for the public fixtures below.
    for path in Path(".build/npu-only").glob("*.blood"):
        if path.is_file():
            shutil.copy(path, folder)
    shutil.copy("native/package.lock", folder)
    beam = folder / "beam.blood"
    src = beam.read_text()
    for name in ("beam_decode", "beam_rank", "rank_prefixes"):
        start = src.index("fn " + name + "(")
        end = src.index("-> u64 {", start)
        src = src[:end] + src[end:].replace(
            "-> u64 {", "-> u64 needs { Files, std.mem.Arena } {", 1
        )
    src = src.replace(
        "        let base = context_stats(words,original)",
        r"""
        let _ = Files.write(2,"CHUNK|")
        let _ = Files.write(2,original)
        let _ = Files.write(2,"\n")
        let base = context_stats(words,original)""",
    )
    src = src.replace(
        "            if gain > high {",
        r"""
            if stats[0] == base[0] && stats[1] <= base[1] {
                let _ = Files.write(2,std.text.show(gain))
                let _ = Files.write(2,"|")
                let _ = Files.write(2,text[0..size])
                let _ = Files.write(2,"\n")
            }
            if gain > high {""",
    )
    beam.write_text(src)
    # Formatting diagnostic floats allocates in this test binary.
    worker = folder / "worker.blood"
    worker.write_text(
        "\n".join(
            line
            for line in worker.read_text().splitlines()
            if "std.perf.heap_allocs()" not in line
        )
        + "\n"
    )
    subprocess.run(
        [
            Path(".build/blood-sdk/blood").resolve(),
            "build",
            "lulabye.main",
            "--release",
            "-o",
            "probe",
        ],
        cwd=folder,
        check=True,
    )
    (folder / "ctc").symlink_to(Path("ctc").resolve())


def collect(folder, row):
    env = dict(
        os.environ,
        LULABYE_DECODE="context",
        LULABYE_CONTEXT=str((base / "lex/context").resolve()),
    )
    env.pop("LULABYE_NOISE", None)
    proc = subprocess.run(
        [folder / "probe", "file", fixture(row), "--raw"],
        env=env,
        capture_output=True,
        text=True,
        timeout=40,
        check=True,
    )
    chunks = []
    for line in proc.stderr.splitlines():
        if "|" not in line:
            continue
        score, text = line.split("|", 1)
        text = text.strip()
        if score == "CHUNK":
            chunks.append({text: 0.0})
        else:
            chunks[-1][text] = max(float(score), chunks[-1].get(text, float("-inf")))
    baseline = " ".join(max(c, key=c.get) for c in chunks)
    if not chunks or baseline != proc.stdout.strip() or baseline != row["hyp"]:
        raise ValueError(f"Context replay mismatch for {row['id']}")
    return {"id": row["id"], "sha256": row["sha256"], "chunks": chunks}


if __name__ == "__main__":
    work.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=work) as tmp:
        folder = Path(tmp)
        instrument(folder)
        for split in fresh if "--fresh" in sys.argv else splits:
            if split in fresh:
                rows = json.loads((base / (split + "manifest.json")).read_text())
                os.environ["LULABYE_DECODE"] = "context"
                os.environ["LULABYE_CONTEXT"] = str((base / "lex/context").resolve())
                os.environ.pop("LULABYE_NOISE", None)
                for row in rows:
                    row.update(measure(row, "./lulabye-desktop"))
                (base / (split + "contextual.json")).write_text(json.dumps(rows))
            rows = json.loads((base / (split + "contextual.json")).read_text())
            dest = work / (split + "candidates.json")
            data = [collect(folder, row) for row in rows]
            dest.write_text(json.dumps(data))
            print(split, len(data), flush=True)
