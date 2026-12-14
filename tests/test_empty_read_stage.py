"""A failed prefix can leave independently useful work, never extra permission."""
from dataclasses import replace
import unittest
from unittest.mock import patch

from disktest import execution_flow, read_recovery
from support import read_faults
from support.workflow import environment

END = 2 * 1024**3


class EmptyPrefixTests(unittest.TestCase):
    def run_prefix(self, damage=None):
        class FirstExtentFails(read_faults.PersistentRead):
            def _run(self, argv, **kwargs):
                scope = read_faults.read_span(argv)
                if scope and scope[0] < END:
                    pos = scope[0] + min(512, scope[1] - 512)
                    with patch.object(read_faults, "LOCATION", pos):
                        return super()._run(argv, **kwargs)
                return super()._run(argv, **kwargs)

        flow = execution_flow.Execution(*environment("sata-ssd", FirstExtentFails))
        original = read_recovery.retain_read_gap
        checks = []

        def challenge(owner, item, route, start, length, accepted):
            self.assertIs(owner, flow)
            self.assertFalse(accepted)
            receipts = flow.recovery.dispatch_receipts
            key = next(key for key, row in receipts.items() if row.route_id == route.identifier)
            if damage == "lost":
                receipts.pop(key)
            elif damage == "duplicate":
                receipts[key] = replace(receipts[key], command_id=item.sources[1])
            elif damage == "reorder":
                receipts[key] = receipts.pop(key)
            elif damage:
                receipts[key] = replace(receipts[key], **damage)
            checks.append(True)
            return original(owner, item, route, start, length, accepted)

        with patch.object(read_recovery, "retain_read_gap", challenge), \
                patch("subprocess.Popen", side_effect=AssertionError("No real workers")):
            result = flow.execute()
        self.assertEqual(checks, [True])
        self.assertNotEqual(result.disposition, "pass")
        self.assertIn("read", result.required_missing)
        self.assertFalse(result.media_failed)
        self.assertIn("post", result.completed)
        self.assertTrue(flow.evidence.current_post())
        self.assertFalse(any(item.writes for item in flow.fault_budget.regions))
        return flow

    def test_only_the_final_sector_is_proved_when_all_earlier_attempts_fail(self):
        flow = self.run_prefix()
        self.assertEqual(flow.runner.read_attempts[-1], (END, 512))
        self.assertEqual(flow.evidence.stage_current_ranges("read", "read"), ((END, END + 512),))
        self.assertIn("long", flow.outcome.completed)

    def test_incomplete_or_foreign_receipts_cannot_release_another_request(self):
        for damage in ("lost", "duplicate", "reorder", {"argv": ("different",)},
                       {"reservation_id": "unregistered"}, {"simulated": False}, {"settled": False}, {"entered": False}, {"command_id": "other"},
                       {"invocation_id": "other"}, {"owner_id": "other"}, {"route_id": "other"}):
            with self.subTest(damage=damage):
                flow = self.run_prefix(damage)
                self.assertFalse(any(start == END for start, _ in flow.runner.read_attempts))
                self.assertFalse(flow.evidence.stage_current_ranges("read", "read"))
