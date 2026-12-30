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

    def test_no_health_offers_stop_before_approval(self):
        from dataclasses import replace
        for choice, prepared in (("", 0), ("y", 1)):
            job = Bench()
            source = job.observe
            job.observe = lambda *args: replace(source(*args), fields={}, gaps=("status",))
            job.run(["fictional"], f"QA123456\nExample\ny\n{choice}\ny\n")
            self.assertEqual(job.preparations, prepared)
            self.assertEqual(job.text.count("Continue without usable health"), 1)
            if prepared:
                self.assertIn("Warning", job.text)
                self.assertIn("PASS", job.text)
            else:
                self.assertNotIn("Start [y/N]", job.text)
                self.assertTrue(job.before == job.after)

    def test_missing_reference_and_bad_inputs(self):
        for args in (["nonexistent"], [""], ["bad", "--device", "second"]):
            job = Bench().run(args)
            self.assertEqual(job.preparations, 0)
            self.assertNotIn("PASS", job.text)
            self.assertTrue(job.before == job.after)

    def test_stale_use_or_conflicting_health_prevents_test(self):
        from dataclasses import replace
        job = Bench()
        source = job.observe
        job.observe = lambda *args: replace(source(*args), fields={}, gaps=("health identity mismatch",))
        job.run(["fictional"])
        self.assertEqual(job.preparations, 0)
        self.assertNotIn("PASS", job.text)

    def test_target_log_directory_not_created_even_on_refusal(self):
        from unittest.mock import patch
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from dataclasses import replace
        from disktest import device, cli
        from contextlib import redirect_stdout
        import io
        with TemporaryDirectory() as tmp:
            wrong = Path(tmp) / "evidence-on-target"
            bench = Bench()
            bench.image = Path(tmp)
            disk = bench.resolve("fictional")
            ident = device.pair(Path(tmp).stat().st_dev)
            use = replace(bench.use(disk), backing_ids=frozenset([ident]))
            text = io.StringIO()
            with patch.object(device, "resolve", return_value=disk), \
                    patch.object(device, "inspect_use", return_value=use), \
                    patch("disktest.health.observe", side_effect=bench.observe), \
                    patch("sys.stdin", io.StringIO("")), redirect_stdout(text):
                status = cli.main(["--log-dir", str(wrong), "fictional"])
            self.assertFalse(wrong.exists())
            self.assertEqual(status, 2)
            self.assertIn("outside", text.getvalue())
            self.assertNotIn("Start [y/N]", text.getvalue())

    def test_missing_transfer_utility_precedes_start(self):
        from unittest.mock import patch
        with patch("shutil.which", return_value=None):
            job = Bench().run(["fictional"])
        self.assertEqual(job.preparations, 0)
        self.assertIn("dd", job.text)
        self.assertNotIn("Start [y/N]", job.text)
        self.assertTrue(job.before == job.after)
