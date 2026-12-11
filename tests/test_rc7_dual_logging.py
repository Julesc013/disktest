"""Real synthetic invocation and disposable-file witnesses for both journal roles."""
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from disktest_core import events, journal, journal_setup, log_backing, models
from disktest_core import runtime_errors, simulation, terminal_ui
from test_display_05 import Terminal

ROOT = Path(__file__).resolve().parents[1]


def rows(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


class DualJournalCLI(unittest.TestCase):
    def setUp(self):
        if os.geteuid() == 0:
            self.skipTest("Isolated ordinary-account state fixture")
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.state = self.root / "state"
        self.env = dict(os.environ, XDG_STATE_HOME=str(self.state))

    def invoke(self, *args):
        return subprocess.run([sys.executable, "-I", "-S", "-B", str(ROOT / "disktest.py"), *args],
                              env=self.env, cwd=self.root, capture_output=True, text=True, timeout=40)

    def internal(self):
        return sorted(self.state.glob("disktest/logs/session-*.jsonl"))

    def operator(self):
        return sorted(self.state.glob("disktest/operator-logs/*.log.txt"))

    def test_concurrent_first_run_creates_private_shared_state(self):
        from concurrent.futures import ThreadPoolExecutor
        def run(index):
            value = self.invoke("--simulate", "sata-ssd", "--plan-only", "--no-log",
                                "--output", "debug", "--color", "never")
            self.assertEqual(value.returncode, 0, value.stdout + value.stderr)
        with ThreadPoolExecutor(max_workers=8) as pool:
            list(pool.map(run, range(8)))
        self.assertEqual(len(self.internal()), 8)
        self.assertEqual(self.operator(), [])
        for path in self.internal():
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(rows(path)[-1]["payload"]["role"], "internal-debug")

    def test_directory_creation_race_rechecks_privacy(self):
        from types import SimpleNamespace
        runner = SimpleNamespace(simulated=True, local_io=lambda label, action: action())
        identity = journal_setup.log_operator_identity()
        actual_mkdir = os.mkdir
        for mode, accepted in ((0o700, True), (0o755, False)):
            parent = self.root / ("race-" + str(mode))
            def competing_mkdir(name, permissions, *, dir_fd=None):
                actual_mkdir(name, mode, dir_fd=dir_fd)
                raise FileExistsError(17, "simulated concurrent mkdir", name)
            with mock.patch.object(os, "mkdir", side_effect=competing_mkdir):
                if accepted:
                    journal_setup.prepare_default_log_directory(parent / "raw.jsonl", identity, runner)
                else:
                    with self.assertRaisesRegex(runtime_errors.CheckError, "not private"):
                        journal_setup.prepare_default_log_directory(parent / "raw.jsonl", identity, runner)

    def test_unset_operator_file_is_off_but_private_debug_is_retained(self):
        result = self.invoke("inspect", "--simulate", "sas-short-same-hour", "--work-order", "SYNTHETIC",
                             "--color", "never")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(self.internal()), 1)
        self.assertEqual(self.operator(), [])

    def test_explicit_named_verbose_and_independent_debug(self):
        args = ["inspect", "--simulate", "sas-short-same-hour", "--work-order", "qo123456",
                "--color", "never", "--output", "verbose", "--progress", "plain", "--log-level", "verbose"]
        first = self.invoke(*args)
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        internal, = self.internal()
        operator, = self.operator()
        self.assertTrue(operator.name.startswith("QO123456_"))
        self.assertIn(simulation.simulated_device("sas-short-same-hour").serial, operator.name)
        self.assertEqual(operator.read_text(), first.stdout)
        evidence = rows(internal)
        self.assertEqual(evidence[-1]["payload"]["role"], "internal-debug")
        self.assertEqual([row["sequence"] for row in evidence], list(range(1, len(evidence)+1)))
        self.assertTrue(any(row["kind"] == "command.output" for row in evidence))
        selection = [row["payload"] for row in evidence if row["kind"] == "logging.selection"]
        self.assertEqual([(r["role"], r["level"], r["history"]) for r in selection],
                         [("internal-debug", "debug", "append"), ("operator", "verbose", "append")])
        self.assertEqual(selection[1]["work_order_reference"].lower(), "qo123456")
        self.assertEqual(internal.stat().st_mode & 0o777, 0o600)
        self.assertEqual(operator.stat().st_mode & 0o777, 0o600)
        contents = operator.read_bytes()
        repeated = self.invoke(*args)
        self.assertEqual(repeated.returncode, 0, repeated.stderr)
        self.assertEqual(len(self.internal()), 2)
        self.assertEqual(len(self.operator()), 2)
        self.assertEqual(operator.read_bytes(), contents)
        self.assertTrue(any(p.name.endswith("_2.log.txt") for p in self.operator()))

    def test_no_operator_log_keeps_exact_debug_and_pure_help_remains_file_free(self):
        for flag in ("--help", "--version"):
            self.assertEqual(self.invoke(flag).returncode, 0)
        self.assertEqual(self.internal(), [])
        run = self.invoke("inspect", "--simulate", "sata-ssd", "--no-log", "--output", "debug")
        self.assertEqual(run.returncode, 0, run.stderr)
        private, = self.internal()
        self.assertEqual(private.read_text(), run.stdout)
        self.assertEqual(self.operator(), [])
        self.assertEqual(rows(private)[-1]["payload"]["role"], "internal-debug")
        report = self.invoke("doctor", "--json", "--no-log")
        self.assertEqual(report.returncode, 0, report.stderr)
        self.assertFalse(json.loads(report.stdout)["target_accessed"])
        self.assertEqual(len(self.internal()), 2)
        self.assertEqual(self.operator(), [])

    def test_failed_required_open_precedes_any_synthetic_effect(self):
        # A regular file is deliberately used where a private state directory
        # is required. No privileged or physical operation is performed.
        self.state.write_text("keep")
        run = self.invoke("--simulate", "sata-ssd", "--yes", "--job-checked", "--allow-destructive",
                          "--no-log", "--color", "never", "--output", "debug")
        self.assertEqual(run.returncode, 2, run.stderr)
        self.assertEqual(self.state.read_text(), "keep")
        self.assertFalse(any(row["kind"] == "command.start" for row in
                             [json.loads(line) for line in run.stdout.splitlines()]))
        self.assertIn("Evidence incomplete", run.stderr)

    def test_home_name_uses_safe_components_and_collision_suffix(self):
        device = simulation.simulated_device("sata-hdd")
        identity = {"home": str(self.root), "uid": os.geteuid(), "gid": os.getegid(), "route": "ordinary-user"}
        config = models.Config(brand="DELL", order_ref="QO012345")
        first = Path(journal_setup.target_log_destination("verbose", identity, "fixture", config, device))
        self.assertEqual(first.parent, self.root)
        self.assertTrue(first.name.startswith("QO012345_DELL_"))
        first.write_text("keep")
        second = Path(journal_setup.target_log_destination("verbose", identity, "fixture", config, device))
        self.assertTrue(second.name.endswith("_2.log.txt"))
        self.assertEqual(first.read_text(), "keep")


class DualJournalRetention(unittest.TestCase):
    def test_live_history_replays_both_policies_without_rewriting(self):
        for history in ("append", "display"):
            with self.subTest(history=history), tempfile.TemporaryDirectory() as directory, \
                    mock.patch.dict(os.environ, {"TERM":"xterm-256color"}):
                root = Path(directory)
                human = journal.EvidenceLog("concise", isolated=False, history=history)
                internal = journal.EvidenceLog("debug", isolated=False, role="internal-debug")
                terminal = Terminal(columns=120, lines=24)
                try:
                    ui = terminal_ui.UI("never", terminal.stream, output="concise",
                                        log=human, internal_log=internal)
                    internal.open(root / "private.jsonl", lambda fd, st: True)
                    human.open(root / "activity.log.txt", lambda fd, st: True)
                    ui.text("Beginning retained progress")
                    before = Path(human.path).read_bytes()
                    terminal.read()
                    progress = []
                    for count in (10, 20, 30, 40, 50, 60):
                        ui.transfer(count, 100, 2, force=True)
                        progress.append(terminal.read())
                    self.assertTrue(ui.live)
                    self.assertEqual(sum(part.count("\r\x1b[K") for part in progress), 6)
                    interim = Path(human.path).read_bytes()
                    self.assertTrue(interim.startswith(before))
                    # The writer must append even after its current file offset
                    # is changed, not replace a previously committed line.
                    os.lseek(human.fd, 0, os.SEEK_SET)
                    ui.finish_progress()
                    ui.text("Stage settled")
                    ending = terminal.read()
                    self.assertIn("60", ending)
                    self.assertIn("Stage settled", ending)
                    human.close()
                    ui.log = None
                    internal.close()
                    retained = Path(human.path).read_text()
                    raw = rows(Path(internal.path))
                    observations = [row for row in raw if row["kind"] == "message" and row["payload"].get("layout") == "progress"]
                    self.assertEqual(len(observations), 6)
                    self.assertTrue(Path(human.path).read_bytes().startswith(interim))
                    stop = next(r["sequence"] for r in raw if r["kind"] == "journal.close" and r["payload"]["role"] == "operator")
                    self.assertEqual(retained, "".join(events.project_events(raw[:stop], "concise", history)))
                    for observed in observations[:-1]:
                        self.assertEqual(observed["payload"]["text"] in retained, history == "append")
                    self.assertIn(observations[-1]["payload"]["text"], retained)
                    self.assertEqual(raw[-1]["payload"]["role"], "internal-debug")
                finally:
                    if not human.closed:
                        human.close()
                    if not internal.closed:
                        internal.close()
                    terminal.close()

    def test_plain_display_history_retains_all_states(self):
        with tempfile.TemporaryDirectory() as directory:
            human = journal.EvidenceLog("concise", isolated=False, history="display")
            private = journal.EvidenceLog("debug", isolated=False, role="internal-debug")
            stream = io.StringIO()
            ui = terminal_ui.UI("never", stream, output="concise", progress="plain", log=human, internal_log=private)
            private.open(Path(directory)/"raw.jsonl", lambda fd, st: True)
            human.open(Path(directory)/"human.txt", lambda fd, st: True)
            for count in (1, 2, 3):
                ui.progress("sample %d" % count, force=True)
            ui.finish_progress()
            human.close()
            ui.log = None
            private.close()
            self.assertEqual(Path(human.path).read_text(), stream.getvalue())
            self.assertEqual(stream.getvalue().count("sample "), 3)

    def test_internal_cannot_be_disabled_and_both_locations_are_checked(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            human = journal.EvidenceLog("normal", isolated=False)
            private = journal.EvidenceLog("debug", isolated=False, role="internal-debug")
            ui = terminal_ui.UI("never", io.StringIO(), log=human, internal_log=private)
            private.open(root/"private.jsonl", lambda fd, st: True)
            human.open(root/"human.txt", lambda fd, st: True)
            with self.assertRaises(runtime_errors.CheckError):
                private.discard()
            with self.assertRaises(runtime_errors.CheckError):
                private.history = "display"
            device = simulation.simulated_device("sata-ssd")
            # Remove the human name: checkpoint must hold even while the
            # independent private writer and its inode remain available.
            Path(human.path).rename(root/"moved.txt")
            with self.assertRaises(runtime_errors.CheckError):
                log_backing.checkpoint_log(ui, device, simulation.SimRunner("sata-ssd", ui))
            self.assertTrue(ui.audit_failed)
            self.assertTrue(private.active)
            ui.log = None
            human.close()
            private.close()


if __name__ == "__main__":
    unittest.main()
