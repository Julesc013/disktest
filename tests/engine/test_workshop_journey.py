"""B01–05 and B11. Cross recorded observation shapes with independent use changes."""
import json
import os
from pathlib import Path
import stat
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from disktest import device, health
from disktest.command import Commands
from .bench import Bench, LENGTH
from .test_health import response
from .test_population import populate
from .test_workshop_health import ata, scsi


def journey(root, count, case, mounted=False, protected=False, fault=False):
    """One declared target. The last unrelated node disappears before resolution."""
    info, proc = populate(root, count, protected)
    mountinfo = proc / "self/mountinfo"
    if mounted and count:
        with mountinfo.open("a") as output:
            output.write("70 1 42:1 / /media/Archive rw - ext4 example rw\n")
    job = Bench(case, system=protected)
    job.use = device.inspect_use
    native_run, observe = Commands.run, health.observe
    observed = []

    def helper(cmd, argv, **kwargs):
        if argv[0] != "smartctl":
            return native_run(cmd, argv, **kwargs)
        # Return only fictional smartctl values. dd still runs on the disposable file.
        observed.append(argv)
        changed = fault and len(observed) > 1
        if case[2] == "sas":
            value = scsi(verify=int(changed))
        else:
            value = ata(100 if changed else 3)
        return response(value, code=4 if case[2] == "sata" else 0)

    def read(disk, phase, epoch, commands):
        job.phases.append(phase)
        return observe(disk, phase, epoch, commands)

    def local(name):
        path = Path(name)
        if path.parts[1:2] in (("sys",), ("run",)):
            return root / path.relative_to("/")
        return path

    # procfs presents a zero stat length even when a read returns the complete mount table.
    original = Path.stat

    def status(path, *args, **kwargs):
        if path == mountinfo:
            return SimpleNamespace(st_size=0)
        return original(path, *args, **kwargs)

    job.observe = read
    with (patch.object(device, "SYS", info), patch.object(device, "PROC", proc),
          patch.object(device, "Path", local), patch.object(Path, "stat", status),
          patch.object(Commands, "run", helper)):
        job.run(["--device", "fictional"])
    return job, observed


class FieldPatterns(unittest.TestCase):
    def test_firmware_and_use_are_independent_of_peer_population(self):
        for count in (0, 1, 8, 11, 16, 24):
            for case in (("disk", "sas-hba", "sas", "HDD"),
                         ("ssd", "sas-hba", "sas", "SSD"),
                         ("ssd", "sas-hba", "sata", "SSD")):
                with self.subTest(count=count, case=case), TemporaryDirectory() as directory:
                    job, calls = journey(Path(directory), count, case, mounted=count in (1, 11, 24))
                    self.assertEqual(job.selections, ["fictional"])
                    if count == 0:
                        self.assertEqual(job.code, 2)
                        self.assertFalse(calls)
                        self.assertTrue(job.after == job.before)
                        continue
                    self.assertEqual(job.code, 0, job.text)
                    self.assertEqual(job.phases, ["initial", "final"])
                    if case[2:] == ("sas", "SSD"):
                        self.assertEqual(len(calls), 4)
                        self.assertIn("ssd", calls[1])
                        self.assertIn("ssd", calls[3])
                    else:
                        self.assertEqual(len(calls), 2)
                    self.assertIn("dd ", job.text)
                    self.assertIn("Order        Complete", job.text)
                    self.assertEqual("/media/Archive" in job.text, count in (1, 11, 24))
                    self.assertEqual(job.logs[0], job.text)
                    if case[3] == "HDD":
                        self.assertTrue(job.after == bytes(LENGTH))
                    elif case[2] == "sas":
                        self.assertIn("missing critical values: percentage_used", job.text)
                    else:
                        self.assertIn("percentage used", job.text)
                        self.assertNotIn("missing critical values", job.text)

    def test_positive_and_protected_controls_around_a_failing_drive(self):
        case = ("disk", "sas-hba", "sas", "HDD")
        for system, fault, code in ((True, False, 0), (False, True, 1), (False, False, 0)):
            with TemporaryDirectory() as directory:
                job, calls = journey(Path(directory), 11, case, protected=system, fault=fault)
                self.assertEqual(job.code, code, job.text)
                if system:
                    self.assertEqual(len(calls), 1)
                    self.assertNotIn("Quality Order", job.text)
                    self.assertTrue(job.after == job.before)
                else:
                    rows = [json.loads(row) for row in job.debug[0].splitlines()]
                    outcome, = [row for row in rows if row["kind"] == "order-outcome"]
                    self.assertEqual(outcome["grade"], "FAIL" if fault else "PASS")
                    self.assertEqual(outcome["long_confirmed"], [0, LENGTH])
                    self.assertTrue(outcome["complete"])
                    self.assertEqual("verify_uncorrected increased" in job.text, fault)

    def test_retired_fd_and_a_live_writable_fd_are_distinct(self):
        from disktest.model import Unsafe
        with TemporaryDirectory() as directory:
            proc = Path(directory)
            entry = proc / "9876543/fd/3"
            info = proc / "9876543/fdinfo/3"
            entry.parent.mkdir(parents=True)
            info.parent.mkdir()
            entry.touch()
            status = SimpleNamespace(st_mode=stat.S_IFBLK, st_rdev=os.makedev(42, 1))
            with patch.object(device, "PROC", proc):
                for error in (FileNotFoundError(), ProcessLookupError()):
                    with patch.object(os, "readlink", side_effect=error):
                        device.check_writers({(42, 1)})
                with patch.object(os, "readlink", return_value="/dev/fictional"):
                    original = Path.stat

                    def inspect(path, *args, **kwargs):
                        if path != entry:
                            return original(path, *args, **kwargs)
                        if vanished:
                            raise FileNotFoundError
                        return status

                    vanished = True
                    with patch.object(Path, "stat", inspect):
                        device.check_writers({(42, 1)})
                        vanished = False
                        device.check_writers({(42, 1)})  # fdinfo vanished
                        info.write_text("flags:\t0100002\n")
                        device.check_writers({(42, 2)})
                        with self.assertRaisesRegex(Unsafe, "Competing writer"):
                            device.check_writers({(42, 1)})
                with patch.object(os, "readlink", side_effect=PermissionError()):
                    with self.assertRaises(PermissionError):
                        device.check_writers({(42, 1)})

    def test_ordinary_account_never_collects_destructive_approval(self):
        for args, code in (([], 2), (["--inspect"], 0)):
            job = Bench()
            job.uid = 1000
            job.run(["fictional", *args])
            self.assertEqual(job.phases, ["initial"])
            self.assertIn("administrator", job.text)
            self.assertNotIn("Quality Order", job.text)
            self.assertEqual((job.code, job.preparations), (code, 0))
            self.assertTrue(job.after == job.before)

    def test_only_a_fresh_yes_on_the_edited_order_can_start(self):
        for command, final, count in (("E", "y", 1), ("edit", "n", 0), ("e", "", 0)):
            answers = f"First\nExample\ny\n{command}\nSecond\nExample\ny\nmaybe\n{final}\n"
            job = Bench().run(["fictional"], answers)
            self.assertEqual(job.text.count("Review and Start"), 2)
            self.assertEqual(job.text.count("Start [y/N]"), 3)
            self.assertEqual(job.preparations, count)
            self.assertEqual(job.before == job.after, count == 0)
        for answer in ("", "\n", "maybe\n", "n\ny\n"):
            job = Bench().run(["fictional"], "First\nExample\ny\n" + answer)
            self.assertFalse(job.preparations)
            self.assertTrue(job.before == job.after)

    def test_swap_that_disappeared_vs_unknown_and_target_swapfile(self):
        for kind in ("gone", "unresolved", "file"):
            with self.subTest(kind=kind), TemporaryDirectory() as tmp:
                info, proc = populate(Path(tmp), 2, False)
                table = proc / "swaps"
                header = table.read_text()
                table.write_text(header + "/fictional/swap file 128 0 -1\n")
                native = os.stat

                def status(path, *args, **kwargs):
                    if path != "/fictional/swap":
                        return native(path, *args, **kwargs)
                    if kind == "file":
                        return SimpleNamespace(st_mode=stat.S_IFREG, st_dev=os.makedev(42, 1))
                    if kind == "gone":
                        table.write_text(header)
                    raise FileNotFoundError

                job = Bench()
                job.use = device.inspect_use
                with (patch.object(device, "SYS", info), patch.object(device, "PROC", proc),
                      patch.object(device, "protected_boot_ids", return_value=set()),
                      patch.object(os, "stat", status)):
                    job.run(["fictional"])
                self.assertEqual(job.phases[0:1], ["initial"])
                self.assertEqual(job.preparations, int(kind == "gone"), job.text)
                if kind != "gone":
                    self.assertIn("swap", job.text)
                    self.assertTrue(job.before == job.after)


class RequiredHelper(unittest.TestCase):
    def test_dd_dialect_checked_before_sample_or_order(self):
        from disktest.model import Completion
        native = Commands.run

        def unsupported(commands, argv, **kwargs):
            if Path(argv[0]).name == "dd" and "count=0" in argv:
                self.assertIn("of=/dev/null", argv)
                self.assertIn("if=/dev/zero", argv)
                return Completion(argv, 1, "", "unknown option")
            return native(commands, argv, **kwargs)

        with patch.object(Commands, "run", unsupported):
            job = Bench().run(["fictional"])
        self.assertEqual(job.code, 2)
        self.assertEqual(job.before, job.after)
        self.assertIn("GNU dd", job.text)
        self.assertNotIn("Quality Order >", job.text)
