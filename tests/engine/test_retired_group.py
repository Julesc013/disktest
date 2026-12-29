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
        for position in (1, 2, 3, 4, 5, 6):
            for outcome in ("retired", "present", "task-only", "replacement", "new-mount", "deadline", "other", "io"):
                with self.subTest(position=position, outcome=outcome), station() as (acquire, root, *_), acquire() as lease:
                    times = [0.0, 10.0 if outcome == "deadline" else 0.1, 0.2]
                    sweeps = (position+1)//2
                    with interrupt(root, position, outcome) as populations, \
                            patch("disktest.linux_owner.monotonic", side_effect=times):
                        if outcome == "retired":
                            lease.check()
                            self.assertEqual(len(populations), sweeps+3)
                            self.assertTrue(all("312" not in group for group in populations[-3:]))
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

    def test_failed_observation_is_specific_to_the_departed_group(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from disktest.linux_owner import _retired
        with TemporaryDirectory() as folder:
            proc = Path(folder)
            def denied(path):
                return PermissionError(errno.EACCES, "denied", str(proc/path))
            for other in ("self/ns/mnt", "312/task/312/fd/9", "312/task/312/mountinfo",
                          "312/task/312/ns/pid", "312/task/312/ns/mnt/extra",
                          "312/task/bad/ns/mnt", "312/ns/mnt", "other/task/312/ns/mnt"):
                with self.subTest(path=other):
                    self.assertFalse(_retired(proc, denied(other)))
            error = denied("312/task/312/ns/mnt")
            inspect = Path.lstat
            def reused(path):
                if path == proc/"312":
                    (path/"task"/"312").mkdir(parents=True)
                return inspect(path)
            with patch.object(Path, "lstat", reused):
                self.assertFalse(_retired(proc, error))


@contextmanager
def closing_sweep(module, root, retirement, finish, sweeps=2):
    """Advance time on the actual final inventory, independently of clock reads."""
    from contextlib import nullcontext
    visible = module._visible
    time = [0.0]
    calls = []
    def sweep(*args, **kwargs):
        calls.append(1)
        try:
            result = visible(*args, **kwargs)
        except OSError:
            time[0] = 7.99 if finish > 7.99 else 1.99
            raise
        if len(calls) == retirement+sweeps:
            time[0] = finish
        return result
    departure = interrupt(root, retirement*2, "retired") if retirement else nullcontext()
    with departure, patch.object(module, "monotonic", lambda: time[0]), patch.object(module, "_visible", sweep):
        yield
    if len(calls) != retirement+sweeps:
        raise AssertionError("required all final task observations")


class ObservationDeadline(TestCase):
    # Preserve the former two-second boundary as ordinary successful work.
    # Pin the station limit independently of the implementation under test.
    finishes = (1.999, 2.0, 2.01, 7.999, 8.0, 8.01)

    def test_discovery_never_numbers_an_expired_pair(self):
        from disktest import discovery
        for retirement in (0, 1, 2):
            for finish in self.finishes:
                with self.subTest(retirement=retirement, finish=finish), rig() as (scan, picker, _, root, *_):
                    old = scan()
                    with closing_sweep(discovery, root, retirement, finish), \
                            patch.object(picker, "refresh", wraps=picker.refresh) as publish:
                        if finish < 8.0:
                            self.assertEqual(len(scan().rows), 1)
                            publish.assert_called_once()
                        else:
                            with self.assertRaisesRegex(PermissionError, "consistent task"):
                                scan()
                            publish.assert_not_called()
                            self.assertIsNone(picker.current)
                    with self.assertRaises(PermissionError):
                        picker.select(old, 1)

    def test_held_check_withdraws_when_the_final_pair_takes_too_long(self):
        from disktest import linux_owner
        for retirement in (0, 1, 2, 3):
            for finish in self.finishes:
                with self.subTest(retirement=retirement, finish=finish), station() as (acquire, root, *_), acquire() as lease:
                    with closing_sweep(linux_owner, root, retirement, finish, sweeps=3):
                        if finish < 8.0:
                            lease.check()
                        else:
                            with self.assertRaisesRegex(PermissionError, "consistent task"):
                                lease.check()
                    if finish < 8.0:
                        lease.check()
                    else:
                        with self.assertRaises(PermissionError):
                            lease.check()
