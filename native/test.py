"""Exercise the real native process using isolated desktop stand-ins."""
from pathlib import Path
import os
import sys
import shutil
import subprocess as sp
import tempfile
import time

root = Path(__file__).resolve().parents[1]
direct = sys.argv[1:] == ["--direct"]
exe = root / ("lulabye-desktop" if direct else "lulabye-native")
device = "CTC"
backend = ["--device", device]

with tempfile.TemporaryDirectory() as temp:
    d = Path(temp)
    config = d / "rules.toml"
    config.write_text('capitalize = false\npunctuate = false\n[replacements]\n"front left" = "Test"\n')
    env = dict(os.environ, PATH=temp, XDG_RUNTIME_DIR=temp, LULABYE_CONFIG=str(config))
    env.pop("DBUS_SESSION_BUS_ADDRESS", None)
    # Isolate even the optional renderer and executable-relative assets.
    shutil.copy2(exe, d / "worker")
    exe = d / "worker"
    (d / "ctc").symlink_to(root / "ctc")
    (d / "sdk").symlink_to(root / "sdk")
    env["WAYLAND_DISPLAY"] = "mock"
    env.pop("LULABYE_NO_DUST", None)
    for tool, body in {
        "lulabye-dust": "/usr/bin/cat >levels",
        "pw-record": "/usr/bin/cat fixture.raw\necho $$ >pid\nexec /usr/bin/sleep 20",
        "wtype": 'test "$*" = "-" || exit 1\n/usr/bin/cat >typed',
        "wl-copy": "/usr/bin/cat >copied",
    }.items():
        path = d / tool
        path.write_text("#!/bin/sh\n" + body + "\n")
        path.chmod(0o700)
    sp.run(["ffmpeg", "-loglevel", "error", "-i", "/usr/share/sounds/alsa/Front_Left.wav",
            "-ar", "16000", "-ac", "1", "-f", "f32le", d / "fixture.raw"], check=True)

    def run(*args, status=0):
        r = sp.run([exe, *args], cwd=d, env=env, capture_output=True, timeout=10)
        assert r.returncode == status and not r.stdout and b"front left" not in r.stderr, r

    sp.run(["/usr/bin/lua", root/"native/shortcut.lua", root/"lulabye.lua"],
           env=dict(env, HOME=temp, LULABYE_NATIVE="1"), check=True)
    run("doctor", *backend)
    run("hold")
    run("stop")
    run("file", status=1)
    run("file", "missing", "--device", "CPU", status=1)
    run("toggle", "--device", status=1)
    for mode in ("hold", "toggle", "start"):
        marker = d / "lulabye.held"
        marker.touch()
        pid = d / "pid"
        args = [exe, mode, *backend]
        if mode != "toggle":
            args.append("--type")
        with sp.Popen(args, cwd=d, env=env, stdout=sp.PIPE, stderr=sp.PIPE) as worker:
            try:
                for _ in range(250):
                    if pid.exists() and pid.stat().st_size:
                        break
                    time.sleep(.01)
                recorder = int(pid.read_text())
                run("start")
                if mode == "hold":
                    marker.unlink()
                else:
                    run("stop" if mode == "start" else "toggle")
                out, err = worker.communicate(timeout=10)
                assert worker.returncode == 0 and not out and b"Test" not in err, err
                assert not Path(f"/proc/{recorder}").exists()
                target = d / ("copied" if mode == "toggle" else "typed")
                assert target.read_bytes() == b"Test"
                levels = (d / "levels").read_bytes()
                assert 0 < len(levels) < 64
                (d / "levels").unlink()
                target.unlink()
                pid.unlink()
            finally:
                if worker.poll() is None:
                    worker.kill()
    (d / "pw-record").write_text("#!/bin/sh\nexit 1\n")
    run("toggle", *backend, status=1)
    # After recorder failure the lock must be reusable and failed typing
    # must never fall back to the clipboard.
    sp.run(["ffmpeg", "-loglevel", "error", "-f", "f32le", "-ar", "16000",
            "-i", d/"fixture.raw", d/"sample.wav"], check=True)
    (d/"wtype").write_text("#!/bin/sh\nexit 1\n")
    run("file", "sample.wav", "--type", *backend, status=1)
    run("stop")
    assert not (d / "typed").exists() and not (d / "copied").exists()
print("Standalone CLI, hold, toggle, start/stop, privacy, delivery and failure passed")
