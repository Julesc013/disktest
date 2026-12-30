"""Synthetic guest only for mounted filesystems."""

import unittest


class TemporaryLayout(unittest.TestCase):
    def test_gpt_ext4_round_trip_and_removal(self):
        """B08. Verify GPT, child, ext4, full unmount, second mount, file and both metadata ranges.

        Corrupt one byte, skip creation and fail cleanup separately. Never use a foreign child.
        """
        self.skipTest("B08 pending implementation")
