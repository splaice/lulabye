"""Shared WordPiece encoding, NPU packet format and ELECTRA scoring."""

import math
import os
import re
import struct
import subprocess
from functools import lru_cache

base_dir = os.path.dirname(os.path.abspath(__file__))
if os.path.basename(base_dir) == "quality":
    work = os.path.join(os.path.dirname(base_dir), ".build/quality/electra")
else:
    work = os.path.join(base_dir, "electra")

@lru_cache(maxsize=1)
def vocabulary():
    import hashlib

    with open(os.path.join(work, "vocab.txt"), "rb") as handle:
        data = handle.read()
    if (
        hashlib.sha256(data).hexdigest()
        != "07eced375cec144d27c900241f3e339478dec958f92fddbc551f295c992038a3"
    ):
        raise ValueError("Unexpected ELECTRA vocabulary")
    return {w: i for i, w in enumerate(data.decode().splitlines())}


@lru_cache(maxsize=8192)
def pieces(word):
    # The English CTC vocabulary is lowercase ASCII with apostrophes.
    vocab = vocabulary()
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
    cmd = [os.path.join(work, "infer"), os.path.join(work, "model.blob")]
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
        if not all(map(math.isfinite, logits)):
            raise ValueError("Nonfinite logits")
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


def parse_packet(payload):
    lines = payload.splitlines()
    chunks = []
    for line in lines[:-1]:
        score, text = line.split("|", 1)
        text = text.strip()
        if score == "CHUNK":
            chunks.append({text: 0.0})
        elif chunks and len(score) == 14 and score.isdecimal():
            gain = int(score) / 1e10 - 1000
            chunks[-1][text] = max(gain, chunks[-1].get(text, float("-inf")))
        else:
            raise ValueError("Invalid Medium packet")
    if not chunks or " ".join(max(c, key=c.get) for c in chunks) != lines[-1].strip():
        raise ValueError("Incomplete Medium packet")
    return chunks


def rescore(payload):
    return select_chunks(parse_packet(payload))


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
    "cant",
    "dont",
    "doesnt",
    "didnt",
    "wont",
    "isnt",
    "arent",
    "wasnt",
    "werent",
}


def _words(text):
    return re.findall(r"[^\W_]+", text.casefold().replace("’", "").replace("'", ""))


def _phrase_words(text):
    return tuple(_words(text))


def context_allowed(original, candidate, phrases):
    old, new = _words(original), _words(candidate)
    if old == new:
        return True
    phrase_set = {_phrase_words(p) for p in phrases if _phrase_words(p)}
    terms = {w for p in phrase_set for w in p}
    from difflib import SequenceMatcher

    for tag, i1, i2, j1, j2 in SequenceMatcher(
        None, old, new, autojunk=False
    ).get_opcodes():
        if tag == "equal":
            continue
        old_seg, new_seg = old[i1:i2], new[j1:j2]
        if not new_seg:
            return False
        folded = tuple(new_seg)
        if folded in phrase_set or (len(new_seg) == 1 and folded[0] in terms):
            if any(w in NEGATIONS for w in old_seg):
                return False
            continue
        return False
    return True


def context_bonus(text, phrases):
    tokens = _words(text)
    total = 0.0
    for phrase in phrases:
        needle = _words(phrase)
        if not needle:
            continue
        count = sum(
            1
            for i in range(len(tokens) - len(needle) + 1)
            if tokens[i : i + len(needle)] == needle
        )
        total += 1.3 * len(needle) * count
    return total


def select_chunks(chunks, phrases=()):
    texts = alternatives([{"chunks": chunks}])
    values = infer(texts)
    scores = {
        text: -sum(sum(group) / len(group) for group in logits)
        for text, logits in zip(texts, values, strict=True)
    }

    def select(chunk):
        baseline = max(chunk, key=chunk.get)
        default = baseline
        if all(t in scores for t in chunk):
            default = max(chunk, key=lambda t: chunk[t] + 0.4 * scores[t])
        if not phrases:
            return default
        # Guard against the normal selected transcript, not Medium's raw
        # argmax: a hotword must not freeze an unrelated disfluent candidate
        # or discard an ELECTRA repair.
        allowed = [t for t in chunk if context_allowed(default, t, phrases)]
        if not allowed:
            return default
        if not all(t in scores for t in allowed):
            return max(
                allowed,
                key=lambda t: chunk[t] + context_bonus(t, phrases),
            )
        return max(
            allowed,
            key=lambda t: chunk[t] + 0.4 * scores[t] + context_bonus(t, phrases),
        )

    return " ".join(select(c) for c in chunks)
