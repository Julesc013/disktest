"""One program from local distributions."""

import unittest


class OfflinePackage(unittest.TestCase):
    def test_disconnected_clean_guest(self):
        """B14. Compare actual isolated source and PYZ from normal launch through assessment.

        Block network access and prior installations. Detect any hidden external dependency.
        """
        self.skipTest("B14 pending implementation")
