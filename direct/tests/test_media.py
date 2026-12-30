"""Actual native transfers on disposable files with independent expected bytes."""

import unittest


class ByteEvidence(unittest.TestCase):
    def test_short_success_and_persistence(self):
        """B07. Preserve sentinels at both ends and handle a smaller aligned tail exactly.

        Short EOF with exit zero, failed flush and an unverified write leave coverage gaps.
        """
        self.skipTest("B07 pending implementation")
