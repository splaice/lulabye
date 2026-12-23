"""Run from repository root with PYTHONPATH=preview. Saved public outputs only."""

import json
import tomllib
from pathlib import Path

from prose import faithful, render, restore, tokens
from score import base, errors, words
from voting import align, vote


def counts(ref, hyp):
    a, b = tokens(ref), tokens(hyp)
    slots = align([t.key for t in a], [t.key for t in b])
    hits = cursor = 0
    for i, slot in enumerate(slots):
        if i % 2 and slot and a[i // 2].mark and a[i // 2].mark == b[cursor].mark:
            hits += 1
        cursor += len(slot)
    return (
        hits,
        sum(bool(t.mark) for t in b),
        sum(bool(t.mark) for t in a),
        errors(words(ref), words(hyp)),
        len(words(ref)),
    )


def summarize(name, refs, hyps):
    correct, pred, total, e, n = map(
        sum, zip(*(counts(r, h) for r, h in zip(refs, hyps, strict=True)))
    )
    print(
        f"{name}: marks {correct}/{pred} predicted, {total} expected, P {correct / max(1, pred):.1%} R {correct / total:.1%} F1 {2 * correct / (pred + total):.1%}, WER {e}/{n} {e / n:.2%}"
    )


def read(name):
    return json.loads((base / (name + ".json")).read_text())


def identity(row):
    return row["id"], row["sha256"], row["text"]


def main():
    config = tomllib.loads(Path("preview/vocabulary.toml").read_text())
    cloud = read("cloud")
    refs = Path(__file__).with_suffix(".txt").read_text().splitlines()
    assert len(cloud) == len(refs) == 20
    assert all(words(r) == words(c["text"]) for r, c in zip(refs, cloud, strict=True))
    summarize("Cloud", refs, [r["hyp"] for r in cloud])
    totals = {}
    for prefix in (
        "",
        "validation-",
        "extra-",
        "validation-extra-",
        "fresh-",
        "validation-fresh-",
    ):
        sources = [
            read(prefix + name)
            for name in (
                "fastconformer-greedy",
                "parakeet-greedy",
                "contextual",
                "contextual-agreement",
                "neural",
                "neural-agreement",
            )
        ]
        for i, rows in enumerate(zip(*sources, strict=True)):
            assert len(set(map(identity, rows))) == 1
            if not prefix and i < 20:
                assert identity(rows[0]) == identity(cloud[i])
            a, b, c, v, d, w = [r["hyp"] for r in rows]
            assert vote(words(c), words(a), words(b)) == words(v)
            assert vote(words(d), words(a), words(b)) == words(w)
            current = " ".join(vote(words(a), words(b), words(d)))
            for name, seq, prior in [
                ("Fast", restore(a), a),
                ("Accurate (65 and 66)", restore(a, b, d), current),
            ]:
                raw = render(seq, raw=True)
                assert words(raw) == words(prior), (raw, prior)
                default = faithful(raw)
                assert words(default) == words(prior)
                for kind, h in [
                    ("raw", raw),
                    ("default", default),
                    ("optional prose", render(seq, config)),
                ]:
                    totals.setdefault(name + " " + kind, []).append(
                        (rows[0]["text"], h)
                    )
    for name, pairs in totals.items():
        summarize(name, refs, [h for _, h in pairs[:20]])
        e = sum(errors(words(r), words(h)) for r, h in pairs)
        n = sum(len(words(r)) for r, _ in pairs)
        print(f"  {len(pairs)} clips {e}/{n} {e / n:.2%}")


if __name__ == "__main__":
    main()
