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
