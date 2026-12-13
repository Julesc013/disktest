"""Shared package fixtures. Test cases own the expected outcomes."""
import importlib.util
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


from support.paths import ROOT

SPEC = importlib.util.spec_from_file_location("disktest_release_builder", ROOT / "tools" / "build_release.py")

builder = importlib.util.module_from_spec(SPEC)

SPEC.loader.exec_module(builder)

class PackageFixture(unittest.TestCase):

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="disktest-package-test-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name) / "repo"
        self.root.mkdir()
        self.output = Path(self.temporary.name) / "dist"
        self.git("init", "-q")
        self.git("config", "user.name", "DiskTest fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        self.write("run.py", 'VERSION = "0.8.2"\n')
        self.write("README.md", "# Synthetic release fixture\n")
        self.write("docs/guide.md", "Public guide.\n")
        self.write("tests/example.txt", "Synthetic fixture.\n")
        self.write("tools/runner.py", "#!/usr/bin/env python3\n")
        self.write("evidence/private.log", "EXCLUDED PRIVATE MATERIAL\n")
        self.write("docs/private/source.txt", "EXCLUDED PRIVATE MATERIAL\n")
        self.write("unrelated.txt", "Not a package member.\n")
        self.git("add", ".")
        self.git("update-index", "--chmod=+x", "run.py", "tools/runner.py")
        os.chmod(str(self.root / "run.py"), 0o755)
        os.chmod(str(self.root / "tools/runner.py"), 0o755)
        self.commit()

    def git(self, *arguments):
        return subprocess.run(["git", "-C", str(self.root)] + list(arguments), check=True,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def commit(self):
        self.git("add", ".")
        self.git("commit", "-qm", "Synthetic fixture snapshot")

    def build(self, expected_version="0.8.2"):
        return builder.build_release(self.root, self.output, expected_version)
