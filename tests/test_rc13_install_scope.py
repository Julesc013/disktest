"""Interactive scope discovery is read-only, not application authority."""
import contextlib
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import install


class InteractiveScope(unittest.TestCase):
    def run_choice(self, observations, answer="", uid=1000):
        output = io.StringIO()
        with patch("install.observe_status", side_effect=observations) as observe, \
                patch("install.checked_path", side_effect=lambda path: path), \
                patch("install.os.geteuid", return_value=uid), \
                patch("builtins.input", return_value=answer), contextlib.redirect_stdout(output):
            choice = install.choose_setup_scope(["disktest"])
        self.assertEqual(observe.call_count, 2)
        return choice, output.getvalue()

    def observation(self, state="not-installed", path=None, resolved=None, status="observed"):
        return {"status": status, "products": [{"product": "disktest", "state": state,
                "version": "0.9.0-rc.12" if path else None,
                "entrypoints": [{"path": path, "path_resolution": resolved}] if path else []}]}

    def test_fresh_ordinary_user_scope_is_preview_default(self):
        choice, text = self.run_choice([self.observation(), self.observation()])
        self.assertEqual(choice, "user")
        self.assertIn("user", text)
        self.assertIn("system", text)

    def test_multiple_copies_require_explicit_scope_and_show_shadowing(self):
        user = self.observation("record-matches", "/home/fixture/.local/bin/disktest",
                                "/usr/local/bin/disktest")
        system = self.observation("record-matches", "/usr/local/bin/disktest", "/usr/local/bin/disktest")
        choice, text = self.run_choice([user, system])
        self.assertIsNone(choice)
        self.assertIn("shadowed", text)
        self.assertEqual(self.run_choice([user, system], "system")[0], "system")

    def test_unobserved_scope_does_not_silently_default(self):
        self.assertIsNone(self.run_choice([self.observation(), OSError("fixture unavailable")])[0])
        self.assertIsNone(self.run_choice([self.observation(), self.observation()], uid=0)[0])

    def test_actual_empty_scopes_are_not_created_or_executed(self):
        with tempfile.TemporaryDirectory() as root:
            prefixes = {scope: Path(root) / scope for scope in ("user", "system")}
            with patch("builtins.input", return_value="cancel"), contextlib.redirect_stdout(io.StringIO()):
                self.assertIsNone(install.choose_setup_scope(["disktest"], prefixes))
            self.assertFalse(any(path.exists() for path in prefixes.values()))
