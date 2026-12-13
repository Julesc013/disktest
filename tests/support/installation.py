"""Shared installation fixtures. Test cases own the expected outcomes."""
import importlib.util
from pathlib import Path
import sys
import tempfile
import unittest


from support.paths import ROOT

SPEC = importlib.util.spec_from_file_location("install090", ROOT / "install.py")

installer = importlib.util.module_from_spec(SPEC)

sys.modules[SPEC.name] = installer

SPEC.loader.exec_module(installer)

class InstallFixture(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="disktools-install-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.prefix = self.root / "prefix ü with spaces"
        self.prefix.mkdir()

    def action(self, name, data, product="disktest"):
        path = self.prefix / name
        return installer.Action(path, data, 0o644, installer.file_hash(path), product, "test")
