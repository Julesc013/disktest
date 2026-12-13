"""Shared state fixtures. Test cases own the expected outcomes."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


from support.paths import ROOT

class StateFixture(unittest.TestCase):

    def setUp(self):
        if os.geteuid() == 0:
            self.skipTest("Ordinary-account temporary state fixture")
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.env = dict(os.environ, XDG_STATE_HOME=str(self.root / "state"),
                        XDG_CONFIG_HOME=str(self.root / "configuration"))

    def invoke(self, *args):
        return subprocess.run([sys.executable, "-I", "-S", "-B", str(ROOT / "run.py"), *args],
                              cwd=self.root, env=self.env, text=True,
                              capture_output=True, timeout=40)

    def preferences(self, version, values):
        path = self.root / "profile.json"
        path.write_text(json.dumps({"schema_version": version, "preferences": values}))
        return str(path)

    def run_simulation(self, *args):
        return self.invoke("--simulate", "sata-ssd", "--yes", "--job-checked",
                           "--allow-destructive", "--no-log", "--color", "never", *args)
