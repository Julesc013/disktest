"""B01 · Witness a real transfer through the ordinary entry point."""
import unittest

from .bench import Bench, CASES, LENGTH


class DirectJourney(unittest.TestCase):
    def test_one_reference_retains_intent(self):
        from disktest.cli import read_target
        request = read_target(["--inspect", "--device", "fictional"])
        self.assertTrue(request.inspect_only)
        self.assertEqual(request.reference, "fictional")

    def test_typed_target_to_closed_order(self):
        for name, *rest in CASES["transport_cases"]:
            with self.subTest(attachment=name):
                job = Bench((name, *rest)).run(["fictional"])
                self.assertEqual(job.selections, ["fictional"], job.code)
                self.assertEqual(job.preparations, 1, job.text)
                self.assertEqual(job.phases[0], "initial")
                self.assertEqual(job.phases[-1], "final")
                self.assertEqual(job.code, 0, job.text)
                self.assertIn("PASS", job.text)
                self.assertIn("dd ", job.text)
                self.assertIn(f"{LENGTH:,}", job.text)
                self.assertEqual(len(job.logs), 1)
                self.assertIn("PASS", job.logs[0])
                self.assertEqual(len(job.debug), 1)
                self.assertEqual(len(job.after), LENGTH)
                if rest[-1] == "SSD":
                    self.assertNotEqual(job.before, job.after)
                    self.assertIn(b"X" * 65536, job.after)
                else:
                    self.assertTrue(job.after == bytes(LENGTH), "Nonzero sector or incorrect tail")

    def test_inspect_and_decline_never_prepare(self):
        for args, answers in [(["--inspect"], "fictional\n"), (["--inspect", "/dev/fictional"], ""),
                              (["--device", "fictional"], "QA123456\nExample\nn\n\n")]:
            submitted = Bench().run(args, answers)
            self.assertEqual(len(submitted.selections), 1)
            self.assertEqual(submitted.preparations, 0)
            self.assertTrue(submitted.before == submitted.after)
            self.assertNotIn("PASS", submitted.text)
            self.assertIn("DEMO-42", submitted.text)
