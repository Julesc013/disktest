"""B02–B04 · A restriction must precede any preparation."""
import unittest

from .bench import Bench, CASES


class DeviceUse(unittest.TestCase):
    def test_protected_twin_of_each_transport(self):
        for case in CASES["transport_cases"]:
            with self.subTest(attachment=case[0]):
                job = Bench(case, system=True).run(["fictional"])
                self.assertEqual(job.phases, ["initial"])
                self.assertIn("Inspection only", job.text)
                self.assertNotIn("Start", job.text)
                self.assertEqual(job.preparations, 0)
                self.assertTrue(job.before == job.after)

    def test_actual_writer(self):
        job = Bench(conflict=True).run(["fictional"])
        self.assertIn("competing writer", job.text)
        self.assertEqual(job.preparations, 0)

    def test_mounted_data_and_consent(self):
        self.skipTest("B04 live topology pending implementation")
