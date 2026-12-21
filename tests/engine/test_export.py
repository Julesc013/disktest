"""A24–A28/A30. One self-contained view of a verified prefix, with no target data."""
from dataclasses import replace
import hashlib
from io import StringIO
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from .test_file_workloads import exercise, report
from .test_rehearsal import SCRIPT
from disktest.controls import EffectReceipt, Effect
from disktest.evidence import JournalUncertain
from disktest.model import Report


class Export(TestCase):
    def check(self, body):
        prefix, trailer = body.rsplit("Report SHA-256  ", 1)
        self.assertEqual(trailer, hashlib.sha256(prefix.encode("utf-8")).hexdigest()+"\n")
        self.assertTrue(body.startswith("DiskTest 0.9 RC14   OFFLINE"))
        self.assertNotIn("\x1b", body)
        self.assertIn("Journal SHA-256", body)
        self.assertIn("Quality Order  QO000007", body)
        self.assertEqual(body.count("Result  "), 1)

    def test_scripted_report_is_text_only_and_does_not_request_or_persist_a_path(self):
        with TemporaryDirectory() as cwd:
            run = subprocess.run([sys.executable, "-IB", str(SCRIPT), "--scripted", "verify", "--report"],
                                 cwd=cwd, capture_output=True, timeout=12)
            self.assertEqual(run.returncode, 0, run.stderr)
            body = run.stdout.decode("utf-8")
            self.check(body)
            self.assertIn("Result  PASS", body)
            self.assertIn("Written principal  16384 bytes", body)
            self.assertIn("Charged samples  512 bytes", body)
            self.assertIn("Expected SHA-256", body)
            self.assertIn("Observed SHA-256", body)
            self.assertIn("Approval digest", body)
            self.assertNotIn("Select a fictional", body)
            self.assertFalse(list(Path(cwd).iterdir()))

    def test_verified_prefix_only_after_final_sync_failure(self):
        from disktest.operator_io import export_prefix
        with exercise("verify") as (s, worker, root, file):
            while s.choose(0).method != "post":
                t = s.launch(s.choose(0), s.plan.target, 0)
                s.settle(t, report(s, worker, t), 0)
            prior = s.journal_witness
            t = s.launch(s.choose(0), s.plan.target, 0)
            with patch("os.fsync", side_effect=OSError("no ack")), self.assertRaises(JournalUncertain):
                s.settle(t, report(s, worker, t), 0)
            output = StringIO()
            export_prefix(root, prior, output)
            body = output.getvalue()
            self.check(body)
            self.assertNotIn("PASS", body)
            self.assertIn("final health", body)
            self.assertIn(prior.digest, body)
            for witness in (None, replace(prior, digest="0"*64), replace(prior, end=1)):
                rejected = StringIO()
                with self.assertRaises(ValueError):
                    export_prefix(root, witness, rejected)
                self.assertEqual(rejected.getvalue(), "")

    def test_uncertain_and_resolved_effects_have_distinct_reported_costs(self):
        from disktest.operator_io import export_prefix
        with exercise("write") as (s, worker, root, file):
            t = s.launch(s.choose(0), s.plan.target, 0)
            s.settle(t, report(s, worker, t), 0)
            t = s.launch(s.choose(0), s.plan.target, 0)
            s.settle(t, Report(s.plan.target, "unknown"), 0)
            open_ticket = s.journal_witness
            s.resolve_effect(EffectReceipt(t, s.plan.target, True, Effect.ABSENT, "no-submit"))
            for prefix, cost, marker in ((open_ticket, 512, "Outstanding effect"),
                                         (s.journal_witness, 0, "Resolution witness")):
                out = StringIO()
                export_prefix(root, prefix, out)
                self.check(out.getvalue())
                self.assertIn(marker, out.getvalue())
                self.assertIn("Charged samples  %d bytes" % cost, out.getvalue())
                self.assertIn("Result  No grade", out.getvalue())
                self.assertNotIn("PASS", out.getvalue())

    def test_changed_source_between_scans_never_prints_provisional_bytes(self):
        from disktest import evidence
        from disktest.operator_io import export_prefix
        with exercise("write") as (s, worker, root, file):
            read = evidence._scan
            def alter(folder, witness, collect, copy=None):
                if copy:
                    path = Path(folder, evidence.EVIDENCE_NAME)
                    with path.open("r+b") as stream:
                        stream.truncate(witness.end-1)
                return read(folder, witness, collect, copy)
            output = StringIO()
            with patch.object(evidence, "_scan", side_effect=alter), self.assertRaises(ValueError):
                export_prefix(root, s.journal_witness, output)
            self.assertEqual(output.getvalue(), "")

    def test_recovered_reads_count_only_witnessed_prefix_and_successful_retries(self):
        from io import BytesIO
        from .test_guarded_dispatch import DISK, scope
        from .bench import Bench, GOOD, ORDER, RULES
        from disktest.binding import guard
        from disktest.controls import Command
        from disktest.execution import control
        from disktest.evidence import new_journal
        from disktest.intake import Intake
        from disktest.model import LayoutObservation, LayoutState
        from disktest.operator_io import export_prefix, verify_saved_report
        for unit in (512, 4096):
            disk = replace(DISK, logical=unit, media="ssd")
            opened = replace(scope(), target=disk)
            for bad in (None, 0, 4, disk.blocks-1):
                with self.subTest(unit=unit, bad=bad), TemporaryDirectory() as root, \
                        new_journal(root) as journal, guard(root, lambda: opened) as held:
                    ui = Intake(RULES, allow_writes=True, long_step="read", journal=journal,
                                session_id="prefix", binding=held)
                    ui.answer(disk)
                    ui.answer(GOOD, layout=LayoutObservation(disk, LayoutState.BLANK))
                    for value in (ORDER.number, ORDER.brand, "none", "approve"):
                        ui.answer(value)
                    b = Bench(disk)
                    s = b.session = ui.session
                    b.plan, b.order, b.allow = ui.preview, ui.preview.order, True
                    if bad is not None:
                        b.inject("read", Report(disk, "fault", hole=(bad, bad+1)))
                    for _ in range(50):
                        if b.step() == "review":
                            break
                    self.assertEqual(s.decision().grade, "PASS")
                    self.assertTrue(control(s, Command.EXIT))
                    out = StringIO()
                    export_prefix(root, s.journal_witness, out)
                    verify_saved_report(root, BytesIO(out.getvalue().encode()))
                    self.assertIn("Successful reads  %d bytes" % (disk.blocks*unit), out.getvalue())
                    if bad is not None:
                        self.assertIn("Read interruption  [%d, %d)" % (bad, bad+1), out.getvalue())
