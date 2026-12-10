"""Workshop-sized replay; no allocation or physical target operation."""
import unittest
from disktest_core import events, transcript, command_builders, models

TOTAL = 1800360124416


class SurfacePresentationTests(unittest.TestCase):
    def replay(self, count=105, skip=False):
        stream = events.EventStream()
        rows = []
        stream.add_sink(lambda event: rows.append(event))
        stream.bind_target("demo")
        stream.emit("stage.start", {"key": "zero", "title": "Full zero write", "index": 7, "total": 8,
                                    "surface_total": TOTAL, "surface_logical": 512})
        ranges = command_builders.checkpoint_ranges(TOTAL, 512) if count == 105 else [(0, TOTAL)]
        for i, (offset, length) in enumerate(ranges, 1):
            key = "demo-" + str(i)
            device = models.Device("/dev/sdz", "sdz", "8:208", size=TOTAL, logical=512, physical=512)
            args = command_builders.zero_range_command(device, "/dev/sdz", offset, length)
            stream.start_command(key, args, simulated=True, normal_visibility="live",
                                 presentation_effect="writes target payload")
            skipped = skip and i == 24
            for part in (length//2, length if not skipped else length*3//4):
                stream.emit("message", {"text": "worker progress\n", "layout": "progress",
                    "transfer": {"done": part, "total": length, "elapsed": 10, "label": "Host write"}}, "progress")
            stream.native_bytes(key, "stderr", b"1+0 records in\n1+0 records out\n")
            stream.close_stream(key, "stdout")
            stream.close_stream(key, "stderr")
            stream.finish_command(key, {"status": -2 if skipped else 0, "skipped": skipped,
                                       "actor_state": "terminated"})
            if skipped:
                break
            stream.emit("coverage.accepted", {"step": "zero", "kind": "persist", "range_start": offset,
                       "range_bytes": length, "predicate": "test persistence"})
        stream.emit("stage.terminal", {"key": "zero", "title": "Full zero write", "status":
                    "SKIPPED" if skip else "COMPLETE", "attempted": True, "elapsed": 10})
        records = [row.as_dict() for row in rows]
        normal = "".join(events.project_events(records, "normal"))
        verbose = "".join(events.project_events(records, "verbose"))
        display = "".join(events.project_events(records, "normal", "display"))
        progress = [body for event in rows for body, style in events.render_records(event, "normal")
                    if style.get("layout") == "task_progress"]
        self.assertEqual(normal, display)
        self.assertNotIn("worker progress", normal)
        self.assertNotIn("worker progress", verbose)
        self.assertEqual(verbose.count("$ dd"), sum(r["kind"] == "command.start" for r in records))
        self.assertTrue(progress)
        self.assertNotIn("100.0%", "".join(progress))
        return normal, progress, records

    def test_overall_progress_and_normal_size_independent_of_extents(self):
        single, _, _ = self.replay(count=1)
        multi, bars, records = self.replay()
        self.assertEqual(single.count("\n"), multi.count("\n"))
        self.assertEqual(multi.count("$ dd"), 1)
        self.assertIn("100.00%", multi)
        self.assertEqual(len([r for r in records if r["kind"] == "command.start"]), 105)
        self.assertEqual(len(bars), 210)

    def test_skip_keeps_confirmed_coverage_and_failed_actual_command(self):
        normal, bars, _ = self.replay(skip=True)
        self.assertIn("368 GiB", normal)
        self.assertIn("21.95%", normal)
        self.assertIn("SKIPPED", normal)
        self.assertIn("Exit status: -2", normal)
        self.assertNotIn("OK  Full write", normal)

    def test_extent_overlap_only_credits_union(self):
        self.assertEqual(transcript.SurfaceView.union([(0, 512), (2048, 4096)], 256, 2048), [(0, 4096)])
