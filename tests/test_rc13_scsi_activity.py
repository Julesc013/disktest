"""A health dispute must not suppress an independently bound activity question."""
import struct
import unittest

from disktest import linux_discovery
from support.scsi_ssd import SelectiveScsiSsdFixture
from support.scsi_smart import Queue
from support.scsi_statistics import capture, device, reply


class IndependentActivity(unittest.TestCase):
    def test_disputed_page_retains_its_cause_and_does_not_prove_idle(self):
        helper = SelectiveScsiSsdFixture()
        complete = bytearray.fromhex("10 00 01 90")
        for index in range(1, 21):
            complete += struct.pack(">HBB16x", index, 3, 16)
        complete[8:12] = struct.pack(">BBH", 32, 96, 46014)
        faults = {"incomplete or malformed": complete[:-1], "does not corroborate": complete[:10] + b"\x00\x01" + complete[12:]}
        for reason, bad_page in faults.items():
            with self.subTest(reason=reason):
                first, second = helper.sample(50), helper.sample(51)
                for sample in (first, second):
                    sample["scsi_self_test_0"]["code"]["value"] = 1
                page = bytearray(complete)
                queue = helper.queue([first, second], log=page)
                probe, target = linux_discovery.Probe(queue), helper.target()
                probe._enrich(target, False)
                self.assertIs(target.selftest_active, False)
                page[:] = bad_page
                result, issues = probe.smart(target)
                self.assertNotIn("_disktest_scsi_sense", result)
                self.assertTrue(any("non-medium errors increased" in issue for issue in issues), issues)
                self.assertTrue(any(reason in issue and "page 10h" in issue for issue in issues), issues)
                rejected = probe.last_smart_query["activity"][-1]
                self.assertIn("--page=0x10", rejected["source"])
                self.assertTrue(rejected["source_observation_id"])
                self.assertIsNone(rejected["running"])

    def test_failed_smart_binding_cannot_dispatch_a_new_activity_query(self):
        for changed in (False, True):
            with self.subTest(changed=changed):
                target = device()
                observation = capture("core")
                if changed:
                    observation["serial_number"] = "replacement fixture"
                queue = Queue([reply(observation)])
                probe = linux_discovery.Probe(queue)
                _, issues = probe.smart(target)
                sense = [argv for argv in queue.history if argv[0] == "sg_requests"]
                self.assertEqual(len(sense), 0 if changed else 1)
                if changed:
                    self.assertTrue(probe.last_smart_query["attempts"][0]["binding_error"])
                    self.assertTrue(any("binding" in value for value in issues), issues)
                    self.assertIsNone(probe.last_sense_result)
                    self.assertNotIn("activity_result", probe.last_smart_query)

    def test_counter_increase_preserves_warning_and_observes_current_activity(self):
        helper = SelectiveScsiSsdFixture()
        page = bytearray.fromhex("10 00 01 90")
        for index in range(1, 21):
            page += struct.pack(">HBB16x", index, 3, 16)
        page[8:12] = struct.pack(">BBH", 32, 96, 46014)
        for active in (False, True):
            with self.subTest(active=active):
                first, second = helper.sample(50), helper.sample(51)
                first["scsi_self_test_0"]["code"]["value"] = 1
                second["scsi_self_test_0"]["code"]["value"] = 1
                queue = helper.queue([first, second], log=page)
                probe, target = linux_discovery.Probe(queue), helper.target()
                probe._enrich(target, False)
                self.assertFalse(probe.last_smart_issues, probe.last_smart_issues)
                self.assertIs(target.selftest_active, False)
                if active:
                    page[8] = 47
                try:
                    _, issues = probe.smart(target)
                    self.assertTrue(any("non-medium errors increased" in issue for issue in issues), issues)
                    self.assertEqual(sum("--page=0x10" in entry for entry in queue.history), 2)
                    self.assertIs(probe.last_smart_query["activity_result"]["running"], active)
                    self.assertFalse(any("-t" in a or a[0] in ("dd", "parted") for a in queue.history))
                finally:
                    page[8] = 32
