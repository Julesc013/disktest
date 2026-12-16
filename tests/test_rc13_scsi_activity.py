"""A health dispute must not suppress an independently bound activity question."""
import struct
import unittest

from disktest import linux_discovery
from support.scsi_ssd import SelectiveScsiSsdFixture


class IndependentActivity(unittest.TestCase):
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
