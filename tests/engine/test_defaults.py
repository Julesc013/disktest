"""The real entry point must preserve user choices outside managed versions."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase

SCRIPT = Path(__file__).resolve().parents[2]/"run.py"


class Defaults(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.config = self.home/".config"/"disktest"/"preferences.json"

    def invoke(self, *args, expected=0):
        p = subprocess.run([sys.executable,"-IBS",SCRIPT,*args],cwd=self.home,
                           env=dict(PATH=os.defpath,HOME=str(self.home)),capture_output=True,
                           input=b"",timeout=30)
        self.assertEqual(p.returncode,expected,(p.stderr[-400:],p.stdout[-250:]))
        self.last_error = p.stderr
        return p.stdout

    def test_only_private_diagnostics_persist_by_default(self):
        output = self.invoke("--scripted","auto","--report")
        self.assertIn(b"Result  PASS",output)
        files = [p for p in self.home.rglob("*") if p.is_file()]
        self.assertEqual(len(files), 1)
        self.assertEqual(files[0].parent, self.home/"DiskTest"/"debug")
        self.assertIn(".debug.jsonl.", files[0].name)
        self.assertEqual(json.loads(self.invoke("--show-defaults"))["version"],0)
        self.assertEqual([p for p in self.home.rglob("*") if p.is_file()], files)

    def test_real_settings_apply_to_distinct_log_debug_report_and_state_paths(self):
        roots = [self.home/name for name in ("normal","debug","reports","state")]
        options = ["--save-defaults","--display","concise","--record","normal","--long-step","read"]
        for role, path in zip(("log","debug","report","state"),roots):
            options += ["--"+role+"-directory",str(path)]
        self.invoke(*options)
        before = self.config.read_bytes()
        self.assertEqual(self.config.stat().st_mode & 0o777,0o600)
        self.assertEqual(json.loads(self.invoke("--show-defaults"))["long_step"], "read")
        with ThreadPoolExecutor(2) as pool:
            runs = list(pool.map(lambda level:self.invoke("--scripted","verify","--record",level,
                               "--save-report","--keep-state"), ("normal","verbose")))
        self.assertTrue(all(b"Result  PASS" in body for body in runs))
        self.assertEqual([len(list(p.iterdir())) for p in roots], [2,2,2,2])
        self.assertEqual(len(list(roots[1].glob("*.log.txt"))), 0)
        self.assertEqual(len(list(roots[1].glob("*.debug.jsonl.*"))), 2)
        for report in roots[2].iterdir():
            self.assertEqual(report.stat().st_mode & 0o777,0o600)
            self.assertIn(b"Report SHA-256",report.read_bytes())
        self.assertEqual(self.config.read_bytes(),before)
        self.invoke("--scripted","read","--record","none")
        self.assertEqual(len(list(roots[0].iterdir())),2)

    def test_original_preferences_migrate_on_edit_and_never_save_authority(self):
        self.config.parent.mkdir(mode=0o700,parents=True)
        self.config.write_text(json.dumps(dict(schema=1,version=7,display="verbose",recording="none",
                                               prefix="QO",long_step="read")))
        self.config.chmod(0o600)
        self.invoke("--save-defaults","--record","debug",expected=2)
        self.invoke("--save-defaults","--record","verbose")
        active = json.loads(self.config.read_text())
        self.assertEqual([active[k] for k in ("version","display","long_step","recording")],
                         [8,"verbose","read","verbose"])
        old = self.config.read_bytes()
        for extra in (["--device","example"],["--scripted","write"],["--state-directory","relative"]):
            self.invoke("--save-defaults", *extra, expected=2)
            self.assertEqual(self.config.read_bytes(),old)
        self.config.write_text('{"schema":9001}')
        self.invoke("--save-defaults", "--display", "normal",expected=2)
        self.assertEqual(self.config.read_text(),'{"schema":9001}')

    def test_first_run_log_goes_to_private_directory_without_persisting_a_preference(self):
        self.invoke("--scripted", "read", "--record", "normal")
        root = self.home/"DiskTest"/"logs"
        log, = root.iterdir()
        self.assertEqual(root.stat().st_mode & 0o777, 0o700)
        self.assertEqual(log.stat().st_mode & 0o777, 0o600)
        self.assertIn(b"PASS", log.read_bytes())
        self.assertFalse(self.config.exists())

    def test_unreadable_version_warns_and_preserves_settings_during_an_order(self):
        self.config.parent.mkdir(mode=0o700, parents=True)
        future = b'{"schema":9001,"recording":"debug"}'
        self.config.write_bytes(future)
        self.config.chmod(0o600)
        body = self.invoke("--scripted", "read", "--report")
        self.assertIn(b"Result  PASS", body)
        self.assertIn(b"Using built-in defaults", self.last_error)
        self.assertEqual(list((self.home/"DiskTest").iterdir()), [self.home/"DiskTest"/"debug"])
        self.assertEqual(self.config.read_bytes(), future)
        self.invoke("--show-defaults", expected=2)
        self.assertEqual(self.config.read_bytes(), future)
