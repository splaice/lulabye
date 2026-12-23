"""Select two clips per reader deterministically from each LibriSpeech test split."""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pyarrow.parquet as pq

base = Path(".build/quality")
audio = base / "audio"
audio.mkdir(exist_ok=True)
splits = []
validation = "--validation" in sys.argv
extra = "--extra" in sys.argv
fresh = "--fresh" in sys.argv
holdout = "--holdout" in sys.argv
if sum((fresh, extra, holdout)) > 1:
    raise SystemExit("Choose one sample")
offset = 6 if holdout else 4 if fresh else 2 if extra else 0
prefix = "validation-" if validation else ""
digests = [
    ("clean", "7113aa4c3cf963fb54697145719a7725f984c8836d1c494a554cbb9f1a017df0"),
    ("other", "38e0c86a8104585c577badd707ca4331e20fa2c645f46180af0b7bcdecff9249"),
]
if validation:
    digests = [
        ("clean", "c816e936fed8b83d5e3de28795bff1bcd3b46b3f1a5815bad4395d20186a9770"),
        ("other", "bcc1554c0d29e7e7f6902886ccdc089cc2cd3ce21b8396e62722bc7652cfcd06"),
    ]
for split, digest in digests:
    path = base / (prefix + split + ".parquet")
    if not path.exists():
        url = (
            "https://huggingface.co/datasets/openslr/librispeech_asr/resolve/71cacbfb7e2354c4226d01e70d77d5fca3d04ba1/all/"
            + ("validation." if validation else "test.")
        )
        subprocess.run(
            ["curl", "-fsSL", url + split + "/0000.parquet", "-o", path], check=True
        )
    with path.open("rb") as src:
        if hashlib.file_digest(src, "sha256").hexdigest() != digest:
            raise SystemExit("Invalid LibriSpeech digest")
    readers = {}
    for batch in pq.ParquetFile(path).iter_batches(32):
        for r in batch.to_pylist():
            clips = readers.setdefault(r["speaker_id"], [])
            clips.append((hashlib.sha256(r["id"].encode()).digest(), r))
            clips.sort(key=lambda x: x[0])
            del clips[2+offset:]
    rows = []
    for i in range(2):
        for reader in sorted(readers):
            r = readers[reader][i+offset][1]
            dest = audio / (r["id"] + ".wav")
            subprocess.run(
                [
                    "ffmpeg",
                    "-loglevel",
                    "error",
                    "-y",
                    "-i",
                    "pipe:0",
                    "-ac",
                    "1",
                    "-ar",
                    "16000",
                    dest,
                ],
                input=r["audio"]["bytes"],
                check=True,
            )
            rows.append(
                {
                    "split": split,
                    "reader": reader,
                    "id": r["id"],
                    "text": r["text"],
                    "sha256": hashlib.sha256(dest.read_bytes()).hexdigest(),
                }
            )
    splits.append(rows)
assert list(map(len, splits)) == [80, 66]
rows = [r for pair in zip(*splits) for r in pair] + splits[0][66:]
if validation:
    original = json.loads((base / "manifest.json").read_text())
    assert {r["reader"] for r in rows}.isdisjoint(r["reader"] for r in original)
for previous in ("", "extra-", "fresh-")[: offset // 2]:
    earlier = json.loads((base / (prefix + previous + "manifest.json")).read_text())
    assert {r["id"] for r in earlier}.isdisjoint(r["id"] for r in rows)
prefix += "holdout-" if holdout else "fresh-" if fresh else "extra-" if extra else ""
(base / (prefix + "manifest.json")).write_text(json.dumps(rows, indent=2))
