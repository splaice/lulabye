"""Shared WordPiece encoding, NPU packet format and ELECTRA scoring."""

import math
import re
import struct
import subprocess
from functools import lru_cache
from pathlib import Path

work = Path(__file__).resolve().parent / "electra"
if work.parent.name == "quality":
    work = work.parent.parent / ".build/quality/electra"

@lru_cache(maxsize=1)
def vocabulary():
    import hashlib

    data = (work / "vocab.txt").read_bytes()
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


def select_chunks(chunks):
    texts = alternatives([{"chunks": chunks}])
    values = infer(texts)
    scores = {
        text: -sum(sum(group) / len(group) for group in logits)
        for text, logits in zip(texts, values, strict=True)
    }

    def select(chunk):
        if not all(t in scores for t in chunk):
            return max(chunk, key=chunk.get)
        return max(chunk, key=lambda t: chunk[t] + 0.4 * scores[t])

    return " ".join(select(c) for c in chunks)
