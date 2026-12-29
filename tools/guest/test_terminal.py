"""W14-03/06 · A04/A23/A28. Check guest diagnostics without booting or opening a drive."""
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import sys
from unittest import TestCase, main
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import terminal


def frame(fn):
    # Give the real sys.monitoring hook synthetic application locations.
    fn.__code__ = fn.__code__.replace(co_filename="/fixture/source/disktest/view.py")
    return fn


class _GateClosed(Exception):
    pass


@frame
def timed_out():
    raise PermissionError(13, "private details", "/private/target")


@frame
def admit(expired):
    if expired:
        try:
            timed_out()
        except PermissionError as exc:
            raise _GateClosed(True) from exc
    raise _GateClosed(False)


@frame
def relay(depth, expired):
    try:
        if depth:
            relay(depth-1, expired)
        else:
            admit(expired)
    except _GateClosed as exc:
        raise exc


class TerminalTrace(TestCase):
    def log(self, expired):
        def exercise(mode):
            self.assertEqual(mode, "terminal")
            with self.assertRaises(_GateClosed) as stopped:
                relay(16, expired)
            self.assertEqual(stopped.exception.args, (expired,))
            return 9
        stream = StringIO()
        with patch.object(terminal, "exercise", exercise), redirect_stdout(stream):
            self.assertEqual(terminal.terminal_order(), 9)
        self.assertIsNone(sys.monitoring.get_tool(3))
        row = stream.getvalue()
        self.assertLess(len(row.encode()), 1500)
        self.assertNotIn("private", row)
        self.assertNotIn("/fixture", row)
        return row

    def test_original_observation_survives_a_long_unwind(self):
        row = self.log(True)
        self.assertIn("timed_out", row)
        self.assertIn("'PermissionError', 13)", row)
        self.assertIn("admit", row)
        self.assertIn("_GateClosed", row)

    def test_ordinary_stop_does_not_inherit_a_cause(self):
        row = self.log(False)
        self.assertIn("_GateClosed", row)
        self.assertNotIn("PermissionError", row)
        self.assertNotIn("timed_out", row)


class ObservationTime(TestCase):
    def test_first_expiry_is_distinct_from_a_busy_target_and_a_good_scan(self):
        from observation_cost import measure
        sys.path.insert(0, str(Path(__file__).resolve().parents[2]/"source"))
        from disktest import discovery, linux_owner
        from disktest.simulation.host_fixture import rig, station, ROOT

        with rig() as (scan, picker, *_):
            with measure() as report:
                self.assertEqual(len(scan().rows), 1)
                for end in (discovery.TASK_SETTLE_SECONDS, discovery.TASK_SETTLE_SECONDS + 3):
                    with patch.object(discovery, "monotonic", side_effect=[0.0, end]):
                        with self.assertRaisesRegex(PermissionError, "consistent task"):
                            scan()
                    self.assertIsNone(picker.current)
                self.assertEqual(len(scan().rows), 1)
            rows = self.check_rows(report, "scan", (4, 2, 2))
            self.assertEqual(rows["expiry"][0], 2)
            self.assertEqual(rows["expiry"][-1], 2)

        with station() as (acquire, _, _, peer, *_), acquire() as held:
            with measure() as report:
                held.check()
                (peer/"mountinfo").write_text(ROOT+"65 31 8:0 / /private rw - ext4 /dev/sda rw\n")
                with self.assertRaises(PermissionError):
                    held.check()
            rows = self.check_rows(report, "held", (2, 1, 0))
            self.assertNotIn("expiry", rows)
            self.assertEqual(rows["refusal"][0], 2)

        with station() as (acquire, *_), acquire() as held:
            with measure() as report, patch.object(linux_owner, "monotonic", side_effect=[0.0, linux_owner.TASK_SETTLE_SECONDS]):
                with self.assertRaisesRegex(PermissionError, "consistent task"):
                    held.check()
            rows = self.check_rows(report, "held", (1, 1, 1))
            self.assertEqual(rows["expiry"][-1], 3)

    def check_rows(self, report, kind, totals):
        from observation_cost import timing_lines
        self.assertIsNone(sys.monitoring.get_tool(4))
        lines = report.lines()
        self.assertEqual(list(timing_lines(("\r\n".join(lines)+"\r\n").encode())), lines)
        self.assertFalse(list(timing_lines(b"Observation-us scan peak /private/path\r\n")))
        rows = {}
        for line in lines:
            label, route, event, *counts = line.split()
            self.assertEqual((label, route), ("Observation-us", kind))
            values = list(map(int, counts))
            self.assertEqual(tuple(values[:3]), totals)
            seq, elapsed, cpu, tasks, mounts, topology, link, other, sweeps = values[3:]
            self.assertEqual(tasks+mounts+topology+link+other, elapsed)
            self.assertGreater(elapsed, 0)
            rows[event] = values[3:]
        self.assertIn("peak", rows)
        return rows


if __name__ == "__main__":
    main()
