"""Local LulaBye gates. No registry command is evaluated as shell text."""
import argparse
from collections import Counter
from datetime import date
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

import yaml


AGENTS = Path(".agents")
STATE = AGENTS / ".state/enforcement.json"
RECIPES = {
    "test-verbatim", "test-delivery", "test-workers", "test-offline",
    "test-offline-prepared", "test-delivery-desktop", "lint-runtime",
    "check-mandates", "check-consent", "check-release-evidence",
}


class UniqueLoader(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        result = super().construct_mapping(node, deep)
        if len(result) != len(node.value):
            raise ValueError(f"duplicate YAML key near line {node.start_mark.line + 1}")
        return result


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_rules():
    principles = (AGENTS / "principles.md").read_text()
    goals = (AGENTS / "goals.md").read_text()
    pairs = re.findall(r"^## (P\d+) .* · (.+)$", principles, re.M)
    ids = re.findall(r"^## (G\d+) ", goals, re.M)
    require(len(pairs) == len(dict(pairs)) == principles.count("\n## ") > 0,
            "Missing, duplicate or malformed principle heading")
    require(len(ids) == len(set(ids)) == goals.count("\n## ") > 0,
            "Missing, duplicate or malformed goal heading")
    require(all(t in {"Invariant", "Strong preference", "Guideline"} for _, t in pairs),
            "Unknown principle tier")
    required = {p for p, tier in pairs if tier == "Invariant"}
    for section in goals.split("\n## ")[1:]:
        if "(release gate)" in section.splitlines()[0] or "\nRelease gates:" in section:
            required.add(section.split()[0])
    return dict(pairs), set(ids), required


def validate_registry(entries, rules, required, available):
    require(isinstance(entries, dict), "Expected a registry mapping")
    require(not (required - entries.keys()), f"Missing coverage: {sorted(required - entries.keys())}")
    for key, entry in entries.items():
        require(key in rules, f"Unknown or retired ID: {key}")
        require(isinstance(entry, dict) and set(entry) <= {"checks", "subsystem", "sources", "gaps"},
                f"{key}: invalid registry entry")
        require(isinstance(entry.get("subsystem"), str) and entry["subsystem"].strip(),
                f"{key}: missing subsystem")
        sources = entry.get("sources")
        require(isinstance(sources, list) and sources and all(
            isinstance(s, str) and re.fullmatch(r"[a-zA-Z0-9][\w./-]*", s)
            and ".." not in Path(s).parts and Path(s).exists() for s in sources),
            f"{key}: invalid source paths")
        checks = entry.get("checks")
        require(isinstance(checks, dict) and checks, f"{key}: missing checks")
        for recipe, method in checks.items():
            require(recipe in RECIPES and recipe in available, f"{key}: unavailable check {recipe}")
            require(isinstance(method, str) and method.strip(), f"{key}: missing method")
        gaps = entry.get("gaps", [])
        require(isinstance(gaps, list) and all(isinstance(g, str) and g.strip() for g in gaps),
                f"{key}: invalid gaps")


def check_mandates(directory, today):
    """Validate recorded metadata only. This checker never grants authority."""
    seen = set()
    for path in sorted(directory.glob("*.md")):
        parts = re.split(r"^---\s*$", path.read_text(), maxsplit=2, flags=re.M)
        require(len(parts) == 3 and not parts[0].strip(), f"{path}: missing front matter")
        meta = yaml.load(parts[1], Loader=UniqueLoader)
        require(isinstance(meta, dict), f"{path}: invalid metadata")
        key = meta.get("id")
        require(isinstance(key, str) and key and path.name.startswith(key + "-") and key not in seen,
                f"{path}: missing, mismatched or duplicate mandate ID")
        seen.add(key)
        status = meta.get("status")
        require(status in ("pending", "proposed", "approved", "revoked", "expired", "closed"),
                f"{path}: unknown status")
        require(meta.get("scope") and meta.get("updated"), f"{key}: missing scope or date")
        updated = date.fromisoformat(str(meta["updated"]))
        require(updated <= today, f"{key}: future update date")
        if status != "approved":
            continue
        require(parts[2].strip() and re.search(r"(?im)^Approval reference:[ \t]*\S", parts[2]),
                f"{key}: missing approval reference")
        if meta.get("expires"):
            require(date.fromisoformat(str(meta["expires"])) >= today, f"{key}: expired approval")
        else:
            require(re.search(r"(?im)^Stop condition:[ \t]*\S", parts[2]),
                    f"{key}: missing termination condition")
        index = (directory.parent / "index.md").read_text()
        require(f"](mandates/{path.name})" in index, f"{key}: unindexed approval")
    return len(seen)


def fingerprint():
    # Only used to display the last local run. Never certify a release from cache.
    digest = hashlib.sha256()
    mandates = sorted((AGENTS / "research/mandates").glob("*.md"))
    inputs = [*Path("quality").glob("*.py"), *Path("runtime").glob("*.py"),
              Path("runtime/launcher"), Path("runtime/lulabye_launcher.py"),
              Path("runtime/vocabulary.toml"), Path("VERSION"), Path("PKGREL"),
              Path("packaging/version.sh"), *mandates]
    for path in sorted(inputs):
        digest.update(str(path).encode())
        digest.update(hashlib.sha256(path.read_bytes()).digest())
    for name in ("justfile", ".agents/principles.md", ".agents/goals.md",
                 ".agents/enforcement.yaml", ".agents/research/index.md"):
        if Path(name).is_file():
            digest.update(Path(name).read_bytes())
    return [digest.hexdigest(), date.today().isoformat() if mandates else None]


def save_state(path, data):
    if (path.parent.is_symlink() or
            subprocess.run(["git", "check-ignore", "-q", str(path)]).returncode):
        print("Local state unavailable or not ignored; no results saved.", file=sys.stderr)
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as tmp:
        json.dump(data, tmp)
    Path(tmp.name).replace(path)
    return True


def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


def cadence(entries, record):
    path = STATE.with_name("validation.json")
    data = json.loads(path.read_text()) if path.is_file() else {}
    scopes = {e["subsystem"]: e["sources"] for e in entries.values()}
    head = git("rev-parse", "HEAD")
    if record:
        require(record in scopes, f"Expected one of {', '.join(scopes)}")
        require(not git("status", "--porcelain", "--", *scopes[record], "quality", "justfile",
                        ".agents/enforcement.yaml"), "Commit reviewed sources and checks first")
        data[record] = {"revision": head, "sources": scopes[record]}
    for name, sources in scopes.items():
        if record and name != record:
            continue
        prior = data.get(name, {})
        base = prior.get("revision", "")
        if (prior.get("sources") != sources or not re.fullmatch("[0-9a-f]{40,64}", base)
                or subprocess.run(["git", "merge-base", "--is-ancestor", base, head]).returncode):
            print(f"{name}: unknown baseline")
            continue
        paths = [*sources, ":(exclude)*.md", ":(exclude)*.txt", ":(exclude)*.sha256",
                 ":(exclude)*.generated.*"]
        sizes = git("grep", "-I", "-c", "-e", "[^[:space:]]", base, "--", *paths)
        lines = sum(int(row.rsplit(":", 1)[1]) for row in sizes.splitlines())
        require(lines, f"{name}: empty source baseline")
        history = git("log", "--first-parent", "--diff-merges=first-parent", "--format=",
                      "--numstat", "-w", "--ignore-blank-lines", f"{base}..{head}", "--", *paths)
        changed = sum(int(n) for line in history.splitlines()
                      for n in line.split("\t")[:2] if n.isdigit())
        due = "review due" if 2 * changed >= lines else "below threshold"
        print(f"{name}: {changed}/{lines} ({changed/lines:.1%}) · {due} · {base[:10]}")
    if record:
        require(save_state(path, data), "Could not record validation")


def run_checks(entries):
    results = {}
    for recipe in sorted({r for entry in entries.values() for r in entry["checks"]}):
        proc = subprocess.run(["just", recipe], capture_output=True, text=True)
        log = proc.stdout + proc.stderr
        if (proc.returncode and recipe in {"test-verbatim", "test-delivery", "test-workers"}
                and re.search(r"^FAIL: test_", log, re.M)):
            results[recipe] = "assertion failed"
        elif proc.returncode or (recipe not in {
                "check-mandates", "check-consent", "test-offline-prepared",
                "test-delivery-desktop", "check-release-evidence"
        } and not re.search(r"^Ran [1-9]\d* tests? in ", log, re.M)):
            results[recipe] = "failed"
        elif "skipped=" in log:
            results[recipe] = "skipped"
        else:
            results[recipe] = "passed"
        if results[recipe] != "passed":
            print(f"{recipe}: {log}", file=sys.stderr)
    return results


def score(entries, principles, results):
    counts = Counter()
    issues = []
    for key, entry in entries.items():
        reasons = list(entry.get("gaps", []))
        for recipe in entry["checks"]:
            status = results.get(recipe, "unmeasured")
            if status != "passed":
                reasons.append(f"{recipe}: {status}")
        if reasons:
            issues.append(f"{key}: " + " ".join(reasons))
        if principles.get(key) == "Invariant":
            # A behavioural assertion failed on the fixture. Import warnings,
            # harness errors and skips instead leave the claim unverified.
            if any(results.get(r) == "assertion failed" for r in entry["checks"]):
                counts["violations"] += 1
            else:
                counts["unverified" if reasons else "verified"] += 1
    return counts, issues


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("verify", "coverage", "release", "registry", "mandates",
                                        "cadence", "record"))
    parser.add_argument("subsystem", nargs="?")
    args = parser.parse_args()
    mode = args.mode
    require(bool(args.subsystem) == (mode == "record"), "Only record requires a subsystem")
    if mode == "mandates":
        count = check_mandates(AGENTS / "research/mandates", date.today())
        print(f"P008: {count} record(s) inspected; no permission granted.")
        return 0

    principles, goals, required = read_rules()
    entries = yaml.load((AGENTS / "enforcement.yaml").read_text(), Loader=UniqueLoader)
    available = subprocess.check_output(["just", "--summary"], text=True).split()
    validate_registry(entries, principles.keys() | goals, required, available)
    if mode in ("cadence", "record"):
        cadence(entries, args.subsystem)
        return 0
    if mode == "registry":
        print(f"{len(entries)} mappings valid. Checking mandate records.")
        check_mandates(AGENTS / "research/mandates", date.today())
        return 0

    source = fingerprint()
    if mode == "coverage":
        saved = json.loads(STATE.read_text()) if STATE.is_file() else {}
        results = saved.get("results", {}) if saved.get("source") == source else {}
    else:
        results = run_checks(entries)
        require(source == fingerprint(), "Sources changed during verification; rerun")
        save_state(STATE, {"source": source, "results": results})
    counts, issues = score(entries, principles, results)
    local_ok = bool(results) and all(v == "passed" for v in results.values())
    gate = "NOT RUN" if mode == "coverage" else ("PASS" if local_ok else "BLOCKED")
    release = "BLOCKED" if issues else ("READY" if mode == "release" else "NOT ASSESSED")
    print(f"LulaBye · {mode} | {len(principles)} principles | "
          f"{sum(counts.values())}/{list(principles.values()).count('Invariant')} invariants")
    print(f"Verified {counts['verified']} | Unverified {counts['unverified']} | "
          f"Fixture violations {counts['violations']} | Applied deviations 0 (no bypass)")
    print(f"Local: {gate} | Release: {release}")
    for issue in issues:
        print(issue)
    return int(mode != "coverage" and (not local_ok or (mode == "release" and bool(issues))))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError, subprocess.SubprocessError, yaml.YAMLError) as exc:
        sys.exit(f"Gate blocked: {exc}")
