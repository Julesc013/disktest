"""B02–06. One approval names the actual unit, usable tools and live mount set."""
from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from disktest import device, policy
from disktest.model import Completion, Order, Unsafe
from disktest.output import Output
from .bench import Bench


class BeforeStart(unittest.TestCase):
    def test_inspect_reports_dependencies_and_geometry_without_an_order(self):
        for missing in (False, True):
            with patch("shutil.which", return_value=None if missing else "/example/dd"):
                job = Bench().run(["--inspect", "fictional"], "")
            self.assertIn("Required tools missing" if missing else "Required tools found", job.text)
            self.assertNotIn("Quality Order", job.text)
            self.assertNotIn("Start [y/N]", job.text)
            self.assertTrue(job.after == job.before)
        job = Bench()
        resolve = job.resolve
        job.resolve = lambda ref: replace(resolve(ref), logical_bytes=520)
        job.run(["fictional"], "")
        self.assertIn("unsupported logical sector geometry", job.text)
        self.assertNotIn("Quality Order", job.text)

    def test_health_cannot_make_an_unusable_linux_capacity_writable(self):
        # W14-03 / B04. A controller can identify media Linux cannot address.
        for size, sector, expected in ((0, 512, "insufficient room"),
                                       (520 * 4096, 520, "unsupported logical sector geometry"),
                                       (512 * 4096, 512, "Quality Order")):
            with self.subTest(size=size, sector=sector):
                job = Bench()
                resolve = job.resolve
                job.resolve = lambda ref: replace(resolve(ref), capacity_bytes=size, logical_bytes=sector)
                job.run(["fictional"], "")
                self.assertEqual(job.phases, ["initial"])
                self.assertIn(expected, job.text)
                if expected != "Quality Order":
                    self.assertNotIn("Quality Order", job.text)
                self.assertEqual(job.preparations, 0)
                self.assertTrue(job.before == job.after)

    def test_unseen_review_or_unavailable_requested_export_cannot_start(self):
        for when in ("review", "export", "neither"):
            job = Bench()
            original = Output.enable_log

            def enable(output, enabled):
                original(output, enabled)
                if when == "review":
                    output.delivery_failed = True
                if when == "export":
                    output.export_error(OSError("disk full"))

            with patch.object(Output, "enable_log", enable):
                job.run(["fictional"])
            if when == "neither":
                self.assertEqual(job.preparations, 1)
            else:
                self.assertEqual(job.preparations, 0, when)
                self.assertTrue(job.after == job.before)
                self.assertIn("approval", job.text)
                self.assertEqual(job.code, 2)

    def test_approval_identifies_unit_even_when_udev_only_knows_bridge(self):
        job = Bench()
        resolve, observe = job.resolve, job.observe
        job.resolve = lambda ref: replace(resolve(ref), serial=None, transport="usb")
        job.observe = lambda *args: replace(observe(*args), unit_serial="UNIT-A")
        job.run(["fictional"], "QA123456\nExample\ny\nn\n")
        self.assertIn("UNIT-A", job.text.split("Review and Start")[-1])
        self.assertTrue(job.after == job.before)

    def test_smart_unit_reconfirmed_under_claim_before_releasing_mounts(self):
        with TemporaryDirectory() as tmp:
            job = Bench()
            job.image = Path(tmp, "fictional")
            job.image.touch()
            disk = replace(job.resolve("fictional"), serial=None, transport="usb")
            baseline = replace(job.observe(disk, "initial"), unit_serial="UNIT-A")
            plan = policy.resolve_order(disk, job.use(disk), baseline, Order("Q", "Brand", "read", False))
            for serial in ("UNIT-B", None, "UNIT-A"):
                commands = Mock()
                commands.log.root = Path(tmp)
                data = json.dumps({"serial_number": serial})
                commands.run.return_value = Completion(("smartctl",), 0, data, "")
                with (patch("os.geteuid", return_value=0),
                      patch.object(device, "same_target", return_value=True),
                      patch.object(device, "check_writers"),
                      patch.object(device, "inspect_use", return_value=plan.use),
                      patch.object(device, "acquire_raw") as acquire,
                      patch.object(device, "release_mounts") as release):
                    if serial == "UNIT-A":
                        with device.prepare(plan, commands):
                            self.assertEqual(release.call_count, 1)
                            self.assertEqual(acquire.call_count, 1)
                    else:
                        with self.assertRaisesRegex(Unsafe, "unit serial"):
                            with device.prepare(plan, commands):
                                self.fail("Unconfirmed bridge reached the order")
                        release.assert_not_called()
                        acquire.assert_not_called()

    def test_inspection_reports_a_writer_without_preparing_or_unmounting(self):
        with (patch("disktest.device.os.geteuid", return_value=0),
              patch("disktest.device.check_writers", side_effect=Unsafe("Competing writer on target")) as check):
            job = Bench().run(["--inspect", "fictional"], "")
            check.assert_called_once_with(frozenset({(42, 1)}))
        self.assertIn("Competing writer on target", job.text)
        self.assertIn("Inspection only", job.text)
        self.assertEqual(job.preparations, 0)
        self.assertTrue(job.before == job.after)

    def test_serial_mismatch_and_missing_units_stay_distinct(self):
        from disktest.health import confirm_unit
        job = Bench()
        job.image = Path("fictional")
        disk = job.resolve("fictional")
        initial = replace(job.observe(disk, "initial"), unit_serial=disk.serial)
        plan = policy.resolve_order(disk, job.use(disk), initial, Order("Q", "B", "zero", False))
        cmd = Mock()
        cmd.run.return_value = Completion(("smartctl",), 0, '{"serial_number":"different"}', "")
        with self.assertRaisesRegex(Unsafe, "changed"):
            confirm_unit(plan, cmd)
        cmd.run.return_value = Completion(("smartctl",), 2, "{}", "")
        with self.assertRaisesRegex(Unsafe, "re-read"):
            confirm_unit(plan, cmd)

    def test_recheck_identifies_the_use_that_changed(self):
        bench = Bench()
        bench.image = Path("fictional")
        disk = bench.resolve("fictional")
        use = bench.use(disk)
        for changed, why in ((replace(use, conflicts=("duplicate path",)), "duplicate path"),
                             (replace(use, swap_ids=use.backing_ids), "swap"),
                             (replace(use, holders=use.backing_ids), "mapped"),
                             (replace(use, system_ids=use.backing_ids), "system")):
            with patch.object(device, "inspect_use", return_value=changed):
                with self.assertRaisesRegex(Unsafe, why):
                    device.require_same_use(disk, use, ())
                with (patch.object(device, "same_target", return_value=True),
                      patch.object(device, "check_writers") as writers):
                    with self.assertRaisesRegex(Unsafe, why):
                        device.recheck(Mock(device=disk, backing_ids=use.backing_ids))
                    writers.assert_called_once_with(use.backing_ids)
