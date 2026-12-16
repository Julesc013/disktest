"""Display claims distinguish selected work from credited readback."""
import unittest
from disktest import models, reporting, result_model


class ReadbackDescription(unittest.TestCase):
    def test_selected_unstarted_readback_is_not_described_as_unselected(self):
        dev = models.Device("/dev/synthetic", size=8192, media="hdd")
        out = result_model.Outcome()
        out.written_bytes = 4096
        for step in ("read", "compare"):
            with self.subTest(step=step):
                out.stage_results = [{"key": step, "status": "NOT RUN", "attempted": False}]
                text = reporting.readback_description(out, dev, set())
                self.assertIn("selected readback", text)
                self.assertNotIn("not selected", text)
                self.assertNotIn("COMPLETE", text)
        out.stage_results = []
        self.assertIn("not selected", reporting.readback_description(out, dev, set()))
