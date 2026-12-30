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

    def test_actual_deterioration_survives_clean_summary(self):
        def page(name, n, **fields):
            return Health((8, 1), name, n, n, fields, 0, (), ())
        a = page("initial", 0, passed=True, media_errors=0)
        b = page("after failure", 1, passed=True, media_errors=5)
        c = page("final", 2, passed=True)
        result = assess(verified=True, confirmed=10, requested=10, observations=[a,b,c])
        self.assertEqual(result.grade, "FAIL")
        self.assertIn("media_errors", " ".join(result.reasons))

    def test_pending_or_new_remap_does_not_pass(self):
        for fields in ({"pending": 1}, {"reallocated": 1}):
            initial = Health((8,1), "initial", 1, 0, {"reallocated": 0}, 0, (), ())
            final = Health((8,1), "final", 2, 1, fields, 0, (), ())
            result = assess(verified=True, confirmed=1, requested=1, observations=[initial, final])
            self.assertNotEqual(result.grade, "PASS")

    def test_independent_requirements_for_grade_and_completion(self):
        """Disjoint checks keep failure, missing evidence and limited coverage separate."""
        from itertools import product
        states = ("good", "absent", "partial", "adverse")
        cases = product(states, states, (0, 512, 1024), *([(False, True)] * 5))

        def observed(phase, state):
            return Health((8, 1), phase, 1, 1,
                          {} if state == "absent" else {"passed": state != "adverse"},
                          None, ("missing",) if state == "partial" else (),
                          ("known media fault",) if state == "adverse" else ())

        for before, after, count, verified, continued, settled, uncertain, complete in cases:
            observations = [observed("initial", before), observed("final", after)]
            result = assess(verified=verified, confirmed=count, requested=1024,
                            observations=observations, continued=continued,
                            settled=settled, uncertain=uncertain, complete=complete)
            details = (before, after, count, verified, continued, settled, uncertain, complete)
            evidence = " ".join(result.reasons)
            if "adverse" in (before, after):
                self.assertEqual(result.grade, "FAIL", details)
                self.assertEqual(result.code, 1, details)
            elif not verified or uncertain or not settled or (before == "absent" and not continued):
                self.assertIsNone(result.grade, details)
                self.assertEqual(result.code, 2, details)
            else:
                self.assertEqual(result.grade, "PASS", details)
                self.assertEqual(result.code == 0, count == 1024 and complete, details)
                self.assertEqual("unavailable" in evidence, "absent" in (before, after), details)
                self.assertEqual("missing critical" in evidence, "partial" in (before, after), details)
            if count != 1024:
                self.assertIn("Limited coverage", evidence, details)
                self.assertFalse(result.complete, details)
