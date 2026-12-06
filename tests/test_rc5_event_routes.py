"""RC5 invocation/event regressions: synthetic targets and disposable journals only."""
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from disktest_core import host, journal, models, operator_review, runtime_errors, simulation, terminal_ui

ROOT = Path(__file__).resolve().parents[1]


def invoke(args, cwd):
    return subprocess.run(
        [sys.executable, "-I", "-S", "-B", str(ROOT / "disktest.py")] + list(args),
        cwd=str(cwd), text=True, capture_output=True, timeout=60)


def rows(text):
    return [json.loads(line) for line in text.splitlines()]


class InvocationEventRoutes(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.base = Path(self.folder.name)

    def test_isolated_journal_open_is_parent_event_and_prelude_is_not_redisplayed(self):
        log = journal.EvidenceLog()
        self.addCleanup(log.close)
        screen = io.StringIO()
        ui = terminal_ui.UI(color="never", stream=screen, output="debug", log=log)
        ui.event("fixture.prelude", {"label": "before actual private file creation"})
        path = self.base / "evidence.jsonl"
        log.open(path, lambda _fd, _stat: True)
        self.assertEqual(log.last_synchronized_sequence, ui.events.sequence)
        ui.event("fixture.after", {"label": "after confirmed synchronization"})
        self.assertTrue(log.close())
        file_rows = rows(path.read_text(encoding="utf-8"))
        screen_rows = rows(screen.getvalue())
        self.assertEqual(file_rows, screen_rows)
        self.assertEqual([r["sequence"] for r in screen_rows], list(range(1, len(screen_rows) + 1)))
        self.assertEqual([r["kind"] for r in screen_rows].count("journal.open"), 1)
        self.assertEqual([r["kind"] for r in screen_rows].count("fixture.prelude"), 1)
        self.assertEqual(screen_rows[-1]["kind"], "journal.close")

    def test_debug_stdout_and_file_have_same_event_scope_and_post_close_receipt(self):
        path = self.base / "activity.jsonl"
        result = invoke(["inspect", "--simulate", "sata-ssd", "--yes",
                         "--output", "debug", "--log-level", "debug", "--log", str(path)], self.base)
        self.assertEqual(result.returncode, 0, result.stderr)
        file_rows = rows(path.read_text(encoding="utf-8"))
        screen_rows = rows(result.stdout)
        self.assertEqual(file_rows, screen_rows[:len(file_rows)])
        self.assertEqual([r["sequence"] for r in screen_rows], list(range(1, len(screen_rows) + 1)))
        self.assertEqual([r["kind"] for r in file_rows].count("journal.open"), 1)
        self.assertEqual(file_rows[-1]["kind"], "journal.close")
        self.assertEqual(screen_rows[-1]["kind"], "journal.delivery")
        self.assertEqual(screen_rows[-1]["payload"]["status"], "synchronized")

    def test_early_valid_debug_request_preserves_jsonl_on_rejection(self):
        common = ["--simulate", "sata-hdd", "--output", "debug", "--no-log"]
        for tail in (["--interactive"],
                     ["--yes", "--preferences-file", str(self.base / "missing.json")],
                     ["--log-level", "normal"]):
            with self.subTest(args=tail):
                result = invoke(common + tail, self.base)
                self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
                observed = rows(result.stdout)
                self.assertTrue(observed, "A valid event route must retain its rejection")
                self.assertEqual([r["sequence"] for r in observed], list(range(1, len(observed) + 1)))
                self.assertTrue(any("result_guidance" in row["payload"] for row in observed))
                self.assertFalse(any(row["kind"] == "command.start" for row in observed))
        self.assertEqual(list(self.base.iterdir()), [])

    def test_parse_rejection_does_not_pollute_machine_stdout(self):
        result = invoke(["--simulate", "sata-hdd", "--output", "debug", "--no-log",
                         "--not-a-real-option"], self.base)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, "")
        self.assertIn("error:", result.stderr)

    def test_in_session_editor_cannot_replace_human_stream_with_jsonl(self):
        ui = terminal_ui.UI(color="never", stream=io.StringIO(), output="normal")
        cfg = models.Config(simulate="sata-hdd", interactive=True, log_level="none")
        with mock.patch.object(ui, "question", return_value="debug"):
            edited = operator_review.edit_setting(cfg, "audit_output", simulation.simulated_device("sata-hdd"), ui)
        self.assertFalse(edited)
        self.assertEqual((cfg.audit_output, ui.output), ("normal", "normal"))
        ui.text("Human control remains visible.")
        self.assertIn("Human control remains visible.", ui.stream.getvalue())

    def test_doctor_json_is_one_document_for_each_compatible_display(self):
        for level in ("concise", "normal", "verbose"):
            with self.subTest(level=level):
                result = invoke(["doctor", "--json", "--output", level, "--no-log"], self.base)
                self.assertEqual(result.returncode, 0, result.stderr)
                report = json.loads(result.stdout)
                self.assertEqual(report["report_type"], "host_capability_inventory")
                self.assertFalse(report["target_accessed"])
                self.assertFalse(report["operation_authorization"])
        rejected = invoke(["doctor", "--json", "--output", "debug", "--no-log"], self.base)
        self.assertEqual(rejected.returncode, 2)
        self.assertEqual(rejected.stdout, "")

    def test_doctor_report_event_is_retained_in_protected_complete_log(self):
        # The actual target-free backing guard can prove tmpfs independence.
        if not Path("/dev/shm").is_dir() or not os.access("/dev/shm", os.W_OK):
            self.skipTest("no writable tmpfs for a target-free protected journal")
        with tempfile.TemporaryDirectory(dir="/dev/shm") as directory:
            path = Path(directory) / "doctor.jsonl"
            result = invoke(["doctor", "--json", "--log", str(path), "--log-level", "debug"],
                            self.base)
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads(result.stdout)
            logged = rows(path.read_text(encoding="utf-8"))
            reports = [row["payload"] for row in logged if row["kind"] == "doctor.report"]
            self.assertEqual(reports, [report])

    def test_internal_doctor_default_is_a_valid_canonical_mode(self):
        report = host.collect_host_capabilities()
        self.assertFalse(report["target_accessed"])


if __name__ == "__main__":
    unittest.main()
