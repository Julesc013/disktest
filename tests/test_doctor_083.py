"""Host inventory is useful to automation and never selects a storage target."""
import contextlib
import io
import json
import unittest
from unittest import mock

import shutil
from disktest_core import cli_schema
from disktest_core import command_contracts
from disktest_core import engine
from disktest_core import execution_flow
from disktest_core import host
from disktest_core import linux_discovery
from disktest_core import models
from disktest_core import runtime_errors
from disktest_core import terminal_ui
from disktest_core import version



class HostInventoryTests(unittest.TestCase):
    def runner(self, replies):
        runner = mock.Mock()
        runner.ui = terminal_ui.UI(color="never", stream=io.StringIO())
        runner.available.side_effect = lambda name: name in replies
        runner.run.side_effect = lambda argv, **kwargs: replies[argv[0]]
        return runner

    def test_inventory_uses_only_code_owned_version_queries_and_no_target(self):
        replies = {name: models.CommandResult([name] + list(args), 0, name + " 1.0\n")
                   for name, _category, args in command_contracts.HOST_TOOL_QUERIES}
        runner = self.runner(replies)
        with mock.patch.object(linux_discovery, "Probe") as probe, mock.patch.object(execution_flow, "Execution") as execute:
            report = host.collect_host_capabilities(runner)
        probe.assert_not_called()
        execute.assert_not_called()
        self.assertFalse(report["target_accessed"])
        self.assertFalse(report["operation_authorization"])
        self.assertFalse(report["hardware_qualification_performed"])
        self.assertEqual(len(report["tools"]), len(command_contracts.HOST_TOOL_QUERIES))
        for call, (name, _category, arguments) in zip(runner.run.call_args_list, command_contracts.HOST_TOOL_QUERIES):
            self.assertEqual(call.args[0], [name] + list(arguments))
            self.assertEqual(call.kwargs["timeout"], 10)
            command_contracts.validate_command_contract(call.args[0])

    def test_missing_failed_empty_and_incomplete_versions_remain_distinct(self):
        replies = {"dd": models.CommandResult(["dd", "--version"], 0, "dd 1.0", truncated=True),
                   "fio": models.CommandResult(["fio", "--version"], 2, "unexpected program"),
                   "lsblk": models.CommandResult(["lsblk", "--version"], 0, ""),
                   "smartctl": models.CommandResult(["smartctl", "--version"], 0, "smartctl 7.x")}
        report = host.collect_host_capabilities(self.runner(replies))
        statuses = {row["name"]: row["status"] for row in report["tools"]}
        self.assertEqual(statuses["smartctl"], "reported")
        self.assertEqual(statuses["e2fsck"], "missing")
        self.assertTrue(all(statuses[name] == "unverified" for name in ("dd", "fio", "lsblk")))

    def test_stderr_banner_is_retained_and_query_exception_is_unverified(self):
        runner = self.runner({"e2fsck": None, "dd": None})
        def query(argv, **kwargs):
            if argv[0] == "dd":
                raise runtime_errors.CheckError("version query refused")
            return models.CommandResult(argv, 0, "", "e2fsck 1.47\n")
        runner.run.side_effect = query
        records = {row["name"]: row for row in host.collect_host_capabilities(runner)["tools"]}
        self.assertEqual(records["e2fsck"]["version_text"], "e2fsck 1.47")
        self.assertEqual(records["dd"]["status"], "unverified")
        self.assertIn("refused", records["dd"]["reason"])

    def test_report_binds_the_actual_launched_path_instead_of_an_earlier_lookup(self):
        provenance = models.CommandProvenance(("dd", "--version"), "/usr/bin/actual-dd",
                                         (1, 2, 3, 4, 5), "dd 9", "reported",
                                         "2026-12-02T00:00:00+00:00", "2026-12-02T00:00:01+00:00")
        result = models.CommandResult(["dd", "--version"], 0, "dd 9", provenance=provenance)
        with mock.patch.object(shutil, "which", return_value="/usr/bin/earlier-path"):
            records = host.collect_host_capabilities(self.runner({"dd": result}))["tools"]
        record = next(row for row in records if row["name"] == "dd")
        self.assertEqual(record["resolved_executable"], "/usr/bin/actual-dd")
        self.assertEqual(record["provenance"]["executable_identity"], (1, 2, 3, 4, 5))
        self.assertEqual(record["provenance"]["finished_utc"], "2026-12-02T00:00:01+00:00")

    def test_json_mode_outputs_one_document_and_does_not_enter_workflow(self):
        expected = {"schema_version": 1, "target_accessed": False, "version": version.VERSION}
        output = io.StringIO()
        with mock.patch.object(host, "collect_host_capabilities", return_value=expected), \
                mock.patch.object(linux_discovery, "Probe") as probe, \
                mock.patch.object(execution_flow, "execute") as execute, \
                contextlib.redirect_stdout(output):
            code = engine._run_main(["--doctor-json", "--color", "always", "--no-log"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(output.getvalue()), expected)
        self.assertNotIn("\x1b", output.getvalue())
        probe.assert_not_called()
        execute.assert_not_called()

    def test_human_and_json_switches_are_mutually_exclusive(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as caught:
            cli_schema.argument_parser().parse_args(["--doctor", "--doctor-json"])
        self.assertEqual(caught.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
