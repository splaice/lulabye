"""Keep release, package and tag versions derived from one source."""

import subprocess
import unittest
from pathlib import Path


class Versioning(unittest.TestCase):
    def test_single_source_version(self):
        version = Path("VERSION").read_text().strip()
        rel = Path("PKGREL").read_text().strip()
        self.assertRegex(version, r"^[0-9]+\.[0-9]+\.[0-9]+$")
        self.assertRegex(rel, r"^[1-9][0-9]*$")

        def run(*args):
            return subprocess.check_output(
                ["bash", "packaging/version.sh", *args], text=True
            ).strip()

        self.assertEqual(run("--version"), version)
        self.assertEqual(run("--pkgver"), version)
        self.assertEqual(run("--pkgrel"), rel)
        self.assertEqual(run("--pkgversion"), f"{version}-{rel}")
        self.assertEqual(run("--tag"), f"v{version}")
        self.assertEqual(run("--archive"), f"lulabye-{version}-{rel}-x86_64")

    def test_pkgbuilds_are_version_templates(self):
        for path in (
            "runtime/PKGBUILD",
            "packaging/arch/PKGBUILD.blood",
            "packaging/arch/public/PKGBUILD",
        ):
            with self.subTest(path=path):
                text = Path(path).read_text()
                self.assertIn("pkgver=@PKGVER@", text)
                self.assertIn("pkgrel=@PKGREL@", text)


if __name__ == "__main__":
    unittest.main()
