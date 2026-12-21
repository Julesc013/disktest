"""Eight anonymised RC13 orders and a separate set of earlier model observations. Historical outcomes are inputs only.

No synthetic observation below claims that the real controller can transfer
PI, that the SSD supplied a spare metric or that an old drive should pass.
"""
from dataclasses import replace
import json
from pathlib import Path
from unittest import TestCase

from .bench import Bench, GOOD, HDD, ORDER, RULES, Report
from disktest.assessment import Capture, SurfaceEvidence
from disktest.controls import Command
from disktest.execution import control
from disktest.policy import plan


CASES = json.loads(Path(__file__).with_name("workshop.json").read_text())


# Historical per-model observations have no order or grade. Only rows with
# known geometry enter the symbolic bench. Its health and PI path are injected.
FIELD_MODELS = json.loads(Path(__file__).with_name("field_models.json").read_text())
SIMULATED = CASES + [row for row in FIELD_MODELS if row["physical"] is not None]


def example(row, *, checkpoint=None, allow_pi=True):
    unit = row["logical"]
    blocks, remainder = divmod(row["size"], unit)
    assert not remainder
    # A missing historical PI observation requires an explicit simulated
    # determination here. It must never map to zero in actual discovery.
    pi = row["pi_type"] if row["pi_type"] is not None else 0
    target = replace(HDD, identity="fictional-%d" % row["case"], serial="fixture-%d" % row["case"],
                     logical=unit, physical=row["physical"], blocks=blocks,
                     model=row["model"], media=row["media"], pi=pi, io_pi=pi if allow_pi else 0)
    b = Bench(target)
    b.layout = False
    b.admit(transfer_blocks=checkpoint//unit if checkpoint else None)
    return b


def observe_failure(b):
    s = b.session
    ticket = s.launch(s.choose(b.now), b.target, b.now)
    def fault(seq):
        current = Capture(b.target, s.evidence_scope, seq, "fault-%d" % seq, b.now, b.now)
        return SurfaceEvidence(current, "medium-fault", (4, 5), "one-generation")
    s.observe_failure(ticket, fault(1), fault(2), b.now)
    s.settle(ticket, b.perform(ticket.action), b.now)


class DriveReplays(TestCase):
    def test_archive_characteristics(self):
        self.assertEqual([row["case"] for row in CASES], list(range(1, 9)))
        self.assertEqual([row["stage_history"].get("zero") for row in CASES],
                         ["SKIPPED","SHORTENED","SKIPPED","SKIPPED","SKIPPED","SKIPPED",None,None])
        self.assertEqual([row["stage_history"]["prepare"] for row in CASES],
                         ["COMPLETE"]*6+["STOPPED"]*2)

    def test_clean_delayed_and_rejected_all_pursue_independent_work(self):
        for row in SIMULATED:
            for scenario in ("clean", "delayed", "recurrent", "growth", "missing-post"):
                with self.subTest(case=row["case"], scenario=scenario):
                    b = example(row)
                    s = b.session
                    b.expect("baseline")
                    principal = "zero" if row["media"] == "hdd" else "read"
                    self.assertEqual(s.plan.surface, principal)
                    if scenario == "delayed":
                        b.inject(principal, *(["busy"]*9))
                    elif scenario == "recurrent":
                        observe_failure(b)
                    elif scenario == "growth":
                        b.inject("post", Report(b.target,"ok",replace(GOOD,media_errors=1)))
                    elif scenario == "missing-post":
                        b.inject("post", "busy")
                    for _ in range(100):
                        action = b.step()
                        if action == "post":
                            break
                    else:
                        self.fail(b.events[-12:])
                    self.assertEqual(s.surface.coverage.count("persisted" if principal == "zero" else "read")
                                     * row["logical"], row["size"])
                    self.assertEqual(b.spans("compare"), [(0,1)])
                    if scenario in ("clean", "delayed"):
                        self.assertEqual(s.decision().grade, "PASS")
                        self.assertEqual(len(b.spans(principal)), 10 if scenario == "delayed" else 1)
                    elif scenario == "missing-post":
                        self.assertIsNone(s.decision().grade)
                        b.expect("wait post review")
                        self.assertTrue(s.decision().complete)
                    else:
                        self.assertEqual(s.decision().grade, "FAIL" if scenario == "recurrent" else None)
                        self.assertNotEqual(s.choose(b.now).method,"review")
                        self.assertTrue(control(s,Command.END))
                        self.assertNotEqual(s.decision().grade,"PASS")

    def test_unconfirmed_pi_and_protected_order_never_dispatch(self):
        for row in SIMULATED:
            b = example(row, allow_pi=False)
            if row["pi_type"]:
                self.assertIn("protection", b.plan.transfer)
                self.assertFalse(b.calls)
            for brand in ("3PAR", "EMC", "SUN"):
                self.assertTrue(plan(b.target, replace(ORDER,brand=brand), RULES).transfer)

    def test_ssd_unexplained_path_and_absent_spare_are_not_invented(self):
        for row in CASES:
            if row["media"] != "ssd":
                continue
            for case in ("no-spare", "non-medium"):
                with self.subTest(case=row["case"], scenario=case):
                    b = example(row)
                    b.expect("baseline")
                    b.health = replace(GOOD, spare=None) if case=="no-spare" else replace(GOOD,non_medium=11)
                    b.expect("read write flush compare wear")
                    self.assertIsNone(b.session.decision().grade)
                    if case == "no-spare":
                        self.assertIn("wear", b.session.decision().missing)
                    else:
                        self.assertTrue(b.session.unresolved_path)

    def test_simulator_performs_only_the_issued_extent(self):
        for row in CASES:
            b = example(row, checkpoint=1 << 30)
            b.expect("baseline")
            if row["media"] == "hdd":
                b.expect("write flush compare")
            method = b.plan.surface
            b.expect(method+" "+method)
            n = (1 << 30)//row["logical"]
            self.assertEqual(b.spans(method), [(0, n), (n, 2*n)])
            self.assertEqual(b.session.gaps(), ((2*n, b.target.blocks),))
