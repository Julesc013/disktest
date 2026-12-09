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
        self.assertTrue(result.stdout.encode().startswith(path.read_bytes()))
        internal = Path(next(line.split(": ", 1)[1] for line in result.stderr.splitlines()
                             if line.startswith("Internal Debug saved and synchronized: ")))
        self.assertEqual(internal.read_bytes(), result.stdout.encode())
        self.assertEqual([r["sequence"] for r in screen_rows], list(range(1, len(screen_rows) + 1)))
        self.assertEqual(sum(r["kind"] == "journal.open" and r["payload"].get("role") == "operator" for r in file_rows), 1)
        self.assertEqual(file_rows[-1]["kind"], "journal.close")
        self.assertEqual(screen_rows[-1]["kind"], "journal.close")
        self.assertIn("Final synchronized sequence: " + str(file_rows[-1]["sequence"]), result.stderr)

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


class CompleteHumanEventTests(unittest.TestCase):
    def test_verbose_screen_is_single_body_and_complete_journal_keeps_context(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "verbose.log.txt"
            log = journal.EvidenceLog(level="verbose", isolated=False)
            self.addCleanup(log.close)
            screen = io.StringIO()
            ui = terminal_ui.UI("never", screen, output="verbose", log=log)
            log.open(path, lambda fd, info: True)
            ui.record("Decision body\n", event_fields={"fixture_context": "complete"})
            self.assertEqual(screen.getvalue().count("Decision body"), 1)
            log.close()
            stored = path.read_text()
            self.assertEqual(screen.getvalue(), stored)
            self.assertEqual(stored.count("Decision body"), 1)
            self.assertNotIn('fixture_context', stored)
            self.assertNotIn("monotonic_seconds", stored)
            self.assertIn("Recording: status: close requested", stored)

    def test_verbose_command_preserves_exact_context_input_and_terminal_flags(self):
        from disktest_core import events
        captured = []
        stream = events.EventStream(captured.append, session_id="synthetic")
        started = stream.start_command("cmd-1", ["fixture", "literal argument"],
            executable="/synthetic/utility", supplied_input=b"input\0", simulated=True)
        shown = events.render_event(started, "verbose")
        self.assertNotIn("/synthetic/utility", shown)
        self.assertEqual(started.as_dict()["payload"]["executable"], "/synthetic/utility")
        self.assertIn("Supplied input (6 bytes): b'input\\x00'", shown)
        self.assertNotIn("aW5wdXQA", shown)
        self.assertEqual(started.as_dict()["payload"]["input"], "aW5wdXQA")
        self.assertEqual(started.as_dict()["command_id"], "cmd-1")
        self.assertEqual(shown.count("fixture 'literal argument'"), 1)
        terminal = stream.finish_command("cmd-1", {
            "status": 7, "interrupted": True, "timed_out": False, "skipped": False,
            "elapsed_seconds": 1.234567, "paused_seconds": 0.123456,
            "stop_kind": "operator", "capture_truncated": True, "simulated": True,
            "actor_state": "terminated", "cleanup_causes": [{"kind": "synthetic"}]})
        visible = events.render_event(terminal, "verbose")
        for fragment in ('elapsed 1.235s', 'paused 0.123s', 'interrupted',
                         'native capture incomplete', 'cleanup causes'):
            self.assertIn(fragment, visible)
        self.assertNotIn('"capture_truncated"', visible)
        self.assertEqual(terminal.as_dict()["payload"]["elapsed_seconds"], 1.234567)
        self.assertEqual(terminal.as_dict()["payload"]["paused_seconds"], 0.123456)
        self.assertFalse(terminal.as_dict()["payload"]["timed_out"])
        self.assertEqual([event.as_dict()["event_id"] for event in captured],
                         ["synthetic:%d" % n for n in range(1, len(captured) + 1)])
        times = [event.as_dict()["monotonic_seconds"] for event in captured]
        self.assertEqual(times, sorted(times))

    def test_dialogue_has_stable_presented_and_canonical_resolution(self):
        ui = terminal_ui.UI("never", io.StringIO())
        captured = []
        ui.events.add_sink(captured.append)
        with mock.patch("builtins.input", side_effect=["invalid", "y"]):
            answer = ui.question("Fixture approval", "no", ("yes", "no", "other"))
        self.assertEqual(answer, "yes")
        presented = [row.as_dict()["payload"] for row in captured if row.as_dict()["kind"] == "dialogue.presented"]
        resolved = [row.as_dict()["payload"] for row in captured if row.as_dict()["kind"] == "dialogue.resolved"]
        self.assertEqual(len(presented), 2)
        self.assertEqual(len(resolved), 2)
        self.assertEqual(presented[0]["decision_id"], presented[1]["decision_id"])
        self.assertEqual([row["attempt"] for row in presented], [1, 2])
        self.assertEqual([row["disposition"] for row in resolved], ["invalid-choice", "accepted"])
        self.assertEqual(resolved[-1]["canonical"], "yes")
        self.assertEqual(presented[0]["default"], "no")


    def test_every_reached_help_stay_and_nested_quit_attempt_has_one_resolution(self):
        ui = terminal_ui.UI("never", io.StringIO())
        observed = []
        ui.events.add_sink(lambda event: observed.append(event.as_dict()))
        # Help; protected explicit quit declined; Back stays here; default-No
        # opens protected quit, also declined; explicit Yes finally accepted.
        with mock.patch("builtins.input", side_effect=["?", "q", "", "b", "", "", "yes"]):
            self.assertEqual(ui.question("Fixture decision", "no", ("yes","no"),
                escape_value="stay", quit_on_no=True), "yes")
        presented = [r['payload'] for r in observed if r['kind']=='dialogue.presented']
        resolved = [r['payload'] for r in observed if r['kind']=='dialogue.resolved']
        identity = lambda r: (r['decision_id'],r['attempt'])
        self.assertEqual(len(presented),len(resolved))
        self.assertEqual({identity(r) for r in presented},{identity(r) for r in resolved})
        self.assertIn('navigation-stay',[r['disposition'] for r in resolved])
        self.assertIn('quit-declined',[r['disposition'] for r in resolved])
        self.assertEqual([r['canonical'] for r in resolved if r['canonical']=='yes'],['yes'])

    def test_internal_io_typed_terminal_keeps_original_cause_and_descriptor_custody(self):
        from disktest_core import command_runner
        ui = terminal_ui.UI("never", io.StringIO())
        seen = []
        ui.events.add_sink(seen.append)
        runner = command_runner.Runner(ui)
        self.assertEqual(runner.local_io("owned fixture", lambda: {"observed": 7}), {"observed": 7})
        def failure():
            raise runtime_errors.CheckError("synthetic observation refusal")
        with self.assertRaisesRegex(runtime_errors.CheckError, "synthetic observation refusal"):
            runner.local_io("failed fixture", failure)
        rows = [event.as_dict() for event in seen if event.as_dict()["kind"].startswith("internal_io.")]
        self.assertEqual([row["kind"] for row in rows], ["internal_io.start", "internal_io.terminal"] * 2)
        for first, second in ((rows[0], rows[1]), (rows[2], rows[3])):
            self.assertEqual(first["payload"]["activity_id"], second["payload"]["activity_id"])
        self.assertEqual(rows[1]["payload"]["status"], "completed")
        self.assertEqual(rows[3]["payload"]["status"], "not-completed")
        self.assertEqual(rows[3]["payload"]["exception_type"], "CheckError")
        self.assertIn("synthetic observation refusal", rows[3]["payload"]["reason"])
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary) / "owned-regular-file"
            target.write_bytes(b"fixture")
            def descriptor():
                return {"owned": True}, (os.open(str(target), os.O_RDONLY),)
            def fail_terminal(event):
                if event.as_dict()["kind"] == "internal_io.terminal":
                    raise OSError("synthetic sink failure")
            ui.events.add_sink(fail_terminal)
            with self.assertRaises(runtime_errors.CheckError):
                runner.local_io("receive owned descriptor", descriptor, descriptor_count=1)
            self.assertTrue(ui.audit_failed)
            for entry in Path("/proc/self/fd").iterdir():
                try:
                    self.assertNotEqual(os.readlink(str(entry)), str(target))
                except FileNotFoundError:
                    pass


if __name__ == "__main__":
    unittest.main()
