"""W14-05/06 A24–A29. Optional output cannot change permission or a grade."""
from io import StringIO
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from .test_terminal_width import screen
from .test_file_workloads import exercise
from disktest.operator_io import Output

SCRIPT = Path(__file__).resolve().parents[2]/"run.py"


class Order(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.debug = self.home/".local/state/disktest/logs"

    def launch(self, *args):
        return subprocess.run([sys.executable, "-IBS", SCRIPT, *args],
                              env=dict(HOME=str(self.home), TERM="xterm", PATH=os.defpath),
                              capture_output=True, input=b"", timeout=30)

    def test_silent_order_still_has_one_private_archive(self):
        p = self.launch("--scripted", "read", "--display", "none", "--record", "none")
        self.assertEqual((p.returncode, p.stdout, p.stderr), (0, b"", b""))
        paths = list(self.debug.glob("*.debug.jsonl.*"))
        self.assertEqual(len(paths), 1)
        self.assertIn(paths[0].suffix, (".gz", ".zst"))
        self.assertEqual(paths[0].stat().st_mode & 0o777, 0o600)
        self.assertEqual(list(self.debug.iterdir()), paths)

    def test_directory_failure_preserves_the_verified_report_and_existing_file(self):
        self.debug.parent.mkdir(parents=True)
        self.debug.write_bytes(b"other")
        p = self.launch("--scripted", "read", "--report")
        self.assertEqual(p.returncode, 0)
        self.assertIn(b"Report SHA-256", p.stdout)
        self.assertNotIn(b"\x1b", p.stdout)
        self.assertEqual(self.debug.read_bytes(), b"other")
        self.assertIn(b"Diagnostic", p.stderr)

    def test_colour_is_terminal_only_and_never_a_replacement_for_words(self):
        with exercise("write") as (s, _, _, _), screen(120) as (tty, resize, collect):
            for term, no_colour, expected in (("xterm", "", True), ("xterm", "1", False), ("dumb", "", False)):
                with patch.dict(os.environ, TERM=term, NO_COLOR=no_colour):
                    log = StringIO()
                    Output("normal", tty, "normal", log).emit(s.journal.history.preview, 1)
                    text = collect()
                    self.assertEqual("\x1b[" in text, expected)
                    self.assertNotIn("\x1b", log.getvalue())
                    self.assertIn("Quality Order", text)
                    self.assertIn("Approval required", text)
                    plain = re.sub(r"\x1b\[[0-9;]*m", "", text)
                    self.assertEqual(plain.split(), log.getvalue().split())

    def test_real_approval_and_progress_survive_navigation_and_resize(self):
        from .measure_terminals import Terminal
        from .test_diagnostics import entries
        with patch.dict(os.environ, TERM="xterm-256color", NO_COLOR="", HOME=str(self.home),
                        XDG_STATE_HOME="", XDG_CONFIG_HOME=str(self.home/"config")):
            t = Terminal(str(self.home), 12)
        self.addCleanup(t.close)
        t.resize(60)
        before = t.expect(b"Select a fictional drive")
        self.assertIn(b"\x1b[1;97m", before)
        live, = self.debug.glob("*.debug.jsonl")
        self.assertTrue(live.read_bytes().endswith(b"\n"))
        t.send(b"\n")
        t.expect(b"Quality Order")
        t.send(t.order.encode()+b"\n")
        t.expect(b"Brand on Quality Order")
        t.send(b"HPE\n")
        t.expect(b"Recording  [")
        t.send(b"4\n")
        original = t.expect(b"Start or change")
        self.assertIn(b"\x1b[1;93m", original)
        t.send(b"\n")
        self.assertNotIn(b"Approved", t.expect(b"Start or change"))
        t.resize(120)
        t.send(b"4\n")
        revised = t.expect(b"Start or change")
        self.assertIn(b"Revised plan", revised)
        self.assertIn(b"Verify", revised)
        self.assertNotIn(b"Approved", revised)
        t.send(b"start\n")
        t.expect(b"Approved  revision 1")
        t.expect(b"\x1b[2K")
        t.send(b"\x03")
        t.expect(b"Resume, details")
        t.send(b"d\n")
        status = t.expect(b"Resume, details")
        self.assertIn(b"If ended now", status)
        self.assertIn(b"\x1b[1A\r\x1b[2K", status)
        t.send(b"r\n")
        t.expect(b"Result")
        t.expect(b"PASS")
        t.finish("resume")
        log, = self.home.glob("*.log.txt")
        self.assertNotIn(b"\x1b", log.read_bytes())
        self.assertNotIn(b"Start or change", log.read_bytes())
        self.assertIn(b"Approval SHA-256", log.read_bytes())
        self.assertFalse(live.exists())
        packed, = self.debug.iterdir()
        history = entries(packed)
        self.assertEqual(history[0]["event"], "open")
        self.assertEqual([r["value"]["long_step"] for r in history if r["event"] == "preview"], ["auto", "verify"])
        self.assertEqual(sum(r.get("value", {}).get("method") == "approve" for r in history), 1)
        self.assertEqual(history[-1]["code"], 0)

    def test_cancel_before_selection_has_no_approval_and_does_have_diagnostics(self):
        from .measure_terminals import Terminal
        from .test_diagnostics import entries
        with patch.dict(os.environ, HOME=str(self.home), XDG_STATE_HOME="", XDG_CONFIG_HOME=str(self.home/"config")):
            t = Terminal(str(self.home), 15)
        self.addCleanup(t.close)
        t.expect(b"Select a fictional drive")
        t.send(b"\x03")
        t.expect(b"Rehearsal stopped")
        result, = self.debug.iterdir()
        rows = entries(result)
        self.assertEqual([r["event"] for r in rows], ["open", "picker", "exception", "close"])
        self.assertEqual(rows[-2]["kind"], "KeyboardInterrupt")
        self.assertIsNone(rows[-1]["code"])

    def test_confirmed_fault_during_work_is_visible_before_a_single_final_assessment(self):
        from .test_file_workloads import report
        from disktest.assessment import Capture, SurfaceEvidence
        from disktest.controls import Command
        from disktest.execution import control
        for fault in (True, False):
            with self.subTest(fault=fault), exercise("write") as (s, worker, _, _):
                concise, debug = StringIO(), StringIO()
                s.output = Output("concise", concise, "verbose", debug)
                for tick in range(16):
                    action = s.choose(tick)
                    if action.method == "review":
                        break
                    t = s.launch(action, s.plan.target, tick)
                    if fault and tick == 1:
                        def sample(n):
                            capture = Capture(s.plan.target, s.evidence_scope, n, "sensor-%d" % n, tick, tick)
                            return SurfaceEvidence(capture, "medium-fault", (4, 5), "same-command")
                        s.observe_failure(t, sample(1), sample(2), tick)
                    s.settle(t, report(s, worker, t), tick)
                    if tick == 1:
                        early = concise.getvalue()
                    if fault and tick == 3:
                        self.assertTrue(control(s, Command.END))
                self.assertEqual(action.method, "review")
                self.assertNotIn("  Assessment", concise.getvalue())
                s.output.finish()
                s.output.finish()  # Repainting an unchanged view adds no second grade.
                self.assertEqual("recurrent-medium-fault" in early, fault)
                self.assertNotIn("  Assessment", early)
                for stream in (concise, debug):
                    text = stream.getvalue()
                    self.assertEqual(text.count("  Assessment"), 1)
                    self.assertLess(text.rindex("Check final layout"), text.index("  Assessment"))
                    self.assertEqual(text.count("Result                "+("FAIL" if fault else "PASS")), 1)
                    self.assertIn("Final health", text)
                self.assertNotIn("Evidence frame", debug.getvalue())
