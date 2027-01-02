"""B06. A site exclusion is an order fact, not an inferred disk property."""
import unittest
from dataclasses import replace
from unittest.mock import patch

from disktest import policy
from disktest.model import Order
from .bench import Bench


class PolicyDecisions(unittest.TestCase):
    def test_scope_exceptions_to_revision(self):
        bench = Bench()
        bench.image = "example"
        disk = replace(bench.resolve("fictional"), model="Dell EMC")
        order = Order("QO123456", "Dell", "read", False)
        def evaluate(row):
            return policy.check_intake(disk, bench.use(disk), row)
        self.assertFalse(evaluate(order))
        for name in ("emc", "  3PAR ", "SUN"):
            self.assertTrue(evaluate(replace(order, brand=name)))
        with patch.object(policy, "RULES", (("QO123", "Dell",
                                            policy.Restriction("review", "site", True)),)):
            self.assertTrue(evaluate(order))
            self.assertFalse(evaluate(replace(order, exceptions=("review",))))
            self.assertFalse(evaluate(replace(order, reference="QO987654")))

    def test_default_layout_boundary_does_not_depend_on_media_or_mode(self):
        job = Bench()
        job.image = "fictional"
        for medium in ("SSD", "HDD"):
            for mode in ("read", "zero"):
                for delta in (-512, 0, 512):
                    disk = replace(job.resolve("fictional"), medium=medium,
                                   capacity_bytes=134217728+delta)
                    order = Order("Q", "Example", mode, False)
                    plan = policy.resolve_order(disk, job.use(disk), job.observe(disk, "initial"), order)
                    self.assertEqual(plan.layout, delta >= 0)
                    self.assertEqual(plan.order.mode, mode)
