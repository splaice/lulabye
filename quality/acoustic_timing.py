"""Run the three-model experiment from public audio, including cold helper startup."""

import json
import os
import shutil
import statistics
import subprocess
import tempfile
import time
from pathlib import Path

from agreement import vote
from neural import alternatives, choose, infer
from neural_candidates import collect, instrument, work
from score import base, fixture, measure, words


def read(name):
    return json.loads((base / (name + ".json")).read_text())[:20]


def check_graphs(folder, sample):
    # Wrong stage order, truncation and missing files must fail without text.
    with tempfile.TemporaryDirectory() as tmp:
        dest = Path(tmp)
        shutil.copy2(folder / "worker", dest)
        shutil.copy2(folder / "tokens.txt", dest)
        for stage in (0, 1):
            for bad in ("absent", "short", "wrong"):
                for i in (0, 1):
                    path = dest / f"stage{i}.blob"
                    path.unlink(missing_ok=True)
                    if i != stage:
                        path.symlink_to((folder / path.name).resolve())
                    elif bad == "short":
                        path.write_bytes(b"ELF")
                    elif bad == "wrong":
                        path.symlink_to((folder / f"stage{1 - i}.blob").resolve())
                proc = subprocess.run(
                    [dest / "worker", "file", sample, "--raw"],
                    check=False,
                    capture_output=True,
                    timeout=30,
                )
                if proc.returncode != 1 or proc.stdout:
                    raise RuntimeError((folder, stage, bad))


def main():
    os.environ["LULABYE_CHECK_BUDGET"] = "1"
    sources = ["fastconformer", "parakeet"]
    models = {name: base / name / "worker" for name in sources}
    models["release"] = Path("/usr/lib/lulabye/lulabye")
    expected = {name: read(name + "-greedy") for name in sources}
    expected.update(
        {
            key: read(key)
            for key in ("release", "contextual", "neural", "neural-agreement", "cloud")
        }
    )
    if any(len(rows) != 20 for rows in expected.values()):
        raise ValueError("Incomplete paired sample")
    timings = {name: [] for name in (*models, "ensemble")}
    with tempfile.TemporaryDirectory(dir=work) as tmp:
        probe = Path(tmp)
        instrument(probe)
        for i, row in enumerate(expected["contextual"]):
            if any(
                rows[i]["sha256"] != row["sha256"] or rows[i]["text"] != row["text"]
                for rows in expected.values()
            ):
                raise ValueError("Unpaired comparison")
            path = fixture(row)

            def run(name, row=row, i=i):
                result = measure(row, models[name])
                if result["hyp"] != expected[name][i]["hyp"]:
                    raise ValueError((name, i))
                timings[name].append(result["ms"])
                return words(result["hyp"])

            if i % 2 == 0:
                run("release")
            start = time.monotonic()
            sample = collect(probe, row)
            options = alternatives([sample])
            scores = dict(zip(options, infer(options), strict=True))
            primary = " ".join(
                choose(chunk, scores, 0.4, "raw") for chunk in sample["chunks"]
            )
            if primary != expected["neural"][i]["hyp"]:
                raise ValueError(("neural", i))
            order = sources[::-1] if i % 2 else sources
            result = vote(words(primary), run(order[0]), run(order[1]))
            timings["ensemble"].append((time.monotonic() - start) * 1000)
            if result != words(expected["neural-agreement"][i]["hyp"]):
                raise ValueError(("ensemble", i))
            if i % 2:
                run("release")
    for name, values in timings.items():
        print(name, "median file ms", round(statistics.median(values), 1))
    for name in sources:
        check_graphs(base / name, path)
        proc = subprocess.run(
            [models[name], "file", base / "long.wav", "--raw"],
            capture_output=True,
            check=True,
            timeout=40,
        )
        if not proc.stdout.strip():
            raise ValueError("Empty two-minute result")
        print(name, "two minutes", proc.stderr.decode().strip())


if __name__ == "__main__":
    main()
