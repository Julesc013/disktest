"""A04/A05/A12/A23. Process churn in a private directory model of the test station."""
from contextlib import contextmanager
import errno
import os
from unittest import TestCase
from unittest.mock import patch

from disktest.simulation.host_fixture import rig, station, task
from .test_linux_view import ROOT


@contextmanager
def interrupt(root, position, outcome):
    proc = root/"proc"
    peer = task(proc, 312, root/"ns")
    namespace = str(peer/"ns"/"mnt")
    inspect, listing = os.stat, os.listdir
    populations = []
    count = 0
    def observe(path):
        names = listing(path)
        if path == proc:
            populations.append(tuple(names))
        return names
    def read(path, *args, **kwargs):
        nonlocal count
        if path == namespace:
            count += 1
            if count == position:
                if outcome == "task-only":
                    peer.parent.rename(root/"old")
                elif outcome != "present":
                    (proc/"312").rename(root/"old")
                    if outcome == "replacement":
                        task(proc, 312, root/"ns")
                    if outcome == "new-mount":
                        late = task(proc, 313, root/"ns")
                        (late/"mountinfo").write_text(ROOT+"65 31 8:0 / /late rw - ext4 /dev/sda rw\n")
                code = {"io": errno.EIO, "other": errno.EPERM}.get(outcome, errno.EACCES)
                raise OSError(code, "unavailable task observation", path)
        return inspect(path, *args, **kwargs)
    with patch.object(os, "stat", read), patch.object(os, "listdir", observe):
        yield populations
    if count != position:
        raise AssertionError("missing or repeated injected observation")


class RetiredGroup(TestCase):
    def test_lost_observation_needs_confirmed_group_departure_and_a_new_pair(self):
        for position in (1, 2, 3, 4):
            for outcome in ("retired", "present", "task-only", "replacement", "new-mount", "deadline", "other", "io"):
                with self.subTest(position=position, outcome=outcome), station() as (acquire, root, *_), acquire() as lease:
                    times = [0.0, 10.0 if outcome == "deadline" else 0.1]
                    sweeps = 1 if position <= 2 else 2
                    with interrupt(root, position, outcome) as populations, \
                            patch("disktest.linux_owner.monotonic", side_effect=times):
                        if outcome == "retired":
                            lease.check()
                            self.assertEqual(len(populations), sweeps+2)
                            self.assertTrue(all("312" not in group for group in populations[-2:]))
                        else:
                            with self.assertRaises(OSError):
                                lease.check()
                            if outcome == "new-mount":
                                self.assertIn("313", populations[-1])
                            else:
                                self.assertEqual(len(populations), sweeps)
                    if outcome != "retired":
                        with self.assertRaises(PermissionError):
                            lease.check()

    def test_numbering_discards_stale_candidates_even_if_the_process_has_left(self):
        for position in (1, 4):
            for outcome in ("retired", "present", "new-mount"):
                with self.subTest(position=position, outcome=outcome), rig() as (scan, picker, profile, root, *_):
                    old = scan()
                    with interrupt(root, position, outcome):
                        if outcome == "present":
                            with self.assertRaises(PermissionError):
                                scan()
                        else:
                            self.assertEqual(len(scan().rows), int(outcome == "retired"))
                    with self.assertRaises(PermissionError):
                        picker.select(old, 1)
