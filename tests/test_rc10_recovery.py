"""Independent bounded-recovery oracles. Synthetic commands only."""
import json
import unittest

from disktest_core import models, simulation
from test_evidence_07 import session


LOCATION = 1536 * 1024 * 1024


def read_span(argv):
    """Independent fixture decoder for supported synthetic data commands."""
    fields = dict(a.lstrip("-").split("=", 1) for a in argv[1:] if "=" in a)
    if argv[0] == "dd" and fields.get("of") == "/dev/null":
        return int(fields.get("skip", 0)), int(fields["count"])
    if argv[0] == "fio" and fields.get("rw") == "read" and fields.get("verify") == "0":
        return int(fields["offset"]), int(fields["size"])
    return None


class ReadFaultRunner(simulation.SimRunner):
    """Fail one requested read while independent health stays clean."""
    persistent = False
    mixed = False
    short = False

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.read_attempts = []
        self.failures = 0

    def _run(self, argv, **kwargs):
        span = read_span(argv)
        if span is not None:
            self.read_attempts.append(span)
            start, length = span
            hits = start <= LOCATION < start + length
            if hits and (not self.failures or self.persistent):
                self.failures += 1
                self.history.append(list(argv))
                provenance = self.command_started(argv)
                self.dispatch_entered(argv, provenance.command_id)
                if self.short:
                    error = ""
                else:
                    error = ("dd: error reading synthetic: Input/output error\n" if argv[0] == "dd"
                             else "fio: io_u error on file synthetic: Input/output error: read offset=%d\n" % LOCATION)
                if self.mixed:
                    error += "transport error: connection reset\n"
                amount = LOCATION - start
                result = models.CommandResult(list(argv), 0 if self.short else 1, stderr=error)
                if argv[0] == "dd":
                    result.stderr += "%d bytes (synthetic) copied, 1 s\n" % amount
                else:
                    result.stdout = json.dumps({"jobs": [{"error": 0 if self.short else 5,
                        "read": {"io_bytes": amount}, "write": {"io_bytes": 0}}]})
                return self.command_finished(result, provenance)
        return super()._run(argv, **kwargs)


class PersistentRead(ReadFaultRunner):
    persistent = True


class MixedRead(ReadFaultRunner):
    mixed = True


class ShortRead(ReadFaultRunner):
    short = True


class RecoveryWorkflowTests(unittest.TestCase):
    def test_transient_hpe_full_read_reproves_extent_with_stability(self):
        out, runner, text, workflow = session("hpe-hdd", runner_class=ReadFaultRunner)
        self.assertEqual(out.disposition, "pass", text[-3000:])
        self.assertEqual(out.coverage["read"], [(0, workflow.device.size)])
        self.assertIn("read", out.completed)
        self.assertEqual(runner.failures, 1)
        self.assertGreaterEqual(sum(a <= LOCATION < a + n for a, n in runner.read_attempts), 4)
        self.assertFalse(any("if=/dev/zero" in a for a in runner.history))
        self.assertTrue(any(f["state"] == "resolved" and f["events"][-1].get("evidence", {}).get("remedy")
                            == "incident-read-recovery" for f in out.findings))

    def test_status_zero_short_read_has_no_credit_until_reproved(self):
        out, runner, text, workflow = session("hpe-hdd", runner_class=ShortRead)
        self.assertEqual(out.disposition, "pass", text[-3000:])
        self.assertEqual(out.coverage["read"], [(0, workflow.device.size)])
        self.assertGreaterEqual(len(runner.read_attempts), 4)

    def test_persistent_ambiguous_error_is_held_and_bounded(self):
        out, runner, _, workflow = session("hpe-hdd", runner_class=PersistentRead)
        self.assertNotEqual(out.disposition, "pass")
        self.assertIn("read", out.required_missing)
        self.assertFalse(out.media_failed)
        self.assertFalse(any("if=/dev/zero" in a for a in runner.history))
        self.assertLessEqual(len(runner.read_attempts), 65)
        self.assertLess(out.read_bytes, workflow.device.size)

    def test_stop_and_noninteractive_ask_do_not_launch_replacement(self):
        for mode in ("stop", "ask"):
            with self.subTest(mode=mode):
                out, runner, _, _ = session("hpe-hdd", runner_class=ReadFaultRunner, recovery=mode)
                self.assertNotEqual(out.disposition, "pass")
                self.assertIn("read", out.required_missing)
                self.assertEqual(len(runner.read_attempts), 1)

    def test_mixed_path_fault_never_becomes_clean_pass(self):
        out, runner, _, _ = session("hpe-hdd", runner_class=MixedRead)
        self.assertNotEqual(out.disposition, "pass")
        self.assertIn("read", out.required_missing)
        self.assertFalse(any("if=/dev/zero" in a for a in runner.history))

    def test_preserving_plan_never_acquires_write_permission(self):
        out, runner, _, _ = session("hpe-hdd", runner_class=ReadFaultRunner, preserve_data=True)
        self.assertFalse(any("if=/dev/zero" in a or a[0] == "fio" and "--rw=write" in a for a in runner.history))
        self.assertIn("read", out.completed)
        self.assertNotEqual(out.disposition, "pass")
