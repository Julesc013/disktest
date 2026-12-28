"""W14-06/07 A26/A27/A30. Real installer, relocated entry and temporary homes."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from disktest import locations

ROOT = Path(__file__).resolve().parents[2]


class InstallLocations(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.home = root/"account"
        self.home.mkdir(mode=0o750)
        self.prefix = root/"DiskTest Tools"
        self.env = dict(PATH=os.defpath, HOME=str(self.home), XDG_CONFIG_HOME=str(root/"cfg"),
                        XDG_STATE_HOME=str(root/"state"), TERM="dumb")

    def invoke(self, *argv, code=0):
        p = subprocess.run(argv, cwd=self.home, env=self.env, input=b"", capture_output=True, timeout=60)
        self.assertEqual(p.returncode, code, (p.stderr[-400:], p.stdout[-240:]))
        return p.stdout

    def install(self, scope):
        args = [sys.executable, "-IBS", ROOT/"install.py", "install", "--scope", scope,
                "--prefix", self.prefix, "--source", ROOT, "--json"]
        preview = json.loads(self.invoke(*args))
        self.assertFalse(self.prefix.exists())
        self.assertEqual(preview["selected_products"][0]["storage_scope"], scope)
        self.assertTrue(json.loads(self.invoke(*args, "--apply"))["verified"])

    def settings(self, *argv):
        return json.loads(self.invoke(self.prefix/"bin/disktest", "--settings", "--json", *argv))

    def test_portable_move_manager_upgrade_and_uninstall_preserve_private_data(self):
        self.install("portable")
        first = self.settings("--display", "concise", "--record", "verbose")
        path = Path(first["preferences"])
        self.assertEqual(path, self.prefix/"config/disktest/preferences.json")
        data = path.read_bytes()
        self.assertEqual(first["scope"], "portable")
        self.prefix = self.prefix.rename(self.prefix.parent/"A moved copy")
        manager = self.prefix/"bin/disktest-manage"
        self.assertTrue(json.loads(self.invoke(manager, "upgrade", "--source", ROOT, "--apply", "--json"))["verified"])
        status = json.loads(self.invoke(manager, "status", "--json"))
        self.assertEqual(status["products"][0]["storage_scope"], "portable")
        self.assertEqual(status["scope"], "portable")
        self.assertIn(b"Scope: portable", self.invoke(manager, "status"))
        current = self.settings()
        self.assertEqual(current["display"], "concise")
        path = Path(current["preferences"])
        self.assertEqual(path.read_bytes(), data)
        self.invoke(self.prefix/"bin/disktest", "--scripted", "verify", "--keep-state", "--save-report")
        outputs = []
        for role, default in (("log", "logs"), ("debug", "state/disktest/logs"),
                              ("state", "state/disktest/jobs"), ("report", "reports")):
            folder = self.prefix/default
            self.assertEqual(Path(current[role+"_directory"]), folder)
            output, = folder.iterdir()
            outputs.append(output)
        self.assertFalse(any(self.home.iterdir()))
        for key in ("XDG_CONFIG_HOME", "XDG_STATE_HOME"):
            self.assertFalse(Path(self.env[key]).exists())
        self.invoke(manager, "uninstall", "--apply", "--json")
        self.assertTrue(all(p.exists() for p in outputs))
        self.assertEqual(path.read_bytes(), data)

    def test_user_scope_follows_xdg_and_explicit_absolute_overrides(self):
        self.install("user")
        view = self.settings("--debug-directory", str(self.home/"diagnostics"))
        self.assertEqual(view["scope"], "user")
        self.assertEqual(Path(view["preferences"]), Path(self.env["XDG_CONFIG_HOME"])/"disktest/preferences.json")
        self.assertEqual(self.settings()["debug_directory"], str(self.home/"diagnostics"))
        self.assertEqual(self.settings("--reset", "debug-directory")["debug_directory"],
                         self.env["XDG_STATE_HOME"]+"/disktest/logs")
        self.assertFalse(Path(self.env["XDG_STATE_HOME"]).exists())

    def test_installed_scripted_reports_survive_missing_standard_descriptors(self):
        from disktest.report import verify_saved_report
        self.install("user")
        for fd in (0, 1, 2):
            with self.subTest(closed=fd):
                journal = self.home.parent/("journal-%d" % fd)
                before = set(self.home.glob("*.report.txt"))
                output = self.invoke("/bin/sh", "-c", 'exec "$@" %d>&-' % fd, "trial",
                                     self.prefix/"bin/disktest", "--scripted", "read", "--report",
                                     "--save-report", "--keep-evidence", journal, code=3 if fd == 1 else 0)
                saved, = set(self.home.glob("*.report.txt")) - before
                with saved.open("rb") as stream:
                    verify_saved_report(journal, stream)
                self.assertEqual(output, b"" if fd == 1 else saved.read_bytes())

    def test_system_installation_selects_by_effective_account_without_inherited_root_paths(self):
        with patch.dict(os.environ, self.env):
            with patch.object(locations, "_installation", return_value=("system", self.prefix)):
                self.assertEqual(locations.locations().log, self.home)
                self.assertEqual(locations.locations().debug, Path(self.env["XDG_STATE_HOME"])/"disktest/logs")
                with patch("os.geteuid", return_value=0):
                    root = locations.locations()
                    self.assertEqual(root.debug, Path("/var/log/disktest"))
                    self.assertEqual(root.state, Path("/var/lib/disktest/jobs"))
                    self.assertNotEqual(root.log, self.home)
                    self.assertFalse(str(root.config).startswith(self.env["XDG_CONFIG_HOME"]))
        self.assertFalse(self.prefix.exists())
