#!/usr/bin/env python3
"""File-mode rejection tests without a microphone, model download or delivery."""
import os
from pathlib import Path
import subprocess
import tempfile
import wave

binary = Path(__file__).resolve().parents[1] / "lulabye-blood"
env = os.environ.copy()
env.pop("DBUS_SESSION_BUS_ADDRESS", None)


def reject(*args, message=b"lulabye:"):
    result = subprocess.run([binary, *args], env=env, capture_output=True, timeout=10)
    if result.returncode != 1 or result.stdout or message not in result.stderr:
        raise RuntimeError((args, result))


with tempfile.TemporaryDirectory() as directory:
    path = Path(directory) / "sample.wav"
    reject("file", path)
    reject("file", path, "--device", "CPU", message=b"Expected CTC")
    reject("file", path, "--type", message=b"without --type")
    for rate, channels, frames in [(8000, 1, 8000), (16000, 2, 8000),
                                   (16000, 1, 1920001), (16000, 1, 0)]:
        with wave.open(str(path), "wb") as output:
            output.setparams((channels, 2, rate, frames, "NONE", ""))
            output.writeframes(b"\x01\x00" * channels * frames)
        reject("file", path, "--device", "CTC")
print("Invalid file and CLI cases passed")
