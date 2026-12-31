"""Local side-by-side runtime. Only the Blood workers touch audio or the NPU."""

import os
import resource
import subprocess as sp
import sys

root = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, root)


def read_settings():
    import tomllib

    with open(os.path.join(root, "vocabulary.toml")) as f:
        settings = tomllib.loads(f.read())
    home = os.getenv("XDG_CONFIG_HOME") or os.path.join(
        os.path.expanduser("~"), ".config"
    )
    override = os.getenv("LULABYE_CONFIG")
    path = override or os.path.join(home, "lulabye/vocabulary.toml")
    if override or os.path.exists(path):
        with open(path, "rb") as f:
            buf = f.read(1048577)
        if len(buf) > 1048576:
            raise ValueError
        custom = tomllib.loads(buf.decode())
        settings["replacements"].update(custom.pop("replacements", {}))
        settings.update(custom)
    return settings


def config(style):
    settings = read_settings()
    settings["style"] = style
    return settings


def has_context_table(text):
    return any(line.strip() == "[context]" for line in text.splitlines())


def context_terms():
    with open(os.path.join(root, "vocabulary.toml")) as f:
        base_text = f.read()
    home = os.getenv("XDG_CONFIG_HOME") or os.path.join(
        os.path.expanduser("~"), ".config"
    )
    override = os.getenv("LULABYE_CONFIG")
    path = override or os.path.join(home, "lulabye/vocabulary.toml")
    custom_text = None
    if override or os.path.exists(path):
        with open(path, "rb") as f:
            buf = f.read(1048577)
        if len(buf) > 1048576:
            raise ValueError
        custom_text = buf.decode()
    if not has_context_table(base_text) and (
        custom_text is None or not has_context_table(custom_text)
    ):
        return ()
    import tomllib

    settings = tomllib.loads(base_text)
    if custom_text is not None:
        custom = tomllib.loads(custom_text)
        settings["replacements"].update(custom.pop("replacements", {}))
        settings.update(custom)
    section = settings.get("context", {})
    if not isinstance(section, dict):
        raise ValueError
    raw = section.get("terms", [])
    if not isinstance(raw, list) or len(raw) > 32:
        raise ValueError
    terms = []
    for term in raw:
        if not isinstance(term, str):
            raise ValueError
        term = term.strip()
        if not term or len(term) > 64 or any(not c.isprintable() for c in term):
            raise ValueError
        terms.append(term)
    return tuple(dict.fromkeys(terms))


def worker_options(args, fds):
    env = {k: v for k, v in os.environ.items() if not k.startswith("LULABYE_")}
    env["LULABYE_CHECK_BUDGET"] = "1"
    if args.mode == "accurate":
        env["LULABYE_GRAPH_FD"] = str(args.gate)
        fds = (*fds, args.gate)
    return dict(env=env, pass_fds=fds)


def process(args, path, fds=(), warm=None, streamed=None, streamed_pending=False):
    jobs = warm or {}
    try:
        phrases = context_terms()
        if streamed is None and not streamed_pending:
            for job in jobs.values():
                job.stdin.write(b"\x01")
                job.stdin.flush()

        def start(name):
            if name in jobs:
                return
            options = worker_options(args, fds)
            if name == "medium":
                options["env"].update(
                    LULABYE_DECODE="context", LULABYE_CONTEXT=os.path.join(root, "context")
                )
            jobs[name] = sp.Popen(
                [os.path.join(root, name, "worker"), "file", path, "--raw"],
                **options,
                stdout=sp.PIPE,
                stderr=sp.DEVNULL,
            )

        if streamed is None:
            if not streamed_pending:
                start("fastconformer")
            if args.mode == "accurate":
                if not streamed_pending:
                    start("parakeet")
                # One model window is eight seconds. Longer clips are more likely
                # to need a third vote. File size estimates PCM16 duration only
                # for scheduling. Compressed inputs still use the same decoder.
                if os.stat(path).st_size >= (64000 if warm else 32000) * 8:
                    start("medium")
        from prose import faithful, render, restore

        settings = (
            (args.settings if warm else config(args.style)) if args.style else None
        )

        def receive(name):
            p = jobs[name]
            out, _ = p.communicate(timeout=40)
            if p.returncode or not out:
                raise ValueError
            return out.decode().removesuffix("\n")

        if args.mode == "accurate":
            from prose import choose_medium

            if streamed is not None:
                fast, alt = streamed["fastconformer"], streamed["parakeet"]
            else:
                fast, alt = receive("fastconformer"), receive("parakeet")

            def load_medium():
                start("medium")
                return choose_medium(fast, alt, receive("medium"), phrases)

            seq = restore(fast, alt, load_medium=load_medium)
            text = render(seq, settings, raw=not args.style)
        else:
            fast = streamed["fastconformer"] if streamed is not None else receive("fastconformer")
            text = render(restore(fast), settings) if args.style else fast
    finally:
        for p in jobs.values():
            if p.poll() is None:
                p.kill()
            p.wait()
            p.stdout.close()
    if (
        not text.strip()
        or not (text if not args.style else text.replace("\n\n", " ")).isprintable()
    ):
        raise ValueError
    if not args.raw and not args.style:
        text = faithful(text)
    if args.type:
        from prose import typing_text

        sp.run(
            ["wtype", "-"],
            input=(text if not args.style else typing_text(text, settings)).encode(),
            check=True,
            timeout=30,
        )
    elif args.command == "file":
        print(text)
    else:
        sp.run(["wl-copy"], input=text.encode(), check=True, timeout=10)


def stop_workers(workers):
    for worker in workers.values():
        try:
            if worker.poll() is None:
                worker.kill()
            worker.wait()
            if worker.stdin:
                worker.stdin.close()
            worker.stdout.close()
        except (OSError, ValueError):
            pass


def pump(warm, fd, sent, current):
    while sent < current:
        chunk = os.pread(fd, min(65536, current - sent), 44 + sent)
        if not chunk:
            raise ValueError
        for worker in warm.values():
            if worker.poll() is not None:
                raise ValueError
            stream = worker.stdin.fileno()
            offset = 0
            while offset < len(chunk):
                offset += os.write(stream, chunk[offset:])
        sent += len(chunk)
    return sent


def capture(args):
    import signal

    def stop(signum, frame):
        raise KeyboardInterrupt

    previous = signal.signal(signal.SIGTERM, stop)
    try:
        _capture(args)
    finally:
        signal.signal(signal.SIGTERM, previous)


def _capture(args):
    import select
    import struct

    with os.fdopen(os.memfd_create("lulabye"), "wb") as audio:
        fd = audio.fileno()
        os.lseek(fd, 44, 0)
        with sp.Popen(
            [os.path.join(root, "record"), args.command], stdin=sp.PIPE, stderr=sp.PIPE, stdout=audio
        ) as p:
            warm = {}
            try:
                if args.command != "stop":
                    path = f"/proc/self/fd/{fd}"
                    for name in (
                        ("fastconformer", "parakeet")
                        if args.mode == "accurate"
                        else ("fastconformer",)
                    ):
                        warm[name] = sp.Popen(
                            [os.path.join(root, name, "warm"), path],
                            stdin=sp.PIPE,
                            stdout=sp.PIPE,
                            **worker_options(args, (fd,)),
                            stderr=sp.DEVNULL,
                        )
                    from prose import render, restore

                    if args.style:
                        args.settings = config(args.style)
                        # Compile the English patterns while the user speaks.
                        render(restore("hello"), args.settings)
                sent = 0
                stream_mode = False
                stream_broken = False
                while True:
                    if select.select([p.stderr], [], [], 0)[0]:
                        ready = os.read(p.stderr.fileno(), 1)
                        break
                    current = os.fstat(fd).st_size - 44
                    if warm and not stream_broken:
                        if not stream_mode and current >= 528000:
                            try:
                                for worker in warm.values():
                                    if worker.poll() is not None:
                                        raise ValueError
                                    os.write(worker.stdin.fileno(), b"\x02")
                                stream_mode = True
                            except (OSError, ValueError, BrokenPipeError):
                                stream_broken = True
                        if stream_mode and current > sent:
                            try:
                                sent = pump(warm, fd, sent, current)
                            except (OSError, ValueError, BrokenPipeError):
                                stream_broken = True
                    if select.select([p.stderr], [], [], 0.2)[0]:
                        ready = os.read(p.stderr.fileno(), 1)
                        break
                if not ready and p.wait() == 2:
                    return
                size = os.fstat(fd).st_size - 44
                if ready != b"R" or not 16000 <= size <= 7680000 or size % 4:
                    raise ValueError
                header = struct.pack(
                    "<4sI4s4sIHHIIHH4sI",
                    b"RIFF",
                    36 + size,
                    b"WAVE",
                    b"fmt ",
                    16,
                    3,
                    1,
                    16000,
                    64000,
                    4,
                    32,
                    b"data",
                    size,
                )
                if os.pwrite(fd, header, 0) != 44:
                    raise ValueError
                streamed_pending = False
                if warm and not stream_broken and stream_mode:
                    try:
                        sent = pump(warm, fd, sent, size)
                        # Long digital padding would change speech_end trimming;
                        # fall back to the full pipeline if the tail is all zero.
                        if size >= 64000 and os.pread(fd, 64000, 44 + size - 64000) == b"\0" * 64000:
                            raise ValueError
                        for worker in warm.values():
                            if worker.stdin:
                                worker.stdin.close()
                                worker.stdin = None
                        streamed_pending = True
                    except (OSError, ValueError, BrokenPipeError, sp.TimeoutExpired):
                        stream_broken = True
                if stream_broken:
                    stop_workers(warm)
                    warm = {}
                    process(args, path, (fd,))
                else:
                    try:
                        process(args, path, (fd,), warm, streamed_pending=streamed_pending)
                    except (OSError, ValueError, sp.SubprocessError):
                        if not streamed_pending and not warm:
                            raise
                        stop_workers(warm)
                        warm = {}
                        process(args, path, (fd,))
            except BaseException:
                p.kill()
                raise
            finally:
                p.stdin.close()
                for worker in warm.values():
                    if worker.poll() is None:
                        worker.kill()
                    worker.wait()
                    if worker.stdin:
                        worker.stdin.close()
                    worker.stdout.close()
            if p.wait() != 0:
                raise ValueError


def main():
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    if sys.argv[1:] == ["--fast-pipe"]:
        from prose import faithful

        packet = sys.stdin.buffer.read(524291)
        if not packet.endswith(b"\n\0"):
            raise ValueError
        text = packet[:-2].decode()
        if not text.strip() or not text.isprintable():
            raise ValueError
        print(faithful(text))
        return
    # Recognize only the exact common invocations. All other combinations
    # go through argparse, including --raw, styles and option validation.
    match sys.argv[1:]:
        case ["file", audio, "--mode", "accurate"] if not audio.startswith("-"):
            return standard("file", audio=audio)
        case ["hold" | "start" | "toggle" as cmd, "--type", "--mode", "accurate"]:
            return standard(cmd, typing=True)
        case ["hold" | "start" | "toggle" as cmd, "--mode", "accurate"]:
            return standard(cmd)
    import argparse

    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("command", choices=["file", "start", "stop", "hold", "toggle"])
    parser.add_argument("audio", nargs="?")
    parser.add_argument(
        "--mode",
        choices=["fast", "accurate"],
        default=os.getenv("LULABYE_MODE", "fast"),
    )
    parser.add_argument(
        "--style",
        choices=["prose", "chat", "email", "code"],
        help="Opt into text rewriting for this invocation",
    )
    parser.add_argument(
        "--raw",
        action="store_true",
        help="Keep recognized wording and model punctuation without sentence cleanup",
    )
    parser.add_argument("--type", action="store_true")
    parser.add_argument("--device", choices=["CTC"])
    args = parser.parse_args()
    if args.raw:
        args.style = None
    if (args.command == "file") != (args.audio is not None) or args.mode not in (
        "fast",
        "accurate",
    ):
        parser.error("Use file AUDIO or a recording command with a valid mode")
    dispatch(args)


def standard(command, audio=None, typing=False):
    from types import SimpleNamespace

    dispatch(SimpleNamespace(
        mode="accurate", command=command, audio=audio, type=typing, raw=False, style=None
    ))


def dispatch(args):
    gate = args.mode == "accurate" and args.command != "stop"
    if gate:
        args.gate = os.memfd_create("lulabye-graph")
    try:
        if args.command == "file":
            process(args, args.audio)
        else:
            capture(args)
    finally:
        if gate:
            os.close(args.gate)


def pin_performance_cores():
    """Prefer the highest-capacity cores on hybrid CPUs; children inherit affinity."""
    try:
        allowed = os.sched_getaffinity(0)
    except (AttributeError, OSError):
        return
    frequencies = {}
    for cpu in allowed:
        try:
            with open(
                f"/sys/devices/system/cpu/cpu{cpu}/cpufreq/cpuinfo_max_freq"
            ) as handle:
                frequencies[cpu] = int(handle.read())
        except (OSError, ValueError):
            continue
    if not frequencies:
        return
    ceiling = max(frequencies.values())
    chosen = {cpu for cpu, freq in frequencies.items() if freq >= ceiling * 0.9}
    if chosen and chosen != allowed:
        try:
            os.sched_setaffinity(0, chosen)
        except OSError:
            pass


def entry():
    pin_performance_cores()
    # The Fast pipe already has a parent handling worker lifetime.
    failures = (OSError, ValueError, TypeError, RecursionError)
    if sys.argv[1:] != ["--fast-pipe"]:
        import subprocess as sp

        failures += (sp.SubprocessError,)
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(1)
    except failures:
        sys.exit(
            "lulabye failed. Check the NPU, audio, vocabulary and desktop tools."
        )
