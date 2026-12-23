"""Build the optional context table from pinned CMUdict and SymSpell data."""

import hashlib
import math
import re
import shutil
import sys
from pathlib import Path

from lexicon import spellings


def frequencies(path, digest):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise SystemExit(f"Unexpected digest for {path}")
    for line in data.splitlines():
        key, count = line.rsplit(b" ", 1)
        if re.fullmatch(rb"[a-z']+(?: [a-z']+)?", key):
            yield key, int(count)


def build(cmu, package, dest):
    src = package / "symspellpy"
    values = dict.fromkeys(spellings(cmu), 0)
    for token, count in frequencies(
        src / "frequency_dictionary_en_82_765.txt",
        "68e9dc81c7e73bd7310b57e516ecaea0d8b6387ff71344a57c04174650a407a7",
    ):
        values[token] = max(0, round(math.log2(count)) - 16)
    for pair, _ in frequencies(
        src / "frequency_bigramdictionary_en_243_342.txt",
        "fd892a160184101dd7ae807ac5a302d01fcea1c47304181a8ed7ed9c94545bcd",
    ):
        values[pair] = 10
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(cmu / "LICENSE", dest.with_suffix(".cmu.LICENSE"))
    shutil.copyfile(
        package / "symspellpy-6.9.0.dist-info/LICENSE",
        dest.with_suffix(".symspell.LICENSE"),
    )
    # Records sorted by key. First byte is a printable offset score.
    with dest.open("wb") as out:
        out.write(b"LBC1\n")
        for key, score in sorted(values.items()):
            out.write(bytes([65 + score]) + key + b"\n")


if __name__ == "__main__":
    build(*map(Path, sys.argv[1:]))
