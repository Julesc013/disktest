"""Live and retained projections share event owners at all verbosity levels."""
import unittest
from disktest import events, text_formatting


class SurfaceDisplay(unittest.TestCase):
    def test_small_width_and_unknown_rate(self):
        values = dict(label="Read", cycle=3, cycles=6, done=512, total=1024, reported=700,
                      rate=140 * 1024 ** 2, active=610, limit=0)
        for unicode in (True, False):
            for width in (12, 24, 40, 56, 79, 118):
                row = text_formatting.surface_progress(values, width, unicode)
                self.assertLessEqual(text_formatting.display_cells(row), width)
                self.assertIn("3/6", row)
                if width >= 56:
                    self.assertIn("41.7%", row)
                    self.assertIn("140 MiB/s", row)
                    self.assertIn("ETA", row)
                    self.assertIn("█" if unicode else "#", row)
        values.update(done=0, rate=None)
        self.assertIn("ETA ?", text_formatting.surface_progress(values, 80))

    def test_previous_cycle_never_fills_the_next_bar(self):
        rows = []
        feed = events.EventStream()
        feed.add_sink(rows.append)
        feed.bind_target("test")
        feed.emit("stage.start", dict(key="read", title="Read", index=7, total=8,
                                      surface_total=4096, surface_logical=512))
        for cycle in (1, 2):
            feed.emit("surface.traversal", dict(cycle=cycle, cycles=2, planned_bytes=4096,
                                                seconds=0, active_seconds=cycle * 10), "debug")
            feed.emit("coverage.accepted", dict(step="read", kind="read", range_start=0, range_bytes=4096), "debug")
        feed.emit("stage.terminal", dict(key="read", status="COMPLETE", attempted=True, elapsed=20))
        live = [(body, style["transfer"]) for event in rows for body, style in events.render_records(event, "normal")
                if style.get("layout") == "task_progress"]
        self.assertEqual([(v["cycle"], v["done"]) for _, v in live], [(1, 0), (1, 4096), (2, 0), (2, 4096)])
        self.assertIn("50.0%", live[2][0])
        records = [row.as_dict() for row in rows]
        for level in ("concise", "normal", "verbose"):
            words = "".join(events.project_events(records, level))
            self.assertEqual(words.count("Cycle 2/2"), 1)
            self.assertNotIn("Cycle 1/2", words)
            self.assertNotIn("99.9%", words)
            self.assertEqual(words, "".join(events.project_events(records, level, "display")))
            self.assertEqual(words.count("100.00%"), 1)
