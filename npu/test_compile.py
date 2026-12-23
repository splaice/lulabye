"""Fail before publication on contention, wrong IR, or compiler failure."""
import fcntl
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as tmp:
    sandbox = Path(tmp)
    (sandbox / "npu").mkdir()
    script = sandbox / "npu/compile.py"
    shutil.copy2(root / "npu/compile.py", script)
    (sandbox / "sdk").symlink_to(root / "sdk")
    out = sandbox / ".build/npu-ir"
    (out / "ctc").mkdir(parents=True)
    cache = out / "ctc/NPU.blob"
    cache.write_bytes(b"previous cache")

    def reject(reason):
        result = subprocess.run([sys.executable, script], capture_output=True, timeout=15)
        assert result.returncode == 1 and reason in result.stderr, result.stderr[-400:]
        assert cache.read_bytes() == b"previous cache"

    with (out / "prepare.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        reject(b"already running")
    (out / "model.xml").write_bytes(b"invalid")
    (out / "model.bin").symlink_to(root / ".build/npu-ir/model.bin")
    reject(b"Unexpected IR")
    shutil.copyfile(root / ".build/npu-ir/model.xml", out / "model.xml")
    (out / "compile").symlink_to("/usr/bin/false")
    reject(b"dependency check failed")
print("Cache preserved on lock contention, wrong IR and compiler failure")
