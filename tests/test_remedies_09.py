"""Corrected recovery contracts, using synthetic devices and forbidden native I/O.

These tests intentionally fail in 0.8.5. Their first commit records the red
checkpoint; subsequent fixes must preserve both the faults and positive controls.
"""
import json
import unittest
from unittest import mock

from test_foundation import dc
from test_qualification_083 import complete, environment


class RemedyRegressionTests(unittest.TestCase):
    def setUp(self):
        patch = mock.patch.object(dc.subprocess, "Popen",
                                  side_effect=AssertionError("Native I/O forbidden in remedy fixtures"))
        patch.start()
        self.addCleanup(patch.stop)

    @staticmethod
    def async_runner(transform):
        class Injected(dc.SimRunner):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                self.injected = []

            def run(self, argv, **kwargs):
                result = super().run(argv, **kwargs)
                if (argv[0] == "fio" and "--rw=read" in argv and
                        result.returncode and "io_setup" in result.stderr):
                    transform(result)
                    self.injected.append(result)
                return result
        return Injected

    @staticmethod
    def optional_runner(extra):
        class Injected(dc.SimRunner):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                self.injected = []
                self.failure_index = None

            def run(self, argv, **kwargs):
                result = super().run(argv, **kwargs)
                if argv[:2] == ["nvme", "id-ctrl"] and "-H" in argv and not self.injected:
                    result.returncode, result.stdout = 1, ""
                    result.stderr = "id-ctrl: unknown option -H\n" + extra
                    self.injected.append(result)
                    self.failure_index = len(self.history) - 1
                return result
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
                self.assertEqual(dc.command_failure_kind(runner.injected[0]), "path-or-media")
                later = runner.history[runner.failure_index + 1:]
                self.assertFalse(any(argv[:2] == ["nvme", "id-ctrl"] and "-H" not in argv for argv in later), text)
                self.assertFalse(any(dc.command_effect(argv) in ("metadata", "payload-write", "deallocate")
                                     for argv in later), text)
                self.assertFalse(out.verdict.startswith("PASS"), text)
                self.assertTrue(any(finding["category"] == "path-or-media" and
                                    finding["state"] not in dc.EvidenceLedger.CLOSED_STATES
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
        workflow = dc.Execution(device, config, runner, probe, ui)
        required = workflow.required
        unrelated = []

        def record_unrelated(argv, **kwargs):
            try:
                return required(argv, **kwargs)
            except dc.CheckError:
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


if __name__ == "__main__":
    unittest.main()
