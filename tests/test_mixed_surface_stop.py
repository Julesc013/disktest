"""G4. A deadline or signal must preserve a simultaneous integrity failure."""
import json
import unittest
from unittest.mock import patch

from disktest import simulation, surface_recovery
from support.workflow import session


class MixedSurfaceStop(unittest.TestCase):
    def test_native_stop_never_erases_fio_verification_evidence(self):
        bad = json.dumps({"jobs": [{"error": 84, "read": {"io_bytes": 512}, "write": {"io_bytes": 0}}]})
        cases = (("", ""), ("", "fio: verify failed: unexpected pattern at offset 0"),
                 (bad, ""), ('{"jobs": [', ""), ("", "crc32c: verify failed at file offset 0"),
                 ("", "Input/output error"))
        for mode in ("sample", "compare"):
            for deadline in (True, False):
                for stdout, stderr in cases:
                    with self.subTest(mode=mode, timeout=deadline, diagnostic=stdout or stderr):
                        class Fault(simulation.SimRunner):
                            failed = None

                            def command_finished(self, result, provenance):
                                native = surface_recovery.checked_extent(result.argv, self.device.logical)
                                if native and native.mode == mode and self.failed is None:
                                    self.failed = list(result.argv)
                                    result.returncode = -9
                                    result.interrupted = result.timed_out = deadline
                                    result.stop_kind = "timeout" if deadline else ""
                                    result.stdout, result.stderr = stdout, stderr
                                return super().command_finished(result, provenance)

                        with patch("subprocess.Popen", side_effect=AssertionError("Synthetic only")):
                            out, runner, _, flow = session("sas-hdd", runner_class=Fault, surface_action="write-compare")
                        self.assertIsNotNone(runner.failed)
                        self.assertFalse(out.internal_errors)
                        self.assertTrue(flow.evidence.current_post())
                        if stdout or stderr:
                            self.assertEqual(runner.history.count(runner.failed), 1)
                            self.assertNotIn(out.disposition, ("pass", "pass-fast"))
                            self.assertTrue(flow.open_findings())
                        else:
                            self.assertEqual(out.disposition, "pass")
                            self.assertEqual(out.assessment.pass_category, "recovered")

    def test_status_zero_and_full_counts_cannot_clear_simultaneous_io_error(self):
        for mode, detail in (("sample", "crc32c: verify failed at file offset 0"),
                             ("compare", "fio: verify failed: unexpected pattern at offset 0"),
                             ("read", "dd: error reading '/dev/sdz': No data available"),
                             ("zero", "dd: error writing '/dev/sdz': Input/output error")):
            with self.subTest(mode=mode):
                class Contradiction(simulation.SimRunner):
                    applied = False

                    def command_finished(self, result, provenance):
                        native = surface_recovery.checked_extent(result.argv, self.device.logical)
                        if native and native.mode == mode and not self.applied:
                            self.applied = True
                            result.stderr = detail + "\n" + result.stderr
                        return super().command_finished(result, provenance)

                with patch("subprocess.Popen", side_effect=AssertionError("Simulation only")):
                    out, runner, _, flow = session("sas-hdd", runner_class=Contradiction,
                        surface_action="read" if mode == "read" else "write-compare")
                self.assertTrue(runner.applied)
                self.assertNotIn(out.disposition, ("pass", "pass-fast"))
                self.assertNotIn("front" if mode == "sample" else mode, out.completed)
                self.assertTrue(flow.evidence.current_post())
                self.assertFalse(out.internal_errors)

    def test_autonomous_deadline_does_not_imply_operator_quit(self):
        from disktest import result_model
        for action in ("short", "long", "zero"):
            with self.subTest(action=action):
                class Late(simulation.SimRunner):
                    hit = None

                    def command_finished(self, result, provenance):
                        argv = result.argv
                        if self.hit is None and (argv[:3] == ["smartctl", "-t", action]
                                or action == "zero" and "if=/dev/zero" in argv):
                            self.hit = list(argv)
                            result.interrupted = result.timed_out = True
                            result.stop_kind = "timeout"
                            result.returncode = -9
                            result.stdout = result.stderr = ""
                        return super().command_finished(result, provenance)

                out, runner, _, _ = session("sas-hdd", runner_class=Late, recovery="stop",
                                             surface_action="smart-long" if action == "long" else "write")
                self.assertEqual(runner.history.count(runner.hit), 1)
                self.assertEqual(bool(runner.firmware_actor), action != "zero")
                self.assertNotIn(result_model.outcome_exit(out), (0, 5, 130))
                self.assertFalse(out.internal_errors)
