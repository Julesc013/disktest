"""Workshop-scale synthetic ENODATA checkpoint arithmetic, no native device I/O."""
import unittest
import json

from disktest import command_builders, command_contracts, models, simulation, surface_recovery
from support.workflow import session
from support.read_faults import read_span


GIB = 1024**3
MIB = 1024**2
EXTENT = 16 * GIB
PREFIX = 13 * EXTENT
PARTIAL_COUNT = 92 * MIB


def make_fault_runner(capacity, logical, *, wrong_endpoint=False):
    class FieldExtentFault(simulation.SimRunner):
        def __init__(self, scenario, ui):
            super().__init__(scenario, ui)
            self.device.size = capacity
            self.device.logical = logical
            self.device.physical = 4096
            self.device.block_geometry.update(size=capacity, logical=logical, physical=4096, alignment_offset=0)
            self.read_attempts = []
            self.failed = None

        def _run(self, argv, **kwargs):
            span = read_span(argv)
            if span is not None:
                self.read_attempts.append(span)
                if span == (PREFIX, EXTENT) and self.failed is None:
                    # A partial count inside the fourteenth command, not
                    # accepted evidence. No captured real serial or device.
                    provenance = self.command_started(argv)
                    self.dispatch_entered(argv, provenance.command_id)
                    self.history.append(list(argv))
                    if argv[0] != "dd":
                        raise AssertionError("Expected the independently selected native dd shape")
                    endpoint = "/dev/OTHER-SYNTHETIC" if wrong_endpoint else next(x[3:] for x in argv if x.startswith("if="))
                    result = models.CommandResult(list(argv), 1, stderr=(
                        "dd: error reading '%s': No data available\n%d bytes copied, 1 s\n" % (endpoint, PARTIAL_COUNT)))
                    self.failed = self.command_finished(result, provenance)
                    return self.failed
            return super()._run(argv, **kwargs)
    return FieldExtentFault


class FieldExtentTests(unittest.TestCase):
    def test_historical_geometries_separate_preserved_read_proof_from_drive_acceptance(self):
        from support.read_faults import MixedRead, PersistentRead, ReadFaultRunner, ShortRead
        # Distinct protocol/media/logical/physical tuples in issue 12's derived
        # observations. Zero represents absent physical geometry. No real ID,
        # native target, capacity, health verdict or approval is imported.
        shapes = (
            ("sata-hdd", 512, (512, 4096)),
            ("sata-ssd", 512, (512, 4096, 8192)),
            ("nvme-ssd", 512, (0, 512)),
            ("sas-hdd", 512, (0, 4096)),
            ("hpe-ssd", 512, (4096,)),
            ("sas-hdd", 520, (4160,)),
            ("sas-hdd", 528, (0,)),
            ("sas-hdd", 4096, (0, 4096)),
        )
        for scenario, logical, physical_sizes in shapes:
            for physical in physical_sizes:
                for factory in (ReadFaultRunner, ShortRead, PersistentRead, MixedRead):
                    with self.subTest(scenario=scenario, logical=logical, physical=physical, fault=factory.__name__):
                        class HistoricalShape(factory):
                            def __init__(self, *args):
                                super().__init__(*args)
                                dev = self.device
                                dev.logical, dev.physical = logical, physical
                                dev.size = (2 * GIB // logical + 1) * logical
                                dev.block_geometry.update(logical=logical, physical=physical, size=dev.size)

                        out, runner, _, engine = session(scenario, runner_class=HistoricalShape, preserve_data=True)
                        self.assertFalse(out.media_failed)
                        self.assertFalse(out.mutation_attempted)
                        current = engine.evidence.stage_current_ranges("read", "read")
                        if logical in (520, 528):
                            self.assertEqual(out.disposition, "stop-diagnostics")
                            self.assertFalse(runner.read_attempts)
                            self.assertFalse(current)
                            continue
                        self.assertGreater(runner.failures, 0)
                        expected = {MixedRead: "error-connection", PersistentRead: "error-incomplete",
                                    ReadFaultRunner: "blocked-requirements", ShortRead: "blocked-requirements"}
                        self.assertEqual(out.disposition, expected[factory])
                        if factory in (ReadFaultRunner, ShortRead):
                            self.assertIn("read", out.completed)
                            self.assertEqual(current, ((0, engine.device.size),))
                        else:
                            self.assertNotIn("read", out.completed)
                            self.assertLess(sum(hi - lo for lo, hi in current), engine.device.size)

    def test_fourteenth_enodata_partial_does_not_credit_attempted_bytes_or_samples(self):
        # Actual reported capacity shape, but stop at the failure; no 14 TB data
        # transfer. The first thirteen completed checkpoints equal 208 GiB.
        capacity = (14 * 10**12 // 512) * 512
        out, runner, text, workflow = session("hpe-hdd", runner_class=make_fault_runner(capacity, 512), recovery="stop")
        self.assertIsNotNone(runner.failed, text[-1500:])
        self.assertEqual(runner.read_attempts, [(i*EXTENT, EXTENT) for i in range(14)])
        self.assertEqual(list(workflow.evidence.stage_current_ranges("read", "read")), [(0, PREFIX)])
        self.assertNotEqual(out.disposition, "pass")
        self.assertIn("read", out.required_missing)
        self.assertIn("path-or-media", command_contracts.command_failure_causes(runner.failed))
        self.assertFalse(any(a and a[0] == "dd" and "if=/dev/zero" in a for a in runner.history))
        self.assertFalse(out.media_failed, "ENODATA alone cannot establish physical media failure")

    def test_fourteenth_extent_transient_recovery_proves_exact_remainder_on_512_and_4kn(self):
        for logical in (512, 4096):
            with self.subTest(logical=logical):
                # Retain the exact historical offset and count, but shorten the
                # later virtual capacity for a fast independent test of tail.
                capacity = 14 * EXTENT + logical
                out, runner, text, workflow = session("hpe-hdd", runner_class=make_fault_runner(capacity, logical))
                self.assertIsNotNone(runner.failed)
                self.assertEqual(runner.read_attempts[:14], [(i*EXTENT, EXTENT) for i in range(14)])
                self.assertEqual(out.disposition, "pass", text[-2200:])
                self.assertEqual(list(workflow.evidence.stage_current_ranges("read", "read")), [(0, capacity)])
                self.assertEqual(runner.read_attempts[-1], (14*EXTENT, logical))
                self.assertTrue(any(f["state"] == "resolved" for f in out.findings))
                self.assertFalse(any(a and a[0] == "dd" and "if=/dev/zero" in a for a in runner.history))

    def test_foreign_endpoint_enodata_retains_same_prefix_but_does_not_borrow_read_recovery(self):
        capacity = 14 * EXTENT + 512
        out, runner, text, workflow = session("hpe-hdd", runner_class=make_fault_runner(capacity, 512, wrong_endpoint=True))
        self.assertIsNotNone(runner.failed)
        self.assertEqual(list(workflow.evidence.stage_current_ranges("read", "read")), [(0, PREFIX)])
        self.assertNotEqual(out.disposition, "pass")
        self.assertNotIn("path-or-media", command_contracts.command_failure_causes(runner.failed))
        self.assertEqual(runner.read_attempts, [(i*EXTENT, EXTENT) for i in range(14)])

    def test_nonzero_dd_admission_requires_exact_owned_diagnostic_and_no_mixed_cause(self):
        endpoint = "/dev/SYNTHETIC-OWNER"
        argv = command_builders.read_command(endpoint, 4096)
        for error in ("Input/output error", "No data available"):
            exact = "dd: error reading '%s': %s\n0 bytes copied\n" % (endpoint, error)
            with self.subTest(error=error):
                result = models.CommandResult(argv, 1, stderr=exact, actor_state="terminated")
                self.assertTrue(surface_recovery.incident_read_eligible(result, 512))
                for changed in (exact.replace(endpoint, "/dev/OTHER-SYNTHETIC"),
                                exact+"dd: unrelated diagnostic\n", exact+"transport error: connection reset\n"):
                    rejected = models.CommandResult(argv, 1, stderr=changed, actor_state="terminated")
                    self.assertFalse(surface_recovery.incident_read_eligible(rejected, 512))

    def test_fio_admission_needs_structured_terminal_errno_not_unbound_text(self):
        device = models.Device("/dev/SYNTHETIC-OWNER", size=8192, logical=512)
        argv = command_builders.fio_commands(device, device.path, 0, 4096, "read")[0][0]
        for error in (5, 61):
            good = {"jobs": [{"jobname": "disktest", "error": error, "read": {"io_bytes": 0}, "write": {"io_bytes": 0}}]}
            result = models.CommandResult(argv, 1, stdout=json.dumps(good), actor_state="terminated")
            self.assertTrue(surface_recovery.incident_read_eligible(result,512))
        unbound = models.CommandResult(argv, 1, stderr="fio: io_u error on file synthetic: Input/output error: read offset=0", actor_state="terminated")
        self.assertFalse(surface_recovery.incident_read_eligible(unbound,512))
