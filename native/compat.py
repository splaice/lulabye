"""Compare format and configuration behavior against the installed reference."""
from pathlib import Path
import os
import subprocess as sp
import sys
from candidate import select_worker
import tempfile

root = Path(__file__).resolve().parents[1]
device = sys.argv[1]
candidate = select_worker(device, sys.argv[2:])
assert device == "CTC"
with tempfile.TemporaryDirectory() as d:
    rule = Path(d) / "vocabulary.toml"
    env = dict(os.environ, LULABYE_CONFIG=str(rule))
    env.pop("LULABYE_CHECK_BUDGET", None)

    def compare(clip, status, *args):
        runs = [sp.run([root / name, "file", clip, "--device", device, *args],
                       capture_output=True, timeout=20, env=env)
                for name in ("lulabye", candidate)]
        if any(r.returncode != status or bool(r.stdout) != (status == 0) for r in runs) or runs[0].stdout != runs[1].stdout:
            raise RuntimeError((clip.name, status, [(r.returncode, len(r.stdout)) for r in runs]))

    rule.write_text("")
    for codec, ext in [("flac","flac"), ("pcm_s16be","aiff"), ("libvorbis","ogg"),
                       ("pcm_u8","wav"), ("pcm_s24le","wav"), ("pcm_f32le","wav"),
                       ("pcm_f64le","wav"), ("pcm_s16le","wav")]:
        audio = Path(d) / f"{codec}.{ext}"
        sp.run(["ffmpeg", "-loglevel", "error", "-i", "/usr/share/sounds/alsa/Front_Left.wav",
                "-ar", "16000", "-ac", "1", "-c:a", codec, audio], check=True)
        compare(audio, 0)
    for text in ("[replacements]\n'front left' = 'test'", 'replacements = {"front left"="test"}',
                 r'replacements."front left"="\u00c9cho"', 'extra = 1\ncapitalize = false\npunctuate = false',
                 "[replacements]\nfront='''First'''", '[replacements]\nfront="B"\nFRONT="A"'):
        rule.write_text(text)
        compare(audio, 0)
    for text in ('[broken', 'capitalize=true\ncapitalize=true', '[replacements]\nkey=123',
                 r'replacements.key="first\nsecond"', '[replacements]\na=""'):
        rule.write_text(text)
        compare(audio, 1)
        compare(audio, 0, "--raw")
    rule.unlink()
    compare(audio, 1)
    compare(audio, 0, "--raw")
    print(device, "8 formats and 18 configuration comparisons passed")
