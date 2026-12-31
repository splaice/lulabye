"""M001 H1 isolated prototype: word-level context bias over saved Medium candidates.

Reads existing public LulaBye fixtures and saved candidate scores only. Does not
run inference, touch production files, or write to the fixture tree.

Method mirrors the useful part of TinyASR shallow-fusion context biasing:
- explicit phrase vocabulary;
- fixed per-word bonus (TinyASR default 1.3 per BPE token, approximated here as
  1.3 per matched word);
- keep LulaBye's frequency guard for non-context substitutions, while allowing
  substitutions that introduce a context term.

Fixture selection (deterministic): first 100 rows of manifest.json whose
reference contains a word of at least 7 letters; that longest such word is the
utterance's explicit target term. This is an oracle-vocabulary proxy built from
public audiobook fixtures, not agent-directed technical terminology.
"""

import json
import re
import statistics
import time
from pathlib import Path

from neural import choose, frequencies
from score import errors
from voting import words

BASE = Path(".build/quality")
TERM = re.compile(r"[a-z]{7,}")


def target_terms(text):
    return TERM.findall(text.lower())


def matches(text, phrase):
    """Return word tokens of `phrase` found consecutively in text, else []."""
    haystack = words(text)
    needle = words(phrase)
    if not needle:
        return []
    for i in range(len(haystack) - len(needle) + 1):
        if haystack[i : i + len(needle)] == needle:
            return needle
    return []


def bonus(text, phrases):
    # Non-overlapping phrase occurrences; fixed 1.3 per matched word.
    return sum(1.3 * len(m) for p in phrases if (m := matches(text, p)))


def allowable(baseline, candidate, phrases):
    old, new = words(baseline), words(candidate)
    if len(old) != len(new):
        return False
    terms = {w for p in phrases for w in words(p)}
    for a, b in zip(old, new, strict=True):
        if a == b:
            continue
        if b in terms:
            continue
        freq = frequencies()
        if b not in freq or freq.get(a, 0) - freq[b] > 5:
            return False
    return True


def neural(text, scores, kind):
    import math

    logits = scores[text]
    if kind in ("raw", "guarded"):
        return -sum(sum(group) / len(group) for group in logits)
    return -sum(math.log1p(math.exp(x)) for group in logits for x in group)


def select(chunk, scores, phrases):
    baseline = max(chunk, key=chunk.get)
    if len(chunk) == 1 or not all(t in scores for t in chunk):
        return baseline
    allowed = (t for t in chunk if allowable(baseline, t, phrases))
    return max(allowed, key=lambda t: chunk[t] + bonus(t, phrases) + 0.4 * neural(t, scores, "guarded"))


def hypothesis(row, scores, phrases):
    return " ".join(select(c, scores, phrases) for c in row["chunks"])


def negations(text):
    return re.findall(r"\b(?:not|no|never|none|nothing|cannot|can't|don't|doesn't|didn't|won't|isn't|aren't|wasn't|weren't)\b", text.lower())


def main():
    rows = json.loads((BASE / "electra/candidates.json").read_text())
    scores = json.loads((BASE / "electra/scores.json").read_text())
    manifest = json.loads((BASE / "manifest.json").read_text())
    assert [r["id"] for r in rows] == [r["id"] for r in manifest]
    references = [r["text"] for r in manifest]

    fixtures = []
    for row, ref in zip(rows, references, strict=True):
        terms = target_terms(ref)
        if terms:
            fixtures.append((row, ref, max(terms, key=len)))
        if len(fixtures) == 100:
            break
    assert len(fixtures) == 100, len(fixtures)

    # Deterministic distractor control: each fixture gets the next fixture's term.
    all_terms = [term for _, _, term in fixtures]
    distractor = {row["id"]: [all_terms[(i + 1) % len(all_terms)]] for i, (row, _, _) in enumerate(fixtures)}

    report = []
    for i, (row, ref, term) in enumerate(fixtures):
        base = hypothesis(row, scores, [])
        ctx = hypothesis(row, scores, [term])
        dis = hypothesis(row, scores, distractor[row["id"]])
        report.append(
            {
                "id": row["id"],
                "term": term,
                "base": base,
                "ctx": ctx,
                "distractor": dis,
                "ref": ref,
                "base_err": errors(words(ref), words(base)),
                "ctx_err": errors(words(ref), words(ctx)),
                "dis_err": errors(words(ref), words(dis)),
                "changed": base != ctx,
                "dis_changed": base != dis,
                "term_base": term in words(base),
                "term_ctx": term in words(ctx),
                "neg_change": negations(base) != negations(ctx),
                "dis_neg_change": negations(base) != negations(dis),
            }
        )

    total_words = sum(len(words(r["ref"])) for r in report)
    res = {
        "fixtures": len(report),
        "total_words": total_words,
        "baseline_errors": sum(r["base_err"] for r in report),
        "context_errors": sum(r["ctx_err"] for r in report),
        "distractor_errors": sum(r["dis_err"] for r in report),
        "baseline_wer": 100 * sum(r["base_err"] for r in report) / total_words,
        "context_wer": 100 * sum(r["ctx_err"] for r in report) / total_words,
        "distractor_wer": 100 * sum(r["dis_err"] for r in report) / total_words,
        "changed_clips": sum(r["changed"] for r in report),
        "improved_clips": sum(r["ctx_err"] < r["base_err"] for r in report),
        "worsened_clips": sum(r["ctx_err"] > r["base_err"] for r in report),
        "unchanged_clips": sum(not r["changed"] for r in report),
        "target_found_baseline": sum(r["term_base"] for r in report),
        "target_found_context": sum(r["term_ctx"] for r in report),
        "negation_changes": sum(r["neg_change"] for r in report),
        "distractor_changed_clips": sum(r["dis_changed"] for r in report),
        "distractor_improved_clips": sum(r["dis_err"] < r["base_err"] for r in report),
        "distractor_worsened_clips": sum(r["dis_err"] > r["base_err"] for r in report),
        "distractor_negation_changes": sum(r["dis_neg_change"] for r in report),
    }

    # Isolated Python selection timing, in milliseconds per clip.
    for label, key, fn in (
        ("baseline", "timing_base", lambda row, term: hypothesis(row, scores, [])),
        ("context", "timing_ctx", lambda row, term: hypothesis(row, scores, [term])),
    ):
        times = []
        for row, _, term in fixtures:
            start = time.perf_counter()
            fn(row, term)
            times.append(1000 * (time.perf_counter() - start))
        res[key] = {"median_ms": statistics.median(times), "max_ms": max(times)}

    out = {
        "metrics": res,
        "examples": [r for r in report if r["changed"]][:10],
        "worsened": [r for r in report if r["ctx_err"] > r["base_err"]][:10],
    }
    Path(".build/tinyasr-h1/context-bias-result.json").parent.mkdir(parents=True, exist_ok=True)
    Path(".build/tinyasr-h1/context-bias-result.json").write_text(json.dumps(out, indent=2))
    print(json.dumps(res, indent=2))
    print("changed examples:")
    for r in out["examples"]:
        print(json.dumps({k: r[k] for k in ("id", "term", "base", "ctx", "base_err", "ctx_err")}))


if __name__ == "__main__":
    main()
