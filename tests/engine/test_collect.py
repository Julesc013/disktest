"""W14-06/07 · A24/A28/A29. One local export, no permission to operate."""
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
from stat import S_IMODE
from subprocess import run
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile

from .test_retained_report import CLI


class Collection(TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name)
        self.environment = dict(os.environ, HOME=self.tmp.name, XDG_CONFIG_HOME=self.tmp.name+"/config",
                                XDG_STATE_HOME=self.tmp.name+"/state")
        self.debug = self.home/"state/disktest/logs"

    def invoke(self,*args,code=0):
        p = run(CLI+list(args),env=self.environment,cwd=self.home,capture_output=True,timeout=30)
        self.assertEqual(p.returncode,code,(p.stderr,p.stdout[-200:]))
        return p

    def test_help_needs_neither_a_run_id_nor_an_existing_settings_file(self):
        for option in ("--help","-h"):
            result = self.invoke("--collect",option)
            self.assertIn(b"--debug-directory",result.stdout)
            self.assertIn(b"Nothing is uploaded",result.stdout.replace(b"\n",b" "))
            self.assertFalse(result.stderr)
        self.invoke("--collect",code=2)
        self.assertFalse(list(self.home.iterdir()))

    def test_one_job_only_and_no_replacement(self):
        with ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(lambda mode:self.invoke("--scripted",mode,"--save-report","--record","verbose",
                                                  "--keep-state","--keep-native"),("verify","read")))
        traces = sorted(self.debug.iterdir())
        self.assertEqual(len(traces),2)
        for trace in traces:
            identity = trace.name[8:40]
            text = self.invoke("--collect",identity).stdout
            target = self.home/("DiskTest-"+identity+".zip")
            self.assertIn(target.name.encode(),text)
            self.assertEqual(S_IMODE(target.stat().st_mode),0o600)
            files = [trace,*self.home.glob("*-"+identity+".*.txt")]
            self.assertEqual(len(files),3)
            with ZipFile(target) as archive:
                self.assertEqual(set(archive.namelist()),{f.name for f in files})
                for f in files:
                    self.assertEqual(archive.read(f.name),f.read_bytes())
            original = target.read_bytes()
            self.invoke("--collect",identity,code=3)
            self.assertEqual(original,target.read_bytes())
        self.assertEqual(traces,sorted(self.debug.iterdir()))

    def test_debug_alone_is_enough_but_wrong_user_links_and_mixed_commands_are_not(self):
        self.invoke("--scripted","write")
        trace, = self.debug.iterdir()
        identity = trace.name[8:40]
        folder = self.home/"export"
        folder.mkdir(mode=0o700)
        args = ("--collect",identity,"--destination",str(folder))
        self.invoke(*args,"--scripted","verify",code=2)
        self.invoke("--collect","../"+identity,code=2)
        self.invoke("--collect","1"*32,code=3)
        extra = self.home/("ORDER_TEST-"+identity+".log.txt")
        extra.symlink_to(trace)
        self.invoke(*args,code=3)
        extra.unlink()
        os.link(trace,extra)
        self.invoke(*args,code=3)
        extra.unlink()
        self.assertEqual(list(folder.iterdir()),[])
        self.assertIn(b"--destination",self.invoke(*args).stdout)
        target, = folder.iterdir()
        with ZipFile(target) as archive:
            self.assertEqual(archive.namelist(),[trace.name])

    def test_prior_locations_and_single_order_override_are_explicit_and_required(self):
        logs = self.home/"one run"
        logs.mkdir(mode=0o700)
        self.invoke("--scripted","read","--save-report","--record","verbose","--log-directory",logs)
        trace, = self.debug.iterdir()
        log, = logs.iterdir()
        report, = self.home.glob("*.report.txt")
        identity = trace.name[8:40]
        self.invoke("--settings","--debug-directory",self.home/"future","--report-directory",logs)
        args = ("--collect",identity,"--debug-directory",self.debug,"--report-directory",self.home)
        self.invoke(*args,"--log-directory",self.home,code=3)
        self.invoke(*args,"--log-directory",self.home/"missing",code=3)
        self.assertFalse(list(self.home.glob("*.zip")))
        self.invoke(*args,"--log-directory",logs)
        with ZipFile(self.home/("DiskTest-"+identity+".zip")) as bundle:
            self.assertEqual({f.name:f.read_bytes() for f in (log,report,trace)},
                             {n:bundle.read(n) for n in bundle.namelist()})
        self.invoke("--collect",identity,code=3)
        self.assertIn(str(self.home/"future").encode(),self.invoke("--settings","--json").stdout)

    def test_explicit_sources_remain_usable_when_the_saved_settings_are_broken(self):
        self.invoke("--settings","--display","concise")
        saved = self.home/"config/disktest/preferences.json"
        saved.write_bytes(b"{")
        self.invoke("--scripted","verify","--record","normal","--save-report")
        trace, = self.debug.iterdir()
        args = ("--collect", trace.name[8:40],"--debug-directory",self.debug,"--log-directory",self.home)
        self.invoke(*args,code=3)
        self.invoke(*args,"--report-directory",self.home)
        target, = self.home.glob("*.zip")
        with ZipFile(target) as bundle:
            self.assertEqual(len(bundle.namelist()),3)
            self.assertEqual(bundle.read(trace.name),trace.read_bytes())
        self.assertEqual(saved.read_bytes(),b"{")

    def test_collector_never_resolves_paths_as_administrator(self):
        from disktest.engine import main
        with patch("os.geteuid",return_value=0),patch("disktest.preferences.current") as settings:
            self.assertEqual(main(["--collect","a"*32]),3)
            settings.assert_not_called()

    def test_active_or_changing_trace_never_publishes_a_partial_copy(self):
        from contextlib import redirect_stderr
        from io import StringIO
        from disktest.collect import command
        from disktest.diagnostics import recording
        from disktest.preferences import Preferences
        self.debug.mkdir(parents=True,mode=0o700)
        folder = self.home/"destination"
        folder.mkdir(mode=0o700)
        with recording(Preferences(debug_directory=str(self.debug)),"collection") as trace:
            args = ["--collect",trace.identity,"--destination",str(folder)]
            self.invoke(*args,code=3)
            self.assertFalse(list(folder.iterdir()))
        testzip = ZipFile.testzip
        def conflict(archive):
            with trace.path.open("ab") as changed:
                changed.write(b"x")
            return testzip(archive)
        with patch.dict(os.environ,self.environment),patch.object(ZipFile,"testzip",conflict), \
                redirect_stderr(StringIO()):
            self.assertEqual(command(args),3)
        self.assertFalse(list(folder.iterdir()))
