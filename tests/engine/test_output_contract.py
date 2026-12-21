"""W14-05/06 A24–A29. Private detail must survive a quiet operator view."""
from dataclasses import replace
from io import StringIO
from tempfile import TemporaryDirectory
from unittest import TestCase

from disktest.diagnostics import recording
from disktest.operator_io import LEVELS, Output
from disktest.preferences import Preferences
from .test_diagnostics import entries
from .test_file_workloads import exercise


class Contract(TestCase):
    def test_preserve_a_complete_large_event_and_the_following_error(self):
        with TemporaryDirectory() as d:
            with recording(Preferences(debug_directory=d), "fixture") as trace:
                value = "data" * 400000
                trace.event("reading", value=value)
                trace.event("problem", result="missing")
            rows = entries(trace.path)
            self.assertEqual([r["event"] for r in rows], ["open", "reading", "problem", "close"])
            self.assertEqual(rows[1]["value"], value)
            self.assertEqual(rows[-1]["dropped"], 0)

    def test_debug_belongs_only_to_automatic_collection(self):
        self.assertEqual(LEVELS, ("none", "concise", "normal", "verbose"))
        for screen, log in (("debug", "none"), ("none", "debug")):
            with self.assertRaises(ValueError):
                Output(screen, StringIO(), log, StringIO())

    def test_all_human_levels_preserve_a_fault_among_thousands_of_checkpoints(self):
        with exercise("read") as (session, _, _, _):
            start = session.journal.history.review
            action = replace(start.next_action, method="read")
            ordinary = replace(start, method="read", next_action=action, health=None)
            for level in ("concise", "normal", "verbose"):
                with self.subTest(level=level):
                    screen, log = StringIO(), StringIO()
                    output = Output(level, screen, level, log)
                    output.emit(session.journal.history.preview, 1)
                    for n in range(10240):
                        output.emit(replace(ordinary, ticket=n+1, span=(n, n+1),
                                            result="fault" if n==5021 else "ok"), n+2)
                    output.emit(replace(start, method="post", ticket=10241), 10242)
                    body = log.getvalue()
                    self.assertEqual(screen.getvalue(), body)
                    self.assertIn("fault", body)
                    self.assertNotIn("0001   read", body)
                    self.assertNotIn("0001-", body)
                    self.assertIn("5021", body)
                    self.assertIn("10240", body)
                    self.assertLess(len(body.splitlines()), 60)
