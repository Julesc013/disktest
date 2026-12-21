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

    def test_silent_verify_rebuilds_intake_and_decodes_every_committed_frame(self):
        import json
        from pathlib import Path
        from disktest.evidence import _record
        from disktest.sas_capture import capture
        from disktest.sas_wire import Reply
        from disktest.picker import Drive
        from disktest.model import Target
        from disktest.simulation.rehearse import exercise as run
        with TemporaryDirectory() as d:
            defaults = Preferences(debug_directory=d)
            self.assertEqual(run("verify", display="none", record="none", defaults=defaults), 0)
            path, = Path(d).iterdir()
            events = entries(path)
            self.assertEqual(events[-1]["dropped"], 0)
            frames = [e for e in events if "frame" in e]
            self.assertTrue({"preview","intent","settlement","review"} <= {f["event"] for f in frames})
            self.assertEqual([f["frame"] for f in frames], list(range(1,len(frames)+1)))
            for f in frames:
                _record(json.dumps(dict(kind=f["event"], value=f["value"])).encode())
            self.assertEqual(frames[-1]["value"]["decision"]["grade"], "PASS")
            drive = next(e["drive"] for e in events if e["event"]=="inspection")
            drive["target"] = Target(**drive["target"])
            drive["device"] = tuple(drive["device"])
            batch = next(e["batch"] for e in events if e["event"]=="sas")
            replies = iter(Reply(*[bytes.fromhex(v) for v in row[:3]], *row[3:]) for row in batch["replies"])
            initial = capture(Drive(**drive), lambda name: next(replies))
            self.assertIsNone(next(replies, None))
            self.assertEqual(initial.inspection().media_errors, frames[0]["value"]["health"]["media_errors"])

    def test_previous_debug_preferences_keep_their_paths_without_adding_a_debug_choice(self):
        from pathlib import Path
        import json
        from disktest.preferences import load, save
        with TemporaryDirectory() as d:
            save(d, load(d), recording="verbose", log_directory="/example/normal", debug_directory="/example/debug")
            path = Path(d)/"preferences.json"
            old = json.loads(path.read_text())
            old.update(display="debug", recording="debug")
            path.write_text(json.dumps(old))
            current = load(d)
            self.assertEqual((current.display, current.recording), ("verbose", "verbose"))
            self.assertEqual(current.debug_directory, "/example/debug")
            self.assertEqual(current.log_directory, "/example/normal")
            self.assertEqual(json.loads(path.read_text()), old)
