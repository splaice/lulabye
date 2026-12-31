"""Run repeated real prepared-runtime sessions and report reliability counts."""

import argparse
import math
import os
import subprocess
import tempfile
import time
from array import array
from pathlib import Path
import wave


def sample_f32(path):
    with wave.open(str(path), "rb") as wav:
        pcm = array("h", wav.readframes(wav.getnframes()))
    return array("f", (x / 32768 for x in pcm)).tobytes()


def wilson_lower(passed, total, z=1.96):
    if not total:
        return 0.0
    p = passed / total
    denom = 1 + z * z / total
    centre = p + z * z / (2 * total)
    margin = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total))
    return max(0.0, (centre - margin) / denom)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("app", type=Path)
    parser.add_argument("--sessions", type=int, default=100)
    parser.add_argument("--mode", choices=("file", "capture", "recovery"), default="capture")
    args = parser.parse_args()
    app = args.app.resolve()
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        sample = tmp / "speech.wav"
        subprocess.run(
            [
                "ffmpeg", "-loglevel", "error", "-y",
                "-i", "/usr/share/sounds/alsa/Front_Center.wav",
                "-ar", "16000", "-ac", "1", str(sample),
            ],
            check=True,
        )
        env = {k: v for k, v in os.environ.items() if not k.startswith("LULABYE_")}
        expected = subprocess.check_output(
            [str(app), "file", str(sample), "--mode", "accurate"],
            env=env, text=True, timeout=30
        ).strip()
        passed = 0
        start = time.monotonic()
        if args.mode == "file":
            modes = ("file",)
        else:
            modes = ("capture",)
        if args.mode == "file":
            for _ in range(args.sessions):
                proc = subprocess.run(
                    [str(app), "file", str(sample), "--mode", "accurate"],
                    env=env, capture_output=True, text=True, timeout=30
                )
                passed += proc.returncode == 0 and proc.stdout.strip() == expected
        else:
            data = sample_f32(sample)
            runtime = tmp / "run"
            runtime.mkdir()
            bindir = tmp / "bin"
            bindir.mkdir()
            recorder = bindir / "pw-record"
            recorder.write_text(
                "#!/usr/bin/python3 -ISB\n"
                "import os, pathlib, time\n"
                f"os.write(1, {data!r})\n"
                "pathlib.Path('started').touch()\n"
                "time.sleep(20)\n"
            )
            recorder.chmod(0o700)
            wl_copy = bindir / "wl-copy"
            wl_copy.write_text('#!/bin/sh\ncat > "$HOME/copied"\n')
            wl_copy.chmod(0o700)
            cap_env = dict(
                env,
                HOME=str(tmp),
                XDG_RUNTIME_DIR=str(runtime),
                PATH=str(bindir) + ":/usr/bin",
                LULABYE_NO_DUST="1",
            )
            failbin = tmp / "failbin"
            failbin.mkdir()
            fail_rec = failbin / "pw-record"
            fail_rec.write_text("#!/bin/sh\nexit 1\n")
            fail_rec.chmod(0o700)
            fail_copy = failbin / "wl-copy"
            fail_copy.write_text('#!/bin/sh\ncat > "$HOME/wrong"\n')
            fail_copy.chmod(0o700)
            fail_env = dict(cap_env, PATH=str(failbin) + ":/usr/bin")

            def run_capture(env, expect):
                (runtime / "lulabye.held").touch()
                (tmp / "started").unlink(missing_ok=True)
                (tmp / "copied").unlink(missing_ok=True)
                (tmp / "wrong").unlink(missing_ok=True)
                proc = subprocess.Popen(
                    [str(app), "hold", "--mode", "accurate"],
                    env=env, cwd=tmp,
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                )
                ok = False
                try:
                    if expect:
                        started = tmp / "started"
                        for _ in range(300):
                            if started.exists():
                                break
                            if proc.poll() is not None:
                                break
                            time.sleep(0.01)
                        if started.exists():
                            (runtime / "lulabye.held").unlink()
                            proc.communicate(timeout=30)
                            copied = tmp / "copied"
                            ok = (
                                proc.returncode == 0
                                and copied.exists()
                                and copied.read_text().strip() == expected
                            )
                    else:
                        proc.communicate(timeout=30)
                        ok = (
                            proc.returncode != 0
                            and not (tmp / "copied").exists()
                            and not (tmp / "wrong").exists()
                        )
                finally:
                    (runtime / "lulabye.held").unlink(missing_ok=True)
                    if proc.poll() is None:
                        proc.kill()
                        proc.wait()
                return ok

            for i in range(args.sessions):
                if args.mode == "recovery":
                    failed = run_capture(fail_env, False)
                    passed += failed and run_capture(cap_env, expected)
                else:
                    passed += run_capture(cap_env, expected)
        elapsed = time.monotonic() - start
    print(
        {
            "mode": args.mode,
            "passed": passed,
            "sessions": args.sessions,
            "observed": round(passed / args.sessions, 5),
            "wilson95_lower": round(wilson_lower(passed, args.sessions), 5),
            "elapsed_s": round(elapsed, 1),
        }
    )


if __name__ == "__main__":
    main()
