"""Corrected recovery contracts, using synthetic devices and forbidden native I/O.

These tests intentionally fail in 0.8.5. Their first commit records the red
checkpoint; subsequent fixes must preserve both the faults and positive controls.
"""
import json
import itertools
import types
import unittest
from unittest import mock

import subprocess
from disktest_core import command_builders
from disktest_core import command_contracts
from disktest_core import constants
from disktest_core import evidence_ledger
from disktest_core import execution_flow
from disktest_core import models
from disktest_core import result_model
from disktest_core import runtime_errors
from disktest_core import simulation

from test_qualification_083 import complete, environment


class RemedyRegressionTests(unittest.TestCase):
    def setUp(self):
        patch = mock.patch.object(subprocess, "Popen",
                                  side_effect=AssertionError("Native I/O forbidden in remedy fixtures"))
        patch.start()
        self.addCleanup(patch.stop)

    @staticmethod
    def async_runner(transform):
        class Injected(simulation.SimRunner):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                self.injected = []

            def command_finished(self, result, provenance):
                argv = result.argv
                if (argv[0] == "fio" and "--rw=read" in argv and
                        result.returncode and "io_setup" in result.stderr):
                    transform(result)
                    self.injected.append(result)
                return super().command_finished(result, provenance)
        return Injected

    @staticmethod
    def optional_runner(extra):
        class Injected(simulation.SimRunner):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                self.injected = []
                self.failure_index = None

            def command_finished(self, result, provenance):
                argv = result.argv
                if argv[:2] == ["nvme", "id-ctrl"] and "-H" in argv and not self.injected:
                    result.returncode, result.stdout = 1, ""
                    result.stderr = "id-ctrl: unknown option -H\n" + extra
                    self.injected.append(result)
                    self.failure_index = len(self.history) - 1
                return super().command_finished(result, provenance)
        return Injected

    def test_async_mixed_faults_never_select_synchronous_alternative(self):
        messages = (
            "fio: libaio: io_setup failed: Function not implemented\nInput/output error\n",
            "fio: libaio: io_setup failed: Function not implemented\nOperation not permitted\nInput/output error\n",
            "fio: libaio: Operation not permitted\nInput/output error\n",
        )
        for message in messages:
            with self.subTest(message=message):
                def change(result):
                    result.stderr = message
                out, workflow, runner, text = complete("async-fallback", self.async_runner(change))
                self.assertEqual(len(runner.injected), 1)
                self.assertFalse(workflow.read_backend_fallback, text)
                self.assertFalse(any(argv[0] == "fio" and "--rw=read" in argv and
                                     "--ioengine=psync" in argv for argv in runner.history))
                self.assertFalse(out.verdict.startswith("PASS"), text)
                self.assertTrue(out.path_fault)

    def test_optional_mixed_faults_cannot_be_closed_by_formatting_retry(self):
        for message in ("Connection reset\n", "Transport error\n", "Medium error\n", "Unrecovered read\n"):
            with self.subTest(message=message):
                out, workflow, runner, text = complete("nvme-ssd", self.optional_runner(message))
                self.assertEqual(len(runner.injected), 1)
                self.assertEqual(command_contracts.command_failure_kind(runner.injected[0]), "path-or-media")
                later = runner.history[runner.failure_index + 1:]
                self.assertFalse(any(argv[:2] == ["nvme", "id-ctrl"] and "-H" not in argv for argv in later), text)
                self.assertFalse(any(command_contracts.command_effect(argv) in ("metadata", "payload-write", "deallocate")
                                     for argv in later), text)
                self.assertFalse(out.verdict.startswith("PASS"), text)
                self.assertTrue(any(finding["category"] == "path-or-media" and
                                    finding["state"] not in evidence_ledger.EvidenceLedger.CLOSED_STATES
                                    for finding in out.findings))

    def test_pure_async_rejection_completes_exact_range_and_records_closure(self):
        out, workflow, runner, text = complete("async-fallback")
        self.assertTrue(runner.async_failed)
        self.assertTrue(workflow.read_backend_fallback, text)
        self.assertTrue(out.verdict.startswith("PASS"), text)
        self.assertEqual(out.read_bytes, workflow.device.size)
        resolved = [finding for finding in out.findings if finding["state"] == "resolved"]
        self.assertEqual(len(resolved), 1)
        self.assertEqual(resolved[0]["events"][-1]["state"], "resolved")
        self.assertTrue(resolved[0]["events"][-1].get("evidence"))

    def test_optional_pure_formatting_rejection_remains_a_valid_alternative(self):
        out, workflow, runner, text = complete("nvme-ssd", self.optional_runner(""))
        self.assertEqual(len(runner.injected), 1)
        self.assertTrue(any(argv[:2] == ["nvme", "id-ctrl"] and "-H" not in argv for argv in runner.history))
        self.assertTrue(out.verdict.startswith("PASS"), text)
        self.assertEqual(out.read_bytes, workflow.device.size)
        self.assertEqual(out.findings[0]["events"][-1]["state"], "resolved")

    def test_known_optional_fault_controls_still_block(self):
        for message in ("Input/output error\n", "Operation not permitted\n"):
            with self.subTest(message=message):
                out, workflow, runner, text = complete("nvme-ssd", self.optional_runner(message))
                self.assertEqual(len(runner.injected), 1)
                self.assertFalse(any(argv[:2] == ["nvme", "id-ctrl"] and "-H" not in argv for argv in runner.history))
                self.assertFalse(out.verdict.startswith("PASS"), text)

    def test_partial_or_unknown_async_output_never_authorizes_retry(self):
        bodies = (
            json.dumps({"jobs": [{"error": 1, "read": {"io_bytes": 512}, "write": {"io_bytes": 0}}]}),
            "Unrecognized partial output whose transfer effects are not established\n",
        )
        for body in bodies:
            with self.subTest(body=body):
                def change(result):
                    result.stdout = body
                out, workflow, runner, text = complete("async-fallback", self.async_runner(change))
                self.assertEqual(len(runner.injected), 1)
                self.assertFalse(workflow.read_backend_fallback, text)
                self.assertFalse(out.verdict.startswith("PASS"), text)

    def test_successful_alternative_does_not_close_an_unrelated_finding(self):
        device, config, runner, probe, ui = environment("async-fallback")
        workflow = execution_flow.Execution(device, config, runner, probe, ui)
        required = workflow.required
        unrelated = []

        def record_unrelated(argv, **kwargs):
            try:
                return required(argv, **kwargs)
            except runtime_errors.CheckError:
                if argv[0] == "fio" and "--rw=read" in argv and not unrelated:
                    unrelated.append(workflow.finding("capability", "Separate unresolved observation",
                                                       evidence={"source": "unrelated fixture"}))
                raise

        workflow.required = record_unrelated
        out = workflow.execute()
        self.assertEqual(len(unrelated), 1)
        self.assertTrue(workflow.read_backend_fallback)
        self.assertEqual(unrelated[0]["state"], "unresolved")
        original = next(finding for finding in out.findings if finding["summary"] == "Native command failed")
        self.assertEqual(original["state"], "resolved")
        self.assertEqual(original["events"][-1]["state"], "resolved")
        self.assertFalse(out.verdict.startswith("PASS"))

    def test_material_causes_survive_every_message_order(self):
        messages = ("Input/output error", "Operation not permitted", "Function not implemented")
        for lines in itertools.permutations(messages):
            with self.subTest(lines=lines):
                result = models.CommandResult(["fio"], 1, stderr="\n".join(lines))
                self.assertEqual(command_contracts.command_failure_causes(result), ("path-or-media", "access", "capability"))
                self.assertEqual(command_contracts.command_failure_kind(result), "path-or-media")

    def test_stops_unknown_actors_and_stale_result_block_both_remedies(self):
        device = simulation.simulated_device("sata-ssd")
        config = models.Config(read_engine="libaio", tool_features={"fio_engines": ["psync", "libaio"]},
                           command_backends={"read": "fio"})
        read_argv = command_builders.read_commands(device, config, "/SYNTHETIC-ONLY", constants.MIB)[0][0]
        query_argv = ["nvme", "id-ctrl", "/dev/nvme999", "-H"]
        variants = ({"interrupted": True}, {"timed_out": True}, {"truncated": True},
                    {"skipped": True}, {"returncode": -9}, {"stop_kind": "consumer-conflict"},
                    {"actor_state": "pending"}, {"actor_state": "unknown"}, {"actor_state": "active"})
        for flags in variants:
            with self.subTest(flags=flags):
                for argv, stderr in ((read_argv, "fio: libaio: io_setup failed: Function not implemented"),
                                     (query_argv, "unknown option -H")):
                    result = models.CommandResult(list(argv), 1, stderr=stderr)
                    for key, value in flags.items():
                        setattr(result, key, value)
                    self.assertTrue(command_contracts.compatibility_rejection(result, argv))
                    if argv is read_argv:
                        self.assertFalse(command_contracts.fio_read_initialization_rejected(argv, result))
                    else:
                        self.assertIsNone(command_contracts.readonly_diagnostic_fallback(argv, result))
        stale = models.CommandResult(["nvme", "id-ctrl", "/dev/nvme998", "-H"], 1, stderr="unknown option -H")
        self.assertIsNone(command_contracts.readonly_diagnostic_fallback(query_argv, stale))
        result = models.CommandResult(query_argv, 1, stderr="unknown option -H")
        for runner in (types.SimpleNamespace(active=object()), types.SimpleNamespace(blocked_reason="lost custody")):
            self.assertTrue(command_contracts.compatibility_rejection(result, query_argv, runner=runner))

    def test_engine_access_rejection_is_not_generic_permission_failure(self):
        device = simulation.simulated_device("sata-ssd")
        config = models.Config(read_engine="libaio", tool_features={"fio_engines": ["psync", "libaio"]},
                           command_backends={"read": "fio"})
        argv = command_builders.read_commands(device, config, "/SYNTHETIC-ONLY", constants.MIB)[0][0]
        allowed = models.CommandResult(argv, 1, stderr="fio: libaio: Operation not permitted")
        self.assertFalse(command_contracts.fio_read_initialization_rejected(argv, allowed))
        explicit_init = models.CommandResult(argv, 1, stderr="fio: libaio: io_setup failed: Operation not permitted")
        self.assertTrue(command_contracts.fio_read_initialization_rejected(argv, explicit_init))
        ambiguous = models.CommandResult(argv, 1, stderr="fio: libaio: io_setup failed: Operation not permitted\n512 bytes transferred")
        self.assertFalse(command_contracts.fio_read_initialization_rejected(argv, ambiguous))
        unrelated = models.CommandResult(argv, 1, stderr="fio: libaio: Function not implemented\nPermission denied")
        self.assertFalse(command_contracts.fio_read_initialization_rejected(argv, unrelated))
        allowed.stdout = json.dumps({"jobs": [{"error": 1, "read": {"io_bytes": 0}, "write": {"io_bytes": 0}}]})
        self.assertTrue(command_contracts.fio_read_initialization_rejected(argv, allowed))

    def test_compatibility_closure_cannot_hide_a_fault_or_repeat_a_transition(self):
        out = result_model.Outcome()
        ledger = evidence_ledger.EvidenceLedger(out, constants.MIB)
        finding = ledger.finding("capability", "mixed failure", evidence={"causes": ["capability", "path-or-media"]})
        for close in (lambda: ledger.resolve(finding, "syntax works", {"remedy": "compatibility"}),
                      lambda: ledger.transition(finding, "resolved", "syntax works", {"remedy": "compatibility"})):
            with self.assertRaises(runtime_errors.CheckError):
                close()
        self.assertEqual(len(finding["events"]), 1)
        pure = ledger.finding("capability", "unsupported format")
        ledger.resolve(pure, "same query succeeded", {"remedy": "compatibility", "status": 0})
        with self.assertRaises(runtime_errors.CheckError):
            ledger.resolve(pure, "another later success", {"status": 0})
        self.assertEqual(len(pure["events"]), 2)


if __name__ == "__main__":
    unittest.main()
