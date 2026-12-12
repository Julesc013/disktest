"""Projection must never confuse the broad suspect region with exact correction."""
import unittest
from disktest_core.transcript import incident_rows


class IncidentLabelTests(unittest.TestCase):
    def test_reviewed_correcting_event_displays_both_distinct_byte_intervals(self):
        payload = dict(id="I001", state="correcting", range_start=0, range_bytes=4194304,
                       correction_start=524288, correction_bytes=4096,
                       round=3, round_limit=10)
        text = "\n".join(row[0] for row in incident_rows(payload))
        self.assertIn("Suspect range: 0–4194303 bytes (length 4194304)", text)
        self.assertIn("Authorized correction: 524288–528383 bytes (length 4096)", text)

    def test_missing_or_malformed_correction_never_claims_authorization(self):
        original = dict(id="I001", state="checking", range_start=0, range_bytes=4194304)
        for fields in ({}, {"correction_start": 0, "correction_bytes": False},
                       {"correction_start": 4194304, "correction_bytes": 4096}):
            with self.subTest(fields=fields):
                for state in ("checking", "correcting"):
                    text = "\n".join(row[0] for row in incident_rows({**original, **fields, "state": state}))
                    self.assertNotIn("Authorized correction:", text)
