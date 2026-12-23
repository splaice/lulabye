"""Offline ELECTRA rescoring of public alternatives. No reference text in inference."""

import hashlib
import json
import math
import re
import statistics
import struct
import subprocess
import sys
import time
from functools import lru_cache

from neural_candidates import fresh, splits, work
from score import base, errors, report, words

vocab_bytes = (work / "vocab.txt").read_bytes()
if (
    hashlib.sha256(vocab_bytes).hexdigest()
    != "07eced375cec144d27c900241f3e339478dec958f92fddbc551f295c992038a3"
):
    raise ValueError("Unexpected ELECTRA vocabulary")
vocab = {w: i for i, w in enumerate(vocab_bytes.decode().splitlines())}


@lru_cache(maxsize=8192)
def pieces(word):
    # The English CTC vocabulary is lowercase ASCII with apostrophes.
    ids = []
    for token in re.findall(r"[a-z0-9]+|[^a-z0-9\s]", word.lower()):
        start = 0
        part = []
        while start < len(token):
            for end in range(len(token), start, -1):
                key = ("##" if start else "") + token[start:end]
                if key in vocab:
                    part.append(vocab[key])
                    start = end
                    break
            else:
                part = [100]
                break
        ids.extend(part)
    return ids


def encode(text):
    tokens = [101]
    ends = []
    for word in text.split():
        tokens.extend(pieces(word))
        ends.append(len(tokens))
    if len(tokens) > 47:
        return None
    return tokens + [102] + [0] * (47 - len(tokens)), ends


def infer(texts, resident=False, process=None):
    data = [encode(t) for t in texts]
    if not data:
        return []
    pad = (-len(data)) % 8
    packet = b"".join(struct.pack("<48i", *ids) for ids, _ in data + data[:1] * pad)
    cmd = [work / "infer", work / "model.blob"]
    if resident:
        cmd.append("ctc/NPU.blob")
    if process is None:
        raw = subprocess.run(
            cmd, input=packet, stdout=subprocess.PIPE, check=True, timeout=120
        ).stdout
    else:
        out = bytearray()
        step = 48 * 8 * 4
        for offset in range(0, len(packet), step):
            process.stdin.write(packet[offset : offset + step])
            process.stdin.flush()
            out.extend(process.stdout.read(step))
        raw = bytes(out)
    if len(raw) != len(packet):
        raise ValueError("Incomplete logits")
    output = []
    for (_, ends), logits in zip(data, struct.iter_unpack("<48f", raw)):
        start = 1
        by_word = []
        for end in ends:
            by_word.append(logits[start:end])
            start = end
        output.append(by_word)
    return output


def alternatives(rows):
    texts = {}
    for row in rows:
        for chunk in row["chunks"]:
            if len(chunk) > 1 and all(encode(t) for t in chunk):
                texts.update(dict.fromkeys(chunk))
    return list(texts)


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


def acceptable(original, candidate):
    freq = frequencies()
    for old, new in zip(original.split(), candidate.split(), strict=True):
        if old == new:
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
