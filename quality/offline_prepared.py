"""Exercise a prepared runtime runtime offline (real workers, sockets denied)."""

import os
import subprocess
import sys
import tempfile
import time
from array import array
from pathlib import Path
import wave

from offline import deny_sockets
from voting import words


def fixture_f32(path):
    with wave.open(str(path), "rb") as wav:
        pcm = array("h", wav.readframes(wav.getnframes()))
    return array("f", (x / 32768 for x in pcm)).tobytes()


def main():
    app = Path(sys.argv[1]).resolve()
    env = {k: v for k, v in os.environ.items() if not k.startswith("LULABYE_")}
    with tempfile.TemporaryDirectory() as sample_dir:
        sample_dir = Path(sample_dir)
        path = sample_dir / "speech.wav"
        subprocess.run(
            [
                "ffmpeg", "-loglevel", "error", "-y",
                "-i", "/usr/share/sounds/alsa/Front_Center.wav",
                "-ar", "16000", "-ac", "1", str(path),
            ],
            check=True,
        )
        outputs = {}
        for mode in ("fast", "accurate"):
            proc = subprocess.run(
                [str(app), "file", str(path), "--mode", mode],
                env=env,
                capture_output=True,
                text=True,
                timeout=30,
                preexec_fn=deny_sockets,
            )
            if proc.returncode != 0 or not proc.stdout.strip():
                raise SystemExit(f"offline file {mode} failed: {proc.stderr[:200]}")
            outputs[mode] = proc.stdout.strip()
        expected = outputs["accurate"]
        if not words(expected):
            raise SystemExit("empty offline transcript")
        samples = fixture_f32(path)

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        runtime = tmp / "run"
        runtime.mkdir()
        (runtime / "lulabye.held").touch()
        bin_dir = tmp / "bin"
        bin_dir.mkdir()
        recorder = bin_dir / "pw-record"
        recorder.write_text(
            "#!/usr/bin/python3 -ISB\n"
            "import os, pathlib, time\n"
            f"os.write(1, {samples!r})\n"
            "pathlib.Path('started').touch()\n"
            "time.sleep(20)\n"
        )
        recorder.chmod(0o700)
        wl_copy = bin_dir / "wl-copy"
        wl_copy.write_text('#!/bin/sh\ncat > "$HOME/copied"\n')
        wl_copy.chmod(0o700)
        env2 = dict(
            env,
            HOME=str(tmp),
            XDG_RUNTIME_DIR=str(runtime),
            PATH=str(bin_dir) + ":/usr/bin",
            LULABYE_NO_DUST="1",
        )
        with subprocess.Popen(
            [str(app), "hold", "--mode", "accurate"],
            env=env2,
            cwd=tmp,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            preexec_fn=deny_sockets,
        ) as proc:
            started = tmp / "started"
            for _ in range(300):
                if started.exists():
                    break
                if proc.poll() is not None:
                    break
                time.sleep(0.02)
            if not started.exists():
                proc.kill()
                out, err = proc.communicate()
                raise SystemExit(f"offline capture did not start: {err[-300:]}")
            (runtime / "lulabye.held").unlink()
            out, err = proc.communicate(timeout=30)
            if proc.returncode or (tmp / "copied").read_bytes().decode() != expected:
                raise SystemExit(f"offline capture failed: {err[-300:]}")
        leftovers = [
            str(p)
            for p in Path("/proc").iterdir()
            if p.name.isdigit()
            and (p / "cmdline").is_file()
            and str(app.resolve().parent).encode() in (p / "cmdline").read_bytes()
        ]
        if leftovers:
            raise SystemExit(f"orphan processes after offline capture: {leftovers}")
    print("Offline prepared file and capture checks passed (sockets denied)")


if __name__ == "__main__":
    main()
