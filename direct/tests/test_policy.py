"""Eligibility, exceptions and approval."""

import unittest


class PolicyDecisions(unittest.TestCase):
    def test_scope_exceptions_to_revision(self):
        """B06. Distinguish order brand from manufacturer and apply only explicitly allowed exceptions.

        Edit the order or swap devices. Prior answers and approvals must no longer apply.
        """
        self.skipTest("B06 pending implementation")
