"""W14-07/08. Test the real runner and a separate receipt reader on disposable Git inputs."""
import json
from pathlib import Path
import os
import shutil
from subprocess import run
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase

ROOT = Path(__file__).resolve().parents[2]


class CurrentSuite(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.source = self.base/"project"
        self.result = self.base/"receipt.json"
        self.env = dict(os.environ, HOME=str(self.base), GIT_CONFIG_NOSYSTEM="1",
                        GIT_CONFIG_GLOBAL=os.devnull)
        for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):
            self.env.pop(name,None)
        for name in ("tools","examples/disktest"):
            shutil.copytree(ROOT/name,self.source/name,ignore=shutil.ignore_patterns("__pycache__"))
        for name in ("run.py","source/disktest/engine.py","source/disktest/version.py",
                     "docs/PHYSICAL_QUALIFICATION_TEMPLATE.json","tests/run_suite_08.py"):
            target = self.source/name
            target.parent.mkdir(exist_ok=True,parents=True)
            shutil.copyfile(ROOT/name,target)
        (self.source/"tests/engine").mkdir()
        for name in ("tests","tests/engine"):
            (self.source/name/"__init__.py").touch()
        # Deliberately unimportable predecessor witnesses stay hashed.
        (self.source/"tests/test_old.py").write_text("raise RuntimeError('previous implementation')\n")
        self.command("git","init","-q")

    def command(self,*args,code=0):
        result = run(list(args), cwd=self.source,env=self.env,capture_output=True,timeout=30)
        self.assertEqual(result.returncode,code,(args,result.stdout[-400:],result.stderr[-400:]))
        return result.stdout.decode().strip()

    def record(self,body,code=0):
        path = self.source/"tests/engine/test_live.py"
        path.write_text("import unittest\nclass Live(unittest.TestCase):\n    def test_current(self):\n        "+body+"\n")
        self.command("git","add",".")
        self.command("git","-c","user.name=Fixture","-c","user.email=fixture@example.invalid",
                     "commit","-qm","Synthetic test inputs")
        self.command(sys.executable,"-IB","tests/run_suite_08.py","--application","--report-json",
                     self.result,code=code)
        return json.loads(self.result.read_bytes())

    def test_new_receipt_covers_the_current_tests_and_cannot_replace_legacy_qualification(self):
        result = self.record("self.assertEqual(1,1)")
        self.assertEqual(result["source_commit"],self.command("git","rev-parse","HEAD"))
        self.assertEqual(list(r["test_id"] for r in result["test_outcomes"]),
                         ["tests.engine.test_live.Live.test_current"])
        self.assertIn("tests/test_old.py",result["test_source_hashes"])
        script = """
import sys,json
from pathlib import Path
sys.path.insert(0,'tools')
import assemble_validation as check
root=Path.cwd()
data=json.loads(Path(sys.argv[1]).read_bytes())
version='.'.join(map(str,sys.version_info[:2]))
check.validate_application_suite(data,root,version)
for mutate in (dict(source_commit='1'*40),dict(test_outcomes=[]),
               dict(test_outcomes=2*data['test_outcomes'],test_methods_run=2),
               dict(test_source_hashes={}),dict(physical_qualification_performed=True)):
    try:check.validate_application_suite(dict(data,**mutate),root,version)
    except check.ReceiptError:continue
    raise AssertionError(mutate)
try:check.validate_suite(data,root,data['source_sha256'],version)
except check.ReceiptError:pass
else:raise AssertionError('current-only receipt accepted by historical reader')
"""
        self.command(sys.executable,"-IB","-c",script,self.result)

    def test_an_untracked_test_cannot_be_credited_to_the_named_commit(self):
        original = self.record("pass")
        extra = self.source/"tests/engine/test_local.py"
        extra.write_text("raise RuntimeError('untracked code was imported')\n")
        self.result.unlink()
        result = run([sys.executable,"-IB","tests/run_suite_08.py","--application","--report-json",self.result],
                     cwd=self.source,env=self.env,capture_output=True,timeout=30)
        self.assertNotEqual(result.returncode,0)
        self.assertIn(b"untracked",result.stderr.lower())
        self.assertNotIn(b"untracked code was imported",result.stderr)
        self.assertFalse(self.result.exists())
        self.assertEqual(original["source_commit"],self.command("git","rev-parse","HEAD"))

    def test_no_green_omitted_skipped_or_changed_application(self):
        for body in ("self.skipTest('unavailable')", "self.fail('injected')",
                     "from pathlib import Path; Path('run.py').write_text('changed')",
                     "pass\n    test_current = None"):
            with self.subTest(body=body):
                result = self.record(body,code=1)
                self.assertEqual(result["status"],"failed")
