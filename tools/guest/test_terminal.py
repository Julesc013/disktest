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


if __name__ == "__main__":
    main()
