"""A05/A24/A28/A30. The operator's examples must belong to the running application."""
from dataclasses import asdict
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from disktest import policy, preferences, workshop
from .bench import HDD
from .test_application import ROOT


class OperatorGuides(TestCase):
    def test_policy_example_is_a_current_reference_copy(self):
        actual = (ROOT/"examples/disktest/policy.example.json").read_text(encoding="utf-8")
        self.assertEqual((HDD.blocks, HDD.logical), (32, 512))
        approved, _ = workshop._rules(HDD)
        self.assertEqual(policy._read(actual), policy._read(approved))

    def test_preference_example_loads_with_the_displayed_defaults(self):
        raw = (ROOT/"examples/disktest/preferences.example.json").read_bytes()
        with TemporaryDirectory() as folder:
            path = Path(folder)/"preferences.json"
            path.write_bytes(raw)
            path.chmod(0o600)
            self.assertEqual(preferences.load(Path(folder)), preferences.Preferences())
            self.assertEqual(json.loads(raw), dict(schema=3, **asdict(preferences.Preferences())))

    def test_entry_pages_only_advertise_current_commands(self):
        for name in ("README.md", "docs/INSTALLATION.md", "docs/QUICKSTART.md",
                     "docs/README.md", "source/disktest/README.md"):
            text = (ROOT/name).read_text(encoding="utf-8")
            for option in ("--doctor", "--simulate ", "--no-log", "--policy-file"):
                with self.subTest(page=name, option=option):
                    self.assertFalse(option in text, (name, option))
        start = (ROOT/"docs/QUICKSTART.md").read_text(encoding="utf-8")
        self.assertIn("--keep-evidence", start)
        self.assertIn("--verify-report", start)
        self.assertIn("--workshop", start)
        self.assertIn("Extended SMART", start)
        self.assertIn("libbpf.so.1", start)
        self.assertIn("/run/disktest/initiators", start)
