"""Live and retained projections share event owners at all verbosity levels."""
import unittest
from disktest import events, text_formatting


class SurfaceDisplay(unittest.TestCase):
    def test_small_width_and_unknown_rate(self):
        values = dict(label="Read", cycle=3, cycles=6, done=512, total=1024, reported=700,
                      rate=140 * 1024 ** 2, active=610, limit=0)
        for unicode in (True, False):
            for width in (12, 24, 40, 56, 57, 58, 59, 79, 118):
                with self.subTest(width=width, unicode=unicode):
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

    def test_falling_native_count_preserves_the_peak_without_granting_credit(self):
        from disktest import command_builders, models
        rows = []
        feed = events.EventStream()
        feed.add_sink(rows.append)
        feed.bind_target("test")
        size = 16 * 1024**2
        device = models.Device("/dev/sdz", "sdz", "8:208", size=size, logical=512, physical=512)
        feed.emit("stage.start", dict(key="zero", title="Write", index=7, total=9,
                                      surface_total=size, surface_logical=512))
        feed.emit("surface.traversal", dict(cycle=1, cycles=1, planned_bytes=size, seconds=0,
                                            active_seconds=0), "debug")
        argv = command_builders.zero_range_command(device, "/dev/sdz", 0, size)
        for key, counts in (("first", [8, 6, None, 10]), ("second", [1])):
            feed.start_command(key, argv, simulated=True, normal_visibility="live",
                               presentation_effect="writes target payload")
            for elapsed, count in enumerate(counts, 1):
                obs = dict(done=count * 1024**2, total=size, elapsed=elapsed) if count else None
                feed.emit("message", dict(text="worker progress", layout="progress", transfer=obs), "progress")
            feed.close_stream(key, "stdout")
            feed.close_stream(key, "stderr")
            feed.finish_command(key, dict(status=-2, interrupted=True, actor_state="terminated"))
        raw = [row.as_dict()["payload"]["transfer"] for row in rows if row.kind == "message"]
        self.assertEqual(raw[1]["done"], 6 * 1024**2)
        for level in ("concise", "normal", "verbose"):
            live = [(body, style["transfer"]) for event in rows for body, style in events.render_records(event, level)
                    if style.get("layout") == "task_progress"]
            self.assertEqual([v["reported"] // 1024**2 for _, v in live], [0, 8, 8, 8, 10, 1])
            self.assertTrue(all(v["done"] == 0 for _, v in live))
            self.assertIn("peak", live[2][0].lower())
            self.assertNotIn("peak", live[-1][0].lower())
            self.assertIsNone(live[2][1]["rate"])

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
