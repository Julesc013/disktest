"""Source ownership, canonical inputs and independent evidence controls for RC4."""
import ast
import base64
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import shutil
import tempfile
import sys
import unittest
from unittest import mock

from disktest_core import (
    cli_schema, command_builders, command_runner, engine, events, evidence_ledger,
    models, requests, result_model, runtime_errors, saved_settings, settings,
    simulation, terminal_ui, version,
)

ROOT = Path(__file__).resolve().parents[1]


class RuntimeOwnershipTests(unittest.TestCase):
    def test_relative_runtime_imports_are_acyclic_and_owners_are_unique(self):
        package = ROOT / "disktest_core"
        graph, owned = {}, {}
        for file in sorted(package.glob("*.py")):
            tree = ast.parse(file.read_text())
            graph[file.stem] = set()
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom):
                    self.assertFalse(any(item.name == "*" for item in node.names))
                    if node.level == 1:
                        graph[file.stem].update([node.module] if node.module else [item.name for item in node.names])
            for node in tree.body:
                if isinstance(node, (ast.ClassDef, ast.FunctionDef)):
                    owned.setdefault(node.name, []).append(file.stem)
        visiting, visited = set(), set()
        def visit(name):
            self.assertNotIn(name, visiting, "Circular application module dependency")
            if name in visited:
                return
            visiting.add(name)
            for dependency in graph[name]:
                visit(dependency)
            visiting.remove(name)
            visited.add(name)
        for owner in graph:
            visit(owner)
        for symbol, owner in (("Runner", "command_runner"), ("Execution", "execution_flow"),
                              ("Probe", "linux_discovery"), ("EvidenceLog", "journal"),
                              ("EvidenceLedger", "evidence_ledger"), ("argument_parser", "cli_schema")):
            self.assertEqual(owned[symbol], [owner])

    def test_version_and_help_do_not_import_execution_stack(self):
        # Execute actual bootstrap from the application directory with isolated
        # imports. Catch argparse's successful help exit to observe imports.
        program = """
import sys
sys.path.insert(0, sys.argv[1])
from disktest_core import bootstrap
try:
    code = bootstrap.main([sys.argv[2]])
except SystemExit as exc:
    code = exc.code
assert code == 0
assert "disktest_core.execution_flow" not in sys.modules
assert "disktest_core.command_runner" not in sys.modules
print("LIGHTWEIGHT_HELPER_OK")
"""
        for flag in ("--version", "--help"):
            result = subprocess.run([sys.executable, "-I", "-S", "-B", "-c", program, str(ROOT), flag],
                                    capture_output=True, text=True, timeout=20)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("LIGHTWEIGHT_HELPER_OK", result.stdout)


class CanonicalInputTests(unittest.TestCase):
    def test_old_display_spellings_normalize_once_for_helpers_and_workflows(self):
        for arguments in (["doctor", "--json", "--audit-output", "compact"],
                          ["inspect", "sdz", "--output=readable"]):
            request = requests.normalize_request(arguments)
            parsed = cli_schema.argument_parser().parse_args(request.arguments)
            self.assertEqual(parsed.audit_output, "concise")
        with self.assertRaises(requests.RequestError):
            requests.normalize_request(["doctor", "--output", "normal", "--audit-output", "full"])
        with self.assertRaises(runtime_errors.CheckError):
            terminal_ui.UI(output="native")
        with self.assertRaises(runtime_errors.CheckError):
            settings.setting_value("log_level", "native")

    def test_ignored_workload_and_helper_arguments_are_rejected_before_discovery(self):
        for arguments in (["inspect", "sdz", "--self-test", "long"],
                          ["inspect", "sdz", "--report", "/tmp/fixture.json"],
                          ["doctor", "--json", "--job-checked"],
                          ["doctor", "--json", "--doctor"],
                          ["catalog", "steps", "--set-step", "zero=on"]):
            with self.subTest(args=arguments), self.assertRaises(requests.RequestError):
                requests.normalize_request(arguments)

    def test_documented_exec_wrapper_preserves_source_argv_and_exit_status(self):
        with tempfile.TemporaryDirectory(prefix="disktest wrapper ") as folder:
            root = Path(folder)
            source = root / "source folder"
            source.mkdir()
            shutil.copy2(ROOT / "disktest.py", source / "disktest.py")
            shutil.copytree(ROOT / "disktest_core", source / "disktest_core",
                            ignore=shutil.ignore_patterns("__pycache__"))
            wrapper = root / "test command"
            wrapper.write_text('#!/bin/sh\nexec "$DISKTEST_PYTHON" -I -S "$DISKTEST_SOURCE" "$@"\n')
            wrapper.chmod(0o700)
            env = dict(os.environ, XDG_STATE_HOME=str(root / "state"), DISKTEST_PYTHON=sys.executable,
                       DISKTEST_SOURCE=str(source / "disktest.py"))
            for arguments in (["--version"], ["catalog", "steps", "--no-log"],
                              ["inspect", "--simulate", "sata-ssd", "--no-log",
                               "--expect-model", "a different model with spaces"]):
                direct = subprocess.run([sys.executable, "-I", "-S", str(source / "disktest.py")] + arguments,
                                        env=env, cwd=str(root), capture_output=True, text=True, timeout=20)
                wrapped = subprocess.run([str(wrapper)] + arguments, env=env, cwd=str(root),
                                         capture_output=True, text=True, timeout=20)
                # The rejected expectation takes the normal synthetic path and
                # must not turn into a successful wrapper exit.
                self.assertEqual(wrapped.returncode, direct.returncode, wrapped.stderr)
                if "--expect-model" in arguments:
                    self.assertNotEqual(wrapped.returncode, 0)
                else:
                    import re
                    without_clock = lambda text: re.sub(r"(?m)^\[\d{2}:\d{2}:\d{2}\] ", "[TIME] ", text)
                    self.assertEqual(without_clock(wrapped.stdout), without_clock(direct.stdout))
                    # A meaningful helper has its own mandatory private journal.
                    # Normalize only its unique pathname, not its exit or output.
                    def receipt(proc):
                        line = next((row for row in proc.stderr.splitlines()
                                     if row.startswith("Internal Debug saved and synchronized: ")), None)
                        if line:
                            raw = Path(line.split(": ", 1)[1])
                            self.assertTrue(raw.is_file())
                            self.assertEqual(json.loads(raw.read_text().splitlines()[-1])["payload"]["role"], "internal-debug")
                        return re.sub(r"session-[0-9a-f]{32}\.jsonl", "session-ID.jsonl", proc.stderr)
                    self.assertEqual(receipt(wrapped), receipt(direct))

    def test_material_parameter_projection_preserves_both_review_scopes(self):
        import dataclasses
        config = models.Config()
        common = models.material_parameters(config)
        bound = models.material_parameters(config, exception=True)
        self.assertEqual(set(common), set(models.MATERIAL_PARAMETER_FIELDS))
        self.assertIn("preserve_data", common)
        self.assertIn("read_engine_policy", common)
        self.assertEqual(common["self_test_origin"], "default")
        self.assertEqual(set(bound) - set(common), {"profile", "full_write_required"})
        self.assertEqual({name: bound[name] for name in common}, common)
        self.assertLessEqual(set(bound), {item.name for item in dataclasses.fields(config)})
        # Presentation and file delivery do not change this parameter scope.
        config.audit_output = "debug"
        config.log_path = "/fixture"
        self.assertEqual(models.material_parameters(config, exception=True), bound)
        config.self_test_origin = "invocation"
        self.assertNotEqual(models.material_parameters(config), common)
        self.assertNotEqual(models.material_parameters(config, exception=True), bound)
        config.self_test_origin = "default"
        self.assertEqual(models.material_parameters(config, exception=True), bound)
        config.read_depth = 16
        self.assertNotEqual(models.material_parameters(config), common)
        self.assertNotEqual(models.material_parameters(config, exception=True), bound)

    def test_release_default_and_reviewed_settings_producers(self):
        with mock.patch.object(version, "VERSION", "1.0.0"):
            self.assertEqual(models.Config().log_level, "none")
        self.assertEqual(models.Config().log_level, "none")
        with mock.patch.object(version, "VERSION", "0.9.0-rc.6"):
            self.assertEqual(models.Config().log_level, "debug")
        for source in ("0.9.0-rc.3", "0.9.0-rc.4"):
            self.assertEqual(saved_settings.recovery_settings_semantics(source, "0.9.0-rc.4"), "settings-rc3")
        for source in ("0.9.0-rc.1", "0.9.0-rc.2", "0.9.0-rc.3", "0.9.0-rc.4", "0.9.0-rc.5"):
            self.assertIn(saved_settings.recovery_settings_semantics(source, "0.9.0-rc.5"),
                          ("settings-rc1-rc2", "settings-rc3"))
        for source in ("0.9.0-rc.6", "0.9.0", "1.0.0"):
            with self.assertRaises(runtime_errors.CheckError):
                saved_settings.recovery_settings_semantics(source, "0.9.0-rc.5")
        self.assertEqual(events.resolve_log_level("1.0.0", saved_level="debug")[0], "debug")


class CompleteEventTests(unittest.TestCase):
    def test_command_invocation_is_one_verbose_and_debug_record(self):
        stream = io.StringIO()
        ui = terminal_ui.UI("never", stream, output="verbose")
        rows = []
        ui.events.add_sink(rows.append)
        runner = command_runner.Runner(ui)
        argv = ["smartctl", "--device", "sat", "/dev/disk with spaces"]
        runner.command_started(argv)

        self.assertEqual(stream.getvalue().count("$ smartctl"), 1)
        self.assertEqual(stream.getvalue().count("/dev/disk with spaces"), 1)
        self.assertEqual(len(rows), 1)
        start = rows[0]
        self.assertEqual(start.as_dict()["kind"], "command.start")
        self.assertEqual(start.as_dict()["category"], "display")
        self.assertEqual(events.render_event(start, "concise"), "")
        self.assertEqual(events.render_event(start, "normal"), "")
        self.assertEqual(events.render_event(start, "verbose").count("$ smartctl"), 1)
        machine = json.loads(events.render_event(start, "debug"))
        self.assertEqual(machine["payload"]["argv"], argv)
        self.assertNotIn("display_text", machine["payload"])

    def test_unlogged_prompt_stays_visible_without_emitting_duplicate_event(self):
        stream = io.StringIO()
        ui = terminal_ui.UI("never", stream, output="normal")
        rows = []
        ui.events.add_sink(rows.append)
        ui.say("$ fixture --read-only", log=False)
        self.assertIn("$ fixture --read-only", stream.getvalue())
        self.assertEqual(rows, [])

    def test_simulated_verbose_command_lifecycle_is_rendered_once(self):
        stream = io.StringIO()
        ui = terminal_ui.UI("never", stream, output="verbose")
        rows = []
        ui.events.add_sink(rows.append)
        runner = simulation.SimRunner("sata-ssd", ui)
        result = runner.run(command_builders.smart_command(runner.device))

        self.assertEqual(result.returncode, 0)
        visible = stream.getvalue()
        self.assertEqual(visible.count("  $ smartctl"), 1)
        self.assertEqual(visible.count("Exit status: 0"), 1)
        self.assertFalse(any(item.as_dict()["kind"] == "message" and
                             str(item.as_dict()["payload"].get("text", "")).startswith((
                                 "  $ ", "Exit status")) for item in rows))
        terminal = next(item for item in rows if item.as_dict()["kind"] == "command.terminal")
        self.assertTrue(terminal.as_dict()["payload"]["simulated"])
        self.assertIn("Exit status", events.render_event(terminal, "verbose"))
        self.assertEqual(json.loads(events.render_event(terminal, "debug"))["payload"]["status"], 0)

    def test_complete_render_has_one_native_body_and_normal_excerpt_is_separate(self):
        stream = io.StringIO()
        ui = terminal_ui.UI("never", stream, output="verbose")
        rows = []
        ui.events.add_sink(rows.append)
        runner = command_runner.Runner(ui)
        # A controlled in-memory result, with exactly one command output
        # record followed by complete terminal provenance.
        runner.simulated = True
        provenance = runner.command_started(["fixture"])
        marker = "SYNTHETIC-OUTPUT-BODY-927"
        runner.command_finished(models.CommandResult(["fixture"], 0, marker + "\n"), provenance)
        self.assertEqual(stream.getvalue().count(marker), 1)
        output = [item for item in rows if item.as_dict()["kind"] == "command.output"]
        self.assertEqual(b"".join(base64.b64decode(item.as_dict()["payload"]["data"]) for item in output),
                         (marker + "\n").encode())
        self.assertFalse(any(item.as_dict()["kind"] == "command.excerpt" for item in rows))
        self.assertNotIn(marker, "".join(events.render_event(item, "normal") for item in rows))
        self.assertEqual("".join(events.render_event(item, "verbose") for item in rows).count(marker), 1)

    def test_decision_record_includes_context_without_duplicate_card(self):
        ui = terminal_ui.UI("never", io.StringIO())
        ui.output = "debug"
        ui.machine_stream = ui.stream
        # Debug output has one underlying card record with structured context.
        ui.result("Incomplete", "Synthetic observation", "Review the drive", verdict="DISKTEST ERROR — INCOMPLETE")
        rows = [json.loads(row) for row in ui.stream.getvalue().splitlines()]
        decisions = [row["payload"]["result_guidance"] for row in rows if "result_guidance" in row["payload"]]
        self.assertEqual(len(decisions), 1)
        self.assertEqual(decisions[0]["why"], "Synthetic observation")
        self.assertEqual(decisions[0]["next"], "Review the drive")


class IndexedEvidenceTests(unittest.TestCase):
    def test_finding_ownership_lookup_does_not_scan_retained_history(self):
        ledger = evidence_ledger.EvidenceLedger(result_model.Outcome(), 4096)
        views = [ledger.finding("synthetic", str(index)) for index in range(1000)]
        class NoIteration(list):
            def __iter__(self):
                raise AssertionError("Finding lookup scanned existing history")
        ledger._findings = NoIteration(ledger._findings)
        ledger._finding_views = NoIteration(ledger._finding_views)
        for view in (views[0], views[499], views[-1]):
            ledger.transition(view, "investigating", "Independent synthetic control")
        with self.assertRaises(runtime_errors.CheckError):
            ledger.transition(dict(views[-1]), "investigating", "Not owned")
        views[-1]["summary"] = "changed external projection"
        with self.assertRaises(runtime_errors.CheckError):
            ledger.transition(views[-1], "investigating", "Tampered view")
