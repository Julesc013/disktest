"""Fresh invocation recovery through the ordinary main and execution gates."""
import contextlib
import io
import json
from pathlib import Path
import stat
import tempfile
import unittest
from unittest import mock

import sys
from disktest_core import engine
from disktest_core import execution_flow
from disktest_core import models
from disktest_core import journal as journal_store
from disktest_core import process_supervision
from disktest_core import result_model
from disktest_core import saved_settings
from disktest_core import simulation
from disktest_core import terminal_ui

from test_recovery_085 import encode_record


class RecoveryFlow085(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="disktest-recovery-flow-")
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        log = journal_store.EvidenceLog(isolated=False)
        ui = terminal_ui.UI("never", io.StringIO(), log=log)
        runner = simulation.SimRunner("sata-hdd", ui)
        device = simulation.SimProbe(runner, ui).discover(runner.device.path, verbose=False)
        self.device = device
        config = models.Config(simulate="sata-hdd", device=device.path, audited=True,
                           job_check="yes", allow_destructive=True, self_test="both",
                           full_read_required=True, audit_output="concise")
        log.open(self.directory / "previous.log.txt", lambda fd, info: stat.S_ISDIR(info.st_mode))
        journal = saved_settings.RecoveryJournal(log, runner, device, config)
        outcome = result_model.Outcome(verdict="HOLD INCOMPLETE — INTERRUPTED", disposition="interrupted", completed=["baseline"],
            mutation_attempted=True, partial_io_unknown=True,
            stage_results=[{"key": "baseline", "title": "Baseline", "status": "COMPLETE", "elapsed": 1.0}])
        self.assertTrue(journal.checkpoint("interrupted", "zero", outcome, "Previous process interrupted"))
        self.record_path = Path(journal.path)
        self.original_bytes = self.record_path.read_bytes()
        log.close()

    def invoke(self, reuse="yes", start="yes", explicit=False, execute=None, extra=()):
        output, prompts = io.StringIO(), []
        def answer(prompt):
            prompts.append(prompt)
            self.assertLess(len(prompts), 30, prompts)
            if prompt.startswith("Device"):
                return "1"
            if prompt.startswith("Reuse these settings"):
                return reuse
            if prompt.startswith("Start this procedure"):
                return start
            if prompt.startswith(("Does this model", "Are all these work-order", "Quit this run")):
                return "yes"
            return ""
        args = ["--simulate", "sata-hdd", "--interactive", "--color", "never", "--output", "readable",
                "--log", str(self.directory / "new.log.txt")]
        if explicit:
            args += ["--recover", str(self.record_path)]
        args += list(extra)
        with contextlib.redirect_stdout(output), mock.patch("builtins.input", side_effect=answer), \
                mock.patch.object(sys.stdin, "isatty", return_value=True):
            if execute is None:
                result = engine.main(args)
            else:
                with mock.patch.object(execution_flow, "execute", side_effect=execute):
                    result = engine.main(args)
        return result, prompts, output.getvalue()

    def test_auto_recovery_restarts_with_empty_ledger_and_fresh_approval(self):
        observed = {}
        def run(device, config, runner, probe, ui):
            session = execution_flow.Execution(device, config, runner, probe, ui)
            ui.completed_execution = session
            observed["config"] = config
            observed["initial"] = (list(session.outcome.completed), dict(session.outcome.coverage), session.outcome.full_written_bytes)
            observed["outcome"] = session.execute()
            return observed["outcome"]
        code, prompts, output = self.invoke(execute=run)
        self.assertEqual(code, 0, output[-5000:])
        self.assertEqual(observed["initial"], ([], {}, 0))
        config = observed["config"]
        self.assertEqual(config.self_test, "both")
        self.assertTrue(config.full_read_required)
        self.assertEqual(config.job_check, "yes")
        self.assertTrue(config.audited and config.approved_plan_digest)
        self.assertFalse(config.yes)
        self.assertEqual(config.exceptions, [])
        self.assertEqual(sum(p.startswith("Does this model") for p in prompts), 1)
        restore = next(i for i, p in enumerate(prompts) if p.startswith("Reuse these settings"))
        order = next(i for i, p in enumerate(prompts) if p.startswith("Are all these work-order"))
        start = next(i for i, p in enumerate(prompts) if p.startswith("Start this procedure"))
        self.assertLess(restore, order)
        self.assertLess(order, start)
        self.assertIn("Previous run found", output)
        self.assertIn("ago | interrupted", output)
        self.assertIn("Earlier changes may be partial", output)
        self.assertEqual(observed["outcome"].full_written_bytes, self.device.size)
        self.assertEqual(self.record_path.read_bytes(), self.original_bytes)
        new = [p for p in self.directory.glob("*.recovery.json") if p != self.record_path]
        self.assertEqual(len(new), 1)
        record = saved_settings.parse_recovery_record(new[0].read_bytes(), self.device)
        self.assertEqual(record["status"], "finished")
        self.assertTrue(record["stages"])

    def test_no_keeps_current_settings_without_quitting_or_importing_work(self):
        observed = []
        def run(device, config, runner, probe, ui):
            observed.append(config)
            ui.completed_execution = execution_flow.Execution(device, config, runner, probe, ui)
            return ui.completed_execution.execute()
        code, prompts, output = self.invoke(reuse="", execute=run)
        self.assertEqual(code, 0, output)
        self.assertEqual(len(observed), 1)
        self.assertEqual(observed[0].self_test, "short")
        self.assertFalse(observed[0].full_read_required)
        self.assertFalse(any(p.startswith("Quit this run") for p in prompts))
        self.assertIn("Keeping the current settings", output)
        self.assertEqual(self.record_path.read_bytes(), self.original_bytes)

    def test_restore_never_substitutes_for_start_approval(self):
        code, prompts, output = self.invoke(start="", explicit=True,
            execute=lambda *args: self.fail("Recovery executed before Start approval"))
        self.assertEqual(code, 130, output)
        self.assertTrue(prompts[-1].startswith("Quit this run"))
        self.assertIn("Not started — you chose to quit", output)
        self.assertEqual(len(list(self.directory.glob("*.recovery.json"))), 1)

    def test_crash_after_pre_stage_snapshot_does_not_imply_no_changes(self):
        record = saved_settings.parse_recovery_record(self.original_bytes, self.device)
        record["status"] = "running"
        record["summary"].update(mutation_attempted=False, partial_io_unknown=False, message="", verdict="")
        self.record_path.write_bytes(encode_record(record))
        code, prompts, output = self.invoke(start="no", explicit=True,
            execute=lambda *args: self.fail("Unfinished prior write became current approval"))
        self.assertEqual(code, 130, output)
        self.assertIn("no recorded finish", output)
        self.assertIn("Earlier changes may be partial", output)
        self.assertTrue(prompts[-1].startswith("Quit this run"))

    def test_declining_explicit_recovery_cannot_reuse_yes_to_skip_start(self):
        code, prompts, output = self.invoke(reuse="no", start="no", explicit=True, extra=("--yes",),
            execute=lambda *args: self.fail("Explicit recovery bypassed Start review"))
        self.assertEqual(code, 130, output)
        self.assertTrue(any(p.startswith("Start this procedure") for p in prompts))
        self.assertTrue(prompts[-1].startswith("Quit this run"))

    def test_explicit_recovery_requires_interactive_fresh_review(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), mock.patch.object(sys.stdin, "isatty", return_value=False), \
                mock.patch.object(execution_flow, "execute", side_effect=AssertionError("Unreviewed recovery executed")):
            code = engine.main(["--simulate", "sata-hdd", "--recover", str(self.record_path), "--yes", "--no-log"])
        self.assertEqual(code, 2)
        self.assertIn("--recover needs an interactive terminal", output.getvalue())
        self.assertIn("Next:", output.getvalue())

    def test_interrupted_execution_saves_actual_stage_and_no_completion_claim(self):
        destination = self.directory / "cancelled.log.txt"
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = engine.main(["--simulate", "cancel", "--job-checked", "--allow-destructive", "--yes",
                            "--log", str(destination), "--color", "never", "--output", "readable"])
        self.assertEqual(code, 130, output.getvalue())
        records = [json.loads(path.read_text())["record"] for path in self.directory.glob("*.recovery.json")
                   if path != self.record_path]
        self.assertEqual(len(records), 1)
        record = records[0]
        self.assertEqual(record["status"], "interrupted")
        self.assertTrue(record["stage"])
        self.assertTrue(record["summary"]["partial_io_unknown"])
        self.assertTrue(any(row["status"] == "INTERRUPTED" for row in record["stages"]))
        self.assertNotIn("coverage", record)
        self.assertIn("Result", output.getvalue())


if __name__ == "__main__":
    unittest.main()
