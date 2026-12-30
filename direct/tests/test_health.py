"""Observations, missing data and attributable faults."""

import unittest


class HealthObservations(unittest.TestCase):
    def test_exhaust_applicable_probes(self):
        """B05. Retain partial native fields and offer Continue or Stop after relevant methods fail.

        Compare absent optional fields, missing critical counters, parser failure and real faults.
        """
        self.skipTest("B05 pending implementation")
