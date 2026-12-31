"""Private Sway session. No access to the user's compositor or clipboard."""
from pathlib import Path
import os
import sys
import subprocess as sp
import tempfile
import time

root = Path(__file__).resolve().parents[1]
direct = sys.argv[1:] in (["--direct"], ["--timing"])
exe = root / ("lulabye-desktop" if direct else "lulabye-native")
if sys.argv[1:] in (["--timing"], ["--candidate"]) and "LULABYE_TEST_CANDIDATE" in os.environ:
    exe = Path(os.environ["LULABYE_TEST_CANDIDATE"])
device = "CTC"
with tempfile.TemporaryDirectory() as tmp:
    d = Path(tmp)
    env = dict(PATH="/usr/bin", XDG_RUNTIME_DIR=tmp, HOME=tmp,
               XDG_CONFIG_HOME=tmp, WLR_BACKENDS="headless", WLR_RENDERER="pixman",
               WLR_LIBINPUT_NO_DEVICES="1", LANG="C.UTF-8", LULABYE_NO_DUST="1",
               LULABYE_CONFIG=str(root/"vocabulary.toml"))
    (d/"config").write_text("xwayland disable\ndefault_border none\n")
    (d/"receiver").write_text("""#!/usr/bin/python3
import tty, os, select
tty.setraw(0)
open("ready", "w").close()
data = b""
while select.select([0], [], [], 10 if not data else 0.5)[0]:
    data += os.read(0, 1024)
open("received", "wb").write(data)
""")
    (d/"receiver").chmod(0o700)
    def wait_for(path):
        for _ in range(250):
            if path.exists():
                return
            time.sleep(.02)
        raise RuntimeError(f"Timed out waiting for {path.name}")

    def run(*args):
        return sp.run(args, cwd=d, env=env, capture_output=True, check=True, timeout=15).stdout

    expected = b"Front left."
    if sys.argv[1:] == ["--candidate"]:
        env["LULABYE_MODE"] = os.environ["LULABYE_MODE"]
        (d/"speech.wav").write_bytes((root/".build/quality/audio/237-134500-0027.wav").read_bytes())
        expected = b"Marie's face fell under his brooding gaze."
    else:
        run("ffmpeg", "-loglevel", "error", "-i", "/usr/share/sounds/alsa/Front_Left.wav",
            "-ar", "16000", "-ac", "1", "speech.wav")
    config = ["sway", "--unsupported-gpu", "-c", d/"config"]
    with sp.Popen(config, env=env, cwd=d, stdout=sp.DEVNULL) as compositor:
        try:
            wait_for(d/"wayland-1")
            env["WAYLAND_DISPLAY"] = "wayland-1"
            assert (d/env["WAYLAND_DISPLAY"]).is_socket()
            with sp.Popen(["foot", "-c", "/dev/null", d/"receiver"], cwd=d, env=env,
                          stdout=sp.DEVNULL) as terminal:
                try:
                    wait_for(d/"ready")
                    run(exe, "file", "speech.wav", "--device", device, "--type")
                    wait_for(d/"received")
                    assert (d/"received").read_bytes() == expected
                finally:
                    terminal.terminate()
            if sys.argv[1:] == ["--timing"] or (sys.argv[1:] == ["--candidate"] and os.getenv("LULABYE_CANDIDATE_TIMING")):
                from release_time import benchmark
                benchmark(root, d, env, wait_for, run)
            # Replace only the audio source. Use the real compositor and clipboard.
            run("ffmpeg", "-loglevel", "error", "-y", "-i", "speech.wav", "-f", "f32le", "fixture")
            (d/"started").unlink(missing_ok=True)
            fake = d/"pw-record"
            fake.write_text("#!/bin/sh\ncat fixture\ntouch started\nexec sleep 10\n")
            fake.chmod(0o700)
            env["PATH"] = tmp + ":/usr/bin"
            with sp.Popen([exe,"start","--device",device], cwd=d, env=env,
                          stdout=sp.DEVNULL) as p:
                try:
                    wait_for(d/"started")
                    run(exe,"stop")
                    assert p.wait(10) == 0
                    assert run("wl-paste","-n") == expected
                finally:
                    p.terminate()
            if sys.argv[1:] == ["--candidate"]:
                # Exercise detached Omarchy start/stop and typed output together.
                adapter = exe.resolve().with_name("omarchy-dictation-lulabye")
                for name in ("started", "received", "ready"):
                    (d/name).unlink(missing_ok=True)
                with sp.Popen(["foot", "-c", "/dev/null", d/"receiver"], cwd=d, env=env,
                              stdout=sp.DEVNULL) as terminal:
                    try:
                        wait_for(d/"ready")
                        run(adapter, "start")
                        wait_for(d/"started")
                        run(adapter, "stop")
                        wait_for(d/"received")
                        assert (d/"received").read_bytes() == expected
                    finally:
                        terminal.terminate()
                if os.getenv("LULABYE_TEST_VERBATIM"):
                    # Replay a recognizer result through the packaged driver and
                    # real virtual keyboard. No Return, escape or clipboard changes.
                    import shutil
                    test = d/"verbatim"
                    (test/"fastconformer").mkdir(parents=True)
                    for name in ("driver","lulabye_driver.py","prose.py","voting.py","vocabulary.toml"):
                        source = exe.resolve().parent / name
                        if source.exists():
                            shutil.copy(source, test / name)
                    mock = test/"fastconformer/worker"
                    mock.write_text("#!/bin/sh\necho 'Um, Friday, I mean Saturday. New paragraph. Actually, make that four.'\n")
                    mock.chmod(0o700)
                    (test/"vad").mkdir()
                    vad_stub = test/"vad/worker"
                    vad_stub.write_text("#!/bin/sh\nif [ \"${1-}\" = stream ]; then cat >/dev/null; fi\nprintf '0 4000\\n'\n")
                    vad_stub.chmod(0o700)
                    for name in ("received","ready"):
                        (d/name).unlink(missing_ok=True)
                    with sp.Popen(["foot","-c","/dev/null",d/"receiver"],cwd=d,env=env,
                                  stdout=sp.DEVNULL) as terminal:
                        try:
                            wait_for(d/"ready")
                            run(test/"driver","file","speech.wav","--mode","fast","--type")
                            wait_for(d/"received")
                            assert (d/"received").read_bytes()==b"Um, Friday, I mean Saturday. New paragraph. Actually, make that four."
                            assert run("wl-paste","-n")==expected
                        finally:
                            terminal.terminate()
                    print("Spoken words preserved without Return or clipboard changes")
        finally:
            compositor.terminate()
print("Private Sway typing and clipboard passed")
