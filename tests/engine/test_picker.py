"""Later table. Direct selection has no dependency on this view."""

import unittest


class FuturePicker(unittest.TestCase):
    def test_topology_visibility_and_choices(self):
        """B15. Compare the independent menu fixture, two HBAs, empty bays and an ambiguous expander.

        H must preserve numbers. A stale bay map never grants permission or retargets a job.
        """
        self.skipTest("B15 pending future menu")
