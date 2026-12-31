"""M004 Phase-3 isolated guarded context-bias evaluation on matched synthetic
agent-directed terminology fixtures.

These are transcript-level fixtures (no audio/model inference): they exercise
the candidate-selection guard and context allowlist that future NPU beam
integration would use. Baseline chooses the highest candidate score; context
adds 1.3 per matched context word only when the candidate introduces an
authorized term and still passes LulaBye's word-count/frequency guard.
"""

import json
import math
import re
import statistics
import time
from pathlib import Path

from neural import acceptable
from voting import words

FIXTURES = [
    ("push to get hub now", "push to github now", "GitHub"),
    ("use open a eye for this", "use openai for this", "OpenAI"),
    ("run the n p u graph", "run the npu graph", "NPU"),
    ("open lula bye runtime", "open lulabye", "lulabye"),
    ("edit user underscore name", "edit user_name", "user_name"),
    ("read slash s r v slash app", "read /srv/app", "/srv/app"),
    ("listen on port eight zero eight zero", "listen on port 8080", "8080"),
    ("use fast conformer worker", "use fastconformer worker", "FastConformer"),
    ("use open vino compiler", "use openvino compiler", "OpenVINO"),
    ("run the see plus plus check", "run the c++ check", "C++"),
    ("say cafe ready", "say café ready", "café"),
    ("delete the note not the file", "delete the note not the file", "note"),
    ("check friday not saturday", "check friday not saturday", "Saturday"),
    ("copy the token file", "copy the token file", "token"),
]


def norm(text):
    return words(text)


def contains_phrase(text, phrase):
    hay, needle = norm(text), norm(phrase)
    if not needle:
        return False
    return any(hay[i : i + len(needle)] == needle for i in range(len(hay) - len(needle) + 1))


def neural_score(text):
    # Small deterministic placeholder for ELECTRA-style score in the fixture.
    return -0.01 * len(text.split()) - 0.001 * sum(map(ord, text))


def context_bonus(text, phrases):
    # Bias only introduces an authorized term; a phrase already present in the
    # baseline scores no bonus on either candidate.
    return sum(
        1.3 * len(norm(p))
        for p in phrases
        if contains_phrase(text, p)
    )


def choose_fixture(base, alt, phrases, unguarded=False):
    chunk = {base: 0.5, alt: 0.2}
    baseline = max(chunk, key=chunk.get)
    if base == alt:
        return base
    base_bonus = context_bonus(base, phrases)
    allowed = (t for t in chunk if unguarded or acceptable(baseline, t, phrases))
    return max(
        allowed,
        key=lambda t: chunk[t]
        + (context_bonus(t, phrases) - base_bonus)
        + 0.4 * neural_score(t),
    )


def evaluate(condition, phrases_for):
    correct = 0
    changed = 0
    false_subs = 0
    negation_changed = 0
    outcomes = []
    start = time.perf_counter()
    for i, (base, alt, term) in enumerate(FIXTURES):
        phrases = phrases_for(i, term)
        text = choose_fixture(base, alt, phrases, unguarded=condition == "unguarded")
        if text == alt:
            changed += 1
        expected = alt if contains_phrase(alt, term) else base
        ok = text == expected
        correct += ok
        if not ok:
            # count non-context word changes relative to baseline
            a, b = base.split(), text.split()
            terms = {w for p in phrases for w in p.split()}
            false_subs += sum(1 for x, y in zip(a, b) if x != y and y not in terms)
            if any(w in {"not", "no", "never"} for w in a) != any(
                w in {"not", "no", "never"} for w in b
            ):
                negation_changed += 1
        outcomes.append({"base": base, "alt": alt, "term": term, "picked": text, "ok": ok})
    elapsed_ms = (time.perf_counter() - start) * 1000 / len(FIXTURES)
    return {
        "fixtures": len(FIXTURES),
        "correct": correct,
        "changed": changed,
        "false_substitutions": false_subs,
        "negation_changes": negation_changed,
        "mean_selection_ms": round(elapsed_ms, 4),
        "outcomes": outcomes,
    }


def main():
    no_phrases = lambda i, term: []
    matched = lambda i, term: [term]
    # Distractors: next fixture's term, deterministic.
    distractor = lambda i, term: [FIXTURES[(i + 1) % len(FIXTURES)][2]]
    result = {
        "baseline": evaluate("baseline", no_phrases),
        "guarded_matched": evaluate("guarded", matched),
        "guarded_distractor": evaluate("guarded", distractor),
        "unguarded_matched": evaluate("unguarded", matched),
    }
    out = Path(".build/research/phase3/context-guard-result.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2))
    for key, row in result.items():
        print(
            key,
            {
                k: v
                for k, v in row.items()
                if k != "outcomes"
            },
        )
    print("unguarded bad outcomes:")
    for row in result["unguarded_matched"]["outcomes"]:
        if not row["ok"]:
            print(row)


if __name__ == "__main__":
    main()
