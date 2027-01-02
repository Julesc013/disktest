"""Validate independently authored test inputs. These checks never call DiskTest."""

import json
from pathlib import Path
import unittest

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def read(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


class FixtureChecks(unittest.TestCase):
    def test_attachment_does_not_encode_command_set_or_permission(self):
        data = read("intake.json")
        rows = data["transport_cases"]
        self.assertEqual(len({name for name, *_ in rows}), len(rows))
        self.assertIn(("sas-hba", "sata"), {(bus, proto) for _, bus, proto, _ in rows})
        self.assertIn(("usb", "nvme"), {(bus, proto) for _, bus, proto, _ in rows})
        self.assertIn(None, {bus for _, bus, _, _ in rows})
        controls = dict(data["use_controls"])
        self.assertEqual(len(controls), len(data["use_controls"]))
        self.assertNotEqual(controls["active-swap-file"], controls["inactive-swap"])
        self.assertNotEqual(controls["busy-unrelated-peer"], controls["competing-writer"])

    def test_grade_examples_retain_the_two_independent_disclosures(self):
        data = read("assessment.json")
        rows = data["cases"]
        self.assertTrue(all(len(row) == len(data["columns"]) for row in rows))
        self.assertEqual(len({row[0] for row in rows}), len(rows))
        by_name = {row[0]: row for row in rows}
        self.assertEqual(set(by_name), {"B11" + c for c in "abcdefghijk"} | {"zero"})
        for name, _, count, _, _, _, _ in rows:
            with self.subTest(case=name):
                self.assertLessEqual(0, count)
                self.assertLessEqual(count, data["requested_bytes"])
        self.assertEqual(set(by_name["zero"][-1]), {"limited", "warn-no-health"})
        self.assertEqual(by_name["B11h"][-2], "FAIL")

    def test_picker_fixture_accounts_for_every_row_exactly_once(self):
        data = read("menu.json")
        rows = [row[0] for row in data["observed"]]
        groups = ("ordinary_order", "hidden_extra_set", "hidden_inspection_only")
        expected = [name for group in groups for name in data[group]]
        self.assertEqual(len(rows), len(set(rows)))
        self.assertCountEqual(rows, expected)
        self.assertEqual(data["ordinary_order"][:3], ["bay01", "bay04", "bay16"])
        self.assertIn("data-usb", data["hidden_extra_set"])
        self.assertLessEqual(set(data["visible_inspection_only"]), set(data["ordinary_order"]))
