"""Check loaded libraries and fail-closed cache handling on public audio."""
import os
from pathlib import Path
import shutil
import subprocess as sp
import tempfile
import sys
import hashlib

root = Path(__file__).resolve().parents[1]
if sys.argv[1:] == ["--ir"]:
    root = root / ".build/npu-ir"
with tempfile.TemporaryDirectory() as tmp:
    work = Path(tmp)
    desktop = sys.argv[1:] == ["--desktop"]
    exe = work / ("lulabye-desktop" if desktop else "lulabye-npu")
    if desktop:
        helper = work / "lulabye-native"
        helper.write_text('#!/bin/sh\n: > "$0.called"\nexit 1\n')
        helper.chmod(0o700)
    shutil.copy2(root / exe.name, exe)
    cache = work / "ctc"
    cache.mkdir()
    shutil.copy2(root / "ctc/tokens.txt", cache)
    clip = work / "clip.wav"
    sp.run(["ffmpeg", "-loglevel", "error", "-i", "/usr/share/sounds/alsa/Front_Left.wav",
            "-ar", "16000", "-ac", "1", clip], check=True)

    def run(ok=False, *args):
        proc = sp.run([exe, "file", clip, "--raw", *args], capture_output=True,
                      env=dict(os.environ, LD_DEBUG="libs", LULABYE_CHECK_BUDGET="1"),
                      timeout=20)
        assert proc.returncode == (0 if ok else 1)
        assert bool(proc.stdout.strip()) == ok
        loaded = [line for line in proc.stderr.splitlines() if b"calling init:" in line]
        assert loaded and not any(b"openvino" in line.lower() for line in loaded)
        assert any(b"libze_intel_npu.so" in line for line in loaded) == ok

    model = cache / "NPU.blob"
    run()
    model.write_bytes(b"short")
    run()
    shutil.copyfile(root / "ctc/NPU.blob", model)
    digest = hashlib.sha256(model.read_bytes()).digest()
    run(True)
    assert hashlib.sha256(model.read_bytes()).digest() == digest
    if not desktop:
        run(False, "--device", "CTC-CPU")
    with model.open("r+b", buffering=0) as f:
        for offset in (0, -13, -1):
            index = offset % model.stat().st_size
            f.seek(index)
            old = f.read(1)
            f.seek(index)
            f.write(bytes([old[0] ^ 1]))
            run()
            f.seek(index)
            f.write(old)
    if desktop:
        called = work / "lulabye-native.called"
        assert not called.exists()
        run(False, "--device", "CTC-CPU")
        assert not called.exists()
        for args in (["prepare-ctc","CPU"],["doctor","--device","CTC-CPU"],["start","--device","CPU"]):
            reject = sp.run([exe,*args],env={"PATH":str(work)},capture_output=True,timeout=3)
            assert reject.returncode == 1 and not reject.stdout and not called.exists()
print("Direct NPU loader and cache checks passed")
