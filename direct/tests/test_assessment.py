"""Independent known-answer cases with disclosures and no implicit success."""
from pathlib import Path
import json
import unittest

from disktest.assessment import assess
from disktest.model import Health


class Assessment(unittest.TestCase):
    def test_written_examples(self):
        data = json.loads(Path(__file__).with_name("fixtures").joinpath("assessment.json").read_text())
        keys = {"note-optional": "Note", "warn-critical": "missing critical",
                "warn-no-health": "unavailable", "limited": "Limited coverage",
                "insufficient-proof": "Insufficient proof", "attributed-fault": "media fault",
                "pending": "Pending", "no-start": "No Start"}
        for name, sample, count, kind, state, expected, disclosures in data["cases"]:
            with self.subTest(case=name):
                facts = [Health((8, 1), phase, i, i, {} if kind == "none" else {"ok": True},
                                None, ("pending",) if kind == "critical-missing" else (),
                                ("media fault",) if kind.startswith("adverse") else (),
                                ("vendor data",) if kind == "optional-missing" else ())
                         for i, phase in enumerate(("initial", "final"))]
                result = assess(verified=sample, confirmed=count, requested=data["requested_bytes"],
                                observations=facts, continued=state.startswith("continued"),
                                start=state != "stopped", settled=state != "still-writing")
                self.assertEqual(result.grade, expected)
                for item in disclosures:
                    self.assertIn(keys[item], " ".join(result.reasons))
                if count != data["requested_bytes"]:
                    self.assertFalse(result.complete)
