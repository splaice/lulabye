"""Offline ELECTRA rescoring of public alternatives. No reference text in inference."""

import json
import math
import statistics
import subprocess
import sys
import time
from functools import lru_cache

from electra_runtime import alternatives, infer
from neural_candidates import fresh, splits, work
from score import base, errors, report, words


def collect(split):
    rows = json.loads((work / (split + "candidates.json")).read_text())
    texts = alternatives(rows)
    scores = dict(zip(texts, infer(texts), strict=True))
    (work / (split + "scores.json")).write_text(json.dumps(scores))


@lru_cache(maxsize=1)
def frequencies():
    lines = (base / "lex/context").read_text().splitlines()
    if lines[0] != "LBC1":
        raise ValueError("Invalid context table")
    return {s[1:]: ord(s[0]) - 65 for s in lines[1:] if " " not in s}


NEGATIONS = {
    "not",
    "no",
    "never",
    "none",
    "nothing",
    "cannot",
    "can't",
    "don't",
    "doesn't",
    "didn't",
    "won't",
    "isn't",
    "aren't",
    "wasn't",
    "weren't",
}


def acceptable(original, candidate, allowed=()):
    old_words, new_words = original.split(), candidate.split()
    if old_words == new_words:
        return True
    phrases = {
        tuple(word.casefold() for word in phrase.split())
        for phrase in allowed
        if phrase.split()
    }
    terms = {word for phrase in phrases for word in phrase}
    freq = frequencies()
    from difflib import SequenceMatcher

    for tag, i1, i2, j1, j2 in SequenceMatcher(
        None, old_words, new_words, autojunk=False
    ).get_opcodes():
        if tag == "equal":
            continue
        old_seg, new_seg = old_words[i1:i2], new_words[j1:j2]
        folded = tuple(word.casefold() for word in new_seg)
        if not new_seg:
            return False
        if folded in phrases or (len(new_seg) == 1 and folded[0] in terms):
            if any(word.casefold() in NEGATIONS for word in old_seg):
                return False
            continue
        if len(old_seg) != len(new_seg):
            return False
        for old, new in zip(old_seg, new_seg, strict=True):
            if old == new:
                continue
            if old.casefold() in NEGATIONS:
                return False
            if new.casefold() in terms:
                continue
            if new not in freq or freq.get(old, 0) - freq[new] > 5:
                return False
    return True


def choose(chunk, scores, weight, kind):
    baseline = max(chunk, key=chunk.get)
    if len(chunk) == 1 or not all(t in scores for t in chunk):
        return baseline

    def neural(text):
        logits = scores[text]
        if kind in ("raw", "guarded"):
            return -sum(sum(group) / len(group) for group in logits)
        return -sum(math.log1p(math.exp(x)) for group in logits for x in group)

    allowed = (t for t in chunk if kind != "guarded" or acceptable(baseline, t))
    return max(allowed, key=lambda t: chunk[t] + weight * neural(t))


def evaluate(split, weight, kind):
    choices = json.loads((work / (split + "candidates.json")).read_text())
    scores = json.loads((work / (split + "scores.json")).read_text())
    rows = json.loads((base / (split + "manifest.json")).read_text())
    for row, sample in zip(rows, choices, strict=True):
        if any(row[key] != sample[key] for key in ("id", "sha256")):
            raise ValueError("Unpaired input")
        row["hyp"] = " ".join(choose(c, scores, weight, kind) for c in sample["chunks"])
    return rows


def compare(split):
    for kind, tag in (("raw", "neural"), ("guarded", "guarded")):
        rows = evaluate(split, 0.4, kind)
        (base / (split + tag + ".json")).write_text(json.dumps(rows, indent=2))
        print(split + tag, flush=True)
        report(rows)


def timing(process=None):
    rows = json.loads((work / "candidates.json").read_text())[:20]
    expected = json.loads((base / "guarded.json").read_text())[:20]
    saved = json.loads((base / "cloud.json").read_text())
    if len(saved) != 20:
        raise ValueError("Missing Cloud sample")
    times = []
    frequencies()
    for row, result, cloud in zip(rows, expected, saved, strict=True):
        if row["sha256"] != cloud["sha256"] or result["text"] != cloud["text"]:
            raise ValueError("Cloud sample mismatch")
        start = time.perf_counter()
        texts = alternatives([row])
        scores = dict(zip(texts, infer(texts, process=process), strict=True))
        text = " ".join(choose(c, scores, 0.4, "guarded") for c in row["chunks"])
        times.append(1000 * (time.perf_counter() - start))
        if text != result["hyp"]:
            raise ValueError("Batch and single-clip results disagree")
    mode = "warm" if process else "cold"
    print(mode, "median additional ms per clip", statistics.median(times))
    for name, sample in (("Guarded", expected), ("Saved Cloud", saved)):
        print(name)
        report(sample)


if __name__ == "__main__":
    if sys.argv[1] == "probe":
        texts = [
            "the boy ate an apple",
            "the boy ate an building",
            "she went to the store",
            "she went to the bicycle",
        ]
        for t, s in zip(texts, infer(texts, True)):
            print(t, [round(max(x), 2) for x in s])
    elif sys.argv[1] == "select":
        collect("")
        for kind in ("raw", "real"):
            for weight in (0, 0.025, 0.05, 0.1, 0.2, 0.4, 0.8, 1.6):
                rows = evaluate("", weight, kind)
                err = [errors(words(r["text"]), words(r["hyp"])) for r in rows]
                print(kind, weight, sum(err), sum(err[:20]))
    elif sys.argv[1] in ("evaluate", "fresh", "replay"):
        for split in fresh if sys.argv[1] == "fresh" else splits:
            if sys.argv[1] != "replay":
                collect(split)
            compare(split)
    elif sys.argv[1] == "timing":
        timing()
        with subprocess.Popen(
            [work / "infer", work / "model.blob", "ctc/NPU.blob"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
        ) as proc:
            infer(["test"], process=proc)
            timing(proc)
            proc.stdin.close()
            if proc.wait(timeout=20):
                raise RuntimeError("NPU helper failed")
    else:
        raise SystemExit("Use probe, select, evaluate, fresh, replay or timing")
