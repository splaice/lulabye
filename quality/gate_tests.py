"""Checks of enforcement itself. No models, devices or real research records."""
from contextlib import chdir, redirect_stdout
from datetime import date
from io import StringIO
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import yaml

import budgets
import enforcement as gate


class Enforcement(unittest.TestCase):
    def setUp(self):
        self.principles, self.goals, self.required = gate.read_rules()
        self.entries = yaml.load(Path(".agents/enforcement.yaml").read_text(),
                                 Loader=gate.UniqueLoader)

    def validate(self):
        gate.validate_registry(self.entries, self.principles.keys() | self.goals,
                               self.required, gate.RECIPES)

    def test_required_gates(self):
        self.validate()
        self.assertTrue({"P001", "P003", "P005", "P008", "G004", "G006"} <= self.required)
        del self.entries["P005"]
        with self.assertRaisesRegex(ValueError, "Missing coverage"):
            self.validate()

    def test_duplicate_or_invalid_recipe(self):
        with self.assertRaises(ValueError):
            yaml.load("P001: a\nP001: b", Loader=gate.UniqueLoader)
        self.entries["P001"]["checks"] = {"verify": "recursive"}
        with self.assertRaisesRegex(ValueError, "unavailable"):
            self.validate()

    def test_orphan(self):
        self.entries["P999"] = self.entries["P001"]
        with self.assertRaisesRegex(ValueError, "retired"):
            self.validate()

    def test_incomplete_and_failed_evidence(self):
        outcomes = {recipe: "passed" for recipe in gate.RECIPES}
        self.entries["P003"]["gaps"] = ["unmeasured"]
        for outcome, expected in [("passed", "verified"), ("skipped", "unverified"),
                                  ("failed", "unverified"), ("assertion failed", "violations")]:
            outcomes["test-verbatim"] = outcome
            counts, issues = gate.score(self.entries, self.principles, outcomes)
            self.assertTrue(any(i.startswith("P003:") for i in issues))
            self.assertEqual(sum(counts.values()), list(self.principles.values()).count("Invariant"))
            self.assertGreater(counts[expected], 0)

    def test_skips_and_empty_suites_cannot_pass(self):
        with patch.object(gate.subprocess, "run") as run:
            run.return_value.returncode = 0
            run.return_value.stderr = ""
            for output, expected in [("Ran 0 tests in 0s", "failed"),
                                     ("Ran 1 test in 0s\nOK (skipped=1)", "skipped")]:
                run.return_value.stdout = output
                with patch("sys.stderr"):
                    result = gate.run_checks({"P001": self.entries["P001"]})
                self.assertEqual(set(result.values()), {expected})

    def test_expiry_and_reference(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp) / "mandates"
            directory.mkdir()
            path = directory / "R001-example.md"
            (directory.parent / "index.md").write_text("[fixture](mandates/R001-example.md)")
            header = ("---\nid: R001\nstatus: approved\nscope: test only\n"
                      "updated: 2025-01-01\nexpires: 2025-03-01\n---\n")
            path.write_text(header + "Approval reference: synthetic test fixture")
            self.assertEqual(gate.check_mandates(directory, date(2025, 2, 1)), 1)
            with self.assertRaisesRegex(ValueError, "expired"):
                gate.check_mandates(directory, date(2025, 3, 2))
            path.write_text(header + "No evidence")
            with self.assertRaisesRegex(ValueError, "reference"):
                gate.check_mandates(directory, date(2025, 2, 1))

    def test_budget_boundaries(self):
        goals = Path(".agents/goals.md").read_text()
        row = dict(clip="fixture", digest="fixed", peak_mb=150, anon_mb=25,
                   held_mb=25, cpu_ms=275, wall_ms=300)
        pair = [json.dumps(dict(row, build=i)) for i in (1, 0)]
        short = budgets.candidate_rows(pair, 1)
        self.assertEqual(budgets.assess(short, [row], goals), [])
        short[0]["peak_mb"] += 1
        self.assertEqual(len(budgets.assess(short, [row], goals)), 1)
        for bad in [pair[:1], [pair[0], pair[0]], [pair[0], pair[1].replace("fixed", "other")],
                    [pair[0], pair[1].replace("150", "NaN")]]:
            with self.assertRaises(ValueError):
                budgets.candidate_rows(bad, 1)

    def test_cadence(self):
        def commit():
            gate.git("add", ".")
            gate.git("-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                     "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null",
                     "commit", "-qm", "fixture")

        entries = {"P001": {"subsystem": "example", "sources": ["src"]}}
        output = StringIO()
        with (tempfile.TemporaryDirectory() as tmp, chdir(tmp), redirect_stdout(output),
              patch.dict(os.environ, {"PATH": os.environ["PATH"], "HOME": tmp}, clear=True)):
            gate.git("init", "-q")
            Path(".gitignore").write_text(".agents/.state/\n")
            Path("src").mkdir()
            source = Path("src/sample.py")
            source.write_text("a=1\nb=2\nc=3\nd=4\n")
            commit()
            gate.cadence(entries, "example")
            source.write_text("a = 1\nb=2\nc=3\nd=4\n")
            Path("src/docs.md").write_text("Example\n")
            commit()
            gate.cadence(entries, None)
            self.assertEqual(output.getvalue().count("0/4"), 2)
            source.write_text("a=2\nb=2\nc=3\nd=4\n")
            commit()
            gate.cadence(entries, None)
            self.assertIn("2/4 (50.0%) · review due", output.getvalue())


if __name__ == "__main__":
    unittest.main()
