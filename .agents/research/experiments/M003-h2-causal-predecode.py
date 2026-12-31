"""M003 H2 isolated prototype: pre-decode completed LulaBye causal chunks.

Simulates recording-time processing using the existing release-66 driver on
temp chunk WAVs, verifies chunk outputs concatenate to the full-file output,
and estimates release-time work under paced recording availability. No
production files or protocol changed.
"""

import argparse
import hashlib
import json
import subprocess
import tempfile
import time
import wave
from array import array
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DEFAULT_APP = ROOT / ".build/lulabye-66/usr/lib/lulabye/lulabye"


def window_energy(samples, end):
    return sum(x * x for x in samples[end - 960 : end])


def cut(samples, pos=0):
    length = len(samples) - pos
    if length <= 128000:
        return length
    tail = length - 4000
    start = tail if tail < 128000 else 128000
    best_end = start
    best_energy = window_energy(samples, pos + start)
    end = start - 160
    while end > 96000:
        energy = window_energy(samples, pos + end)
        if energy < best_energy:
            best_energy = energy
            best_end = end
        end -= 160
    return best_end - 480


def chunks(samples):
    out = []
    pos = 0
    while pos < len(samples):
        size = cut(samples, pos)
        out.append((pos, pos + size))
        pos += size
    return out


def read_f32(path):
    with wave.open(str(path), "rb") as w:
        if (w.getframerate(), w.getnchannels(), w.getsampwidth()) != (16000, 1, 2):
            raise ValueError(f"Expected mono 16 kHz PCM16: {path}")
        pcm = array("h", w.readframes(w.getnframes()))
    return array("f", (x / 32768 for x in pcm))


def run_file(app, path, mode):
    start = time.monotonic()
    proc = subprocess.run(
        [str(app), "file", str(path), "--mode", mode, "--raw"],
        capture_output=True,
        text=True,
        timeout=40,
        check=True,
    )
    return proc.stdout.strip(), time.monotonic() - start


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--audio", type=Path, default=ROOT / ".build/quality/long.wav")
    parser.add_argument("--mode", choices=("fast", "accurate"), default="accurate")
    parser.add_argument("--app", type=Path, default=DEFAULT_APP)
    parser.add_argument("--out", type=Path, default=ROOT / ".build/research/h2/result.json")
    args = parser.parse_args()
    samples = read_f32(args.audio)
    spans = chunks(samples)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        full_text, full_wall = run_file(args.app, args.audio, args.mode)
        with wave.open(str(args.audio), "rb") as src:
            params = src.getparams()
            frames = src.readframes(src.getnframes())
        chunk_rows = []
        for i, (start, end) in enumerate(spans):
            path = tmp / f"{i}.wav"
            with wave.open(str(path), "wb") as dst:
                dst.setparams(params)
                dst.writeframes(frames[start * 2 : end * 2])
            text, wall = run_file(args.app, path, args.mode)
            chunk_rows.append(
                {
                    "i": i,
                    "start_s": start / 16000,
                    "end_s": end / 16000,
                    "available_s": min(len(samples), start + 132000) / 16000,
                    "text": text,
                    "digest": hashlib.sha256(text.encode()).hexdigest(),
                    "wall_s": round(wall, 4),
                }
            )
        joined = " ".join(r["text"] for r in chunk_rows)
        full_words = full_text.split()
        joined_words = joined.split()
        # Compare word tokens ignoring punctuation/case; exact surface may differ at cuts.
        import re

        norm = lambda s: re.findall(r"[^\W_]+", s.casefold())
        exact = joined == full_text
        word_equal = norm(joined) == norm(full_text)
        recording_s = len(samples) / 16000
        # Pace simulation: chunks become dispatchable when their boundary is known
        # and their audio has arrived; a single worker processes them in order.
        busy = 0.0
        predecoded = 0
        for r in chunk_rows:
            start = max(r["available_s"], busy)
            finish = start + r["wall_s"]
            r["sim_start_s"] = round(start, 3)
            r["sim_finish_s"] = round(finish, 3)
            busy = finish
            if finish <= recording_s:
                predecoded += 1
        tail_rows = [r for r in chunk_rows if r["sim_finish_s"] > recording_s]
        post_release_s = max(0.0, busy - recording_s)
        out = {
            "audio": str(args.audio),
            "mode": args.mode,
            "duration_s": round(recording_s, 3),
            "chunks": len(spans),
            "chunk_spans": [
                [round(s / 16000, 3), round(e / 16000, 3)] for s, e in spans
            ],
            "full_wall_s": round(full_wall, 4),
            "full_digest": hashlib.sha256(full_text.encode()).hexdigest(),
            "joined_digest": hashlib.sha256(joined.encode()).hexdigest(),
            "exact_text_equal": exact,
            "word_sequence_equal": word_equal,
            "full_words": len(full_words),
            "joined_words": len(joined_words),
            "predecoded_chunks": predecoded,
            "predecoded_fraction": round(predecoded / len(chunk_rows), 3),
            "simulated_release_to_end_s": round(post_release_s, 4),
            "chunk_rows": chunk_rows,
        }
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(out, indent=2))
        print(
            json.dumps(
                {k: v for k, v in out.items() if k != "chunk_rows"}, indent=2
            )
        )
        if not word_equal:
            for i, (a, b) in enumerate(zip(norm(full_text), norm(joined), strict=False)):
                if a != b:
                    print("first word mismatch", i, a, b)
                    break


if __name__ == "__main__":
    main()
