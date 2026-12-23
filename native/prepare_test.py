"""Build an isolated model cache and check import and failed update behavior."""
from pathlib import Path
import fcntl
import os
import shutil
import subprocess as sp
import sys
import tempfile

root = Path(__file__).resolve().parents[1]
device = sys.argv[1]
assert device == "NPU"
mode = "CTC"
with tempfile.TemporaryDirectory() as td:
    d = Path(td)
    exe = d / "lulabye-native"
    shutil.copy2(root / exe.name, exe)
    (d / "sdk").symlink_to(root / "sdk")
    model = d / "ctc"
    model.mkdir()
    for name in ("model.onnx", "tokens.txt"):
        (model / name).symlink_to(root / "ctc" / name)
    env = dict(os.environ, LULABYE_CONFIG=str(root / "vocabulary.toml"))
    env.pop("LULABYE_CHECK_BUDGET", None)
    def run(*args, status=0, binary=exe):
        result = sp.run([binary,*args], cwd=d, env=env, capture_output=True,timeout=120)
        assert result.returncode == status, (args,result.returncode,result.stderr[-500:])
        return result.stdout

    run("prepare-ctc", "invalid", status=1)
    run("prepare-ctc", device)
    blob = model / f"{device}.blob"
    initial = blob.read_bytes()
    print(device, len(initial),"bytes",flush=True)
    run("doctor","--device",mode)
    sp.run(["ffmpeg","-loglevel","error","-i","/usr/share/sounds/alsa/Front_Left.wav",
            "-ar","16000","-ac","1",d/"input.wav"],check=True)
    args = ["file","input.wav","--device",mode,"--raw"]
    output = run(*args)
    assert output and output == run(*args,binary=root/"lulabye")
    with (model / f"{device}.lock").open("r") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        run("prepare-ctc",device,status=1)
    (model/"model.onnx").unlink()
    run("prepare-ctc",device,status=1)
    assert not list(model.glob("*.part-*"))
    assert blob.read_bytes() == initial and run(*args) == output
    print("Fresh cache, parity, lock contention and atomic failure passed")
