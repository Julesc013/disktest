"""A01–A04/A09/A16. Synthetic byte budgets are never station approval."""
from dataclasses import replace
import json
from unittest import TestCase

from .bench import HDD, SSD, ORDER, RULES
from ..policy import plan
from ..model import LayoutObservation, LayoutState
from ..session import Session


def limits():
    rules = json.loads(RULES)
    rules["schema"] = 2
    del rules["retry_write_blocks"], rules["stability_seconds"]
    hdd, ssd = (rules["profiles"][key] for key in ("hdd", "ssd"))
    del ssd["write_limit_blocks"], ssd["full_write_blocks"]
    hdd.update(sample_bytes=8192, retry_bytes=4096, principal_write_bytes=131072, stability_seconds=30)
    ssd.update(sample_bytes=4096, retry_bytes=0, principal_write_bytes=0, stability_seconds=60)
    return rules


def resolve(target, rules, **edits):
    return plan(target, replace(ORDER, **edits), json.dumps(rules),
                layout=LayoutObservation(target, LayoutState.BLANK))


class ClassAllowances(TestCase):
    def test_same_bytes_independent_of_geometry_and_media(self):
        for unit in (512, 4096):
            for original in (HDD, SSD):
                target = replace(original, logical=unit)
                reviewed = resolve(target, limits())
                self.assertFalse(reviewed.transfer)
                reviewed.validate()
                row = limits()["profiles"][target.media]
                self.assertEqual(reviewed.write_limit_blocks*unit, row["sample_bytes"])
                self.assertEqual(reviewed.retry_write_blocks*unit, row["retry_bytes"])
                self.assertEqual(reviewed.full_write_blocks*unit, row["principal_write_bytes"])
                self.assertEqual(reviewed.stability_seconds, row["stability_seconds"])
                self.assertEqual(bool(resolve(target, limits(), tail_sample=True).transfer),
                                 target.media == "ssd" and unit == 4096)

    def test_no_inherited_principal_or_rounding_up_and_no_reused_approval(self):
        for original in (HDD, SSD):
            target = replace(original, logical=4096)
            for mode in ("write", "verify"):
                for delta in (-4096, 0):
                    rules = limits()
                    rules["profiles"][target.media]["principal_write_bytes"] = 131072+delta
                    chosen = resolve(target, rules, long_step=mode)
                    self.assertEqual(bool(chosen.transfer), delta < 0)
            changed = limits()
            previous = resolve(target, changed)
            changed["profiles"][target.media]["retry_bytes"] += 4096
            revised = resolve(target, changed)
            self.assertNotEqual(previous.scope_digest, revised.scope_digest)
            with self.assertRaises(PermissionError):
                Session(revised).approve(previous)
            for field in ("retry_bytes", "sample_bytes", "principal_write_bytes"):
                unequal = limits()
                unequal["profiles"][target.media][field] += 512
                self.assertTrue(resolve(target, unequal).transfer)

    def test_no_partial_hybrid_or_untyped_limits(self):
        for media in ("hdd", "ssd"):
            for name, invalid in (("retry_bytes", False), ("sample_bytes", 0),
                                  ("principal_write_bytes", 2**63), ("retry_bytes", -1),
                                  ("write_limit_blocks", 1), ("stability_seconds", 0),
                                  ("retry_bytes", None)):
                rules = limits()
                row = rules["profiles"][media]
                if invalid is None:
                    del row[name]
                else:
                    row[name] = invalid
                with self.subTest(name=name, invalid=invalid), self.assertRaises(ValueError):
                    resolve(HDD, rules)
        for key in ("retry_write_blocks", "stability_seconds"):
            rules = limits()
            rules[key] = 1
            with self.assertRaises(ValueError):
                resolve(HDD, rules)
