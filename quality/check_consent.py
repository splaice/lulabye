"""Verify the recorded consent/coverage audit lists every mandate record."""

from pathlib import Path
import sys

root = Path(".agents/research")
mandates = sorted((root / "mandates").glob("*.md"))
audit_path = root / "consent-audit.md"
if not mandates:
    sys.exit("No mandate records found")
if not audit_path.is_file():
    sys.exit("Missing consent audit")
text = audit_path.read_text()
missing = []
for path in mandates:
    mandate_id = path.name.split("-", 1)[0]
    if f"| {mandate_id} |" not in text:
        missing.append(mandate_id)
if missing:
    sys.exit("Mandates missing from consent audit: " + ", ".join(missing))
audit_ids = {
    line.split("|")[1].strip()
    for line in text.splitlines()
    if line.startswith("| M") and line.split("|")[1].strip() != "Mandate"
}
recorded = {path.name.split("-", 1)[0] for path in mandates}
extra = audit_ids - recorded
if extra:
    sys.exit("Consent audit lists unknown mandates: " + ", ".join(sorted(extra)))
print(f"Consent audit covers {len(mandates)} mandate record(s)")
