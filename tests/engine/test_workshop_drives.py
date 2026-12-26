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


def example(row, *, checkpoint=None, allow_pi=True, order=ORDER):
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
    b.admit(order, transfer_blocks=checkpoint//unit if checkpoint else None)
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

    def test_hdd_partial_windows_keep_the_exact_gap_after_final_health(self):
        # A20/A24. Reproduce the six zero prefixes, excluding the overlapping
        # front sample. Equivalent anonymous rows within a model are unordered.
        # This starts at the principal workload, not the old HDD scratch path.
        window = 16 << 30
        for row, count in zip(CASES[:6], (4, 5, 4, 4, 3, 4)):
            with self.subTest(case=row["case"], windows=count):
                b = example(row, checkpoint=window)
                s = b.session
                blocks = window // row["logical"]
                end = count * blocks
                b.expect("baseline write flush compare")
                if row["stage_history"]["zero"] == "SHORTENED":
                    b.expect("zero " * (count - 1))
                    ticket = s.launch(s.choose(b.now), b.target, b.now)
                    self.assertTrue(control(s, Command.INTERRUPT))
                    self.assertTrue(control(s, Command.FINISH))
                    self.assertIs(s.active, ticket)
                    s.settle(ticket, b.perform(ticket.action), b.now)
                else:
                    b.expect("zero " * count)
                    self.assertTrue(control(s, Command.INTERRUPT))
                    self.assertTrue(control(s, Command.SKIP, "zero"))
                self.assertEqual(s.surface.coverage.count("persisted"), 0)
                b.expect("flush verify post review")
                self.assertEqual(b.spans("zero"), [(n * blocks, (n + 1) * blocks) for n in range(count)])
                self.assertEqual(b.spans("flush"), [(0, 1), (0, end)])
                self.assertEqual(s.surface.coverage.count("persisted"), end)
                self.assertEqual(s.gaps(), ((end, b.target.blocks),))
                self.assertEqual(s.decision().missing, ("surface", "persistence"))
                self.assertIsNone(s.decision().grade)

    def test_ssd_counter_after_label_needs_path_evidence_even_when_idle(self):
        # A12/A13/A18. Synthetic page bytes encode the two observed intervals.
        # A successful path observation and spare reading are simulated here.
        from disktest.sas_logs import non_medium_count
        from .test_sas_logs import page, parameter

        def reading(value):
            raw = page(6, parameter(0, 0, value.to_bytes(4, "big")))
            return replace(GOOD, non_medium=non_medium_count(raw).value)

        for row, before in zip(CASES[6:], (126, 142)):
            for delayed in (False, True):
                with self.subTest(case=row["case"], delayed=delayed):
                    b = example(row, order=replace(ORDER, scratch=True))
                    s = b.session
                    b.health = reading(before)
                    b.expect("baseline label")
                    b.health = reading(before + 1)
                    b.expect("activity health")
                    self.assertEqual(s.counter_change, (before, before + 1))
                    self.assertTrue(s.unresolved_path)
                    self.assertIsNone(s.decision().grade)
                    if delayed:
                        b.inject("path", "busy")
                    b.expect("path read clear write flush compare wear verify post")
                    if delayed:
                        self.assertEqual(s.decision().missing, ("path",))
                        self.assertIsNone(s.decision().grade)
                        b.expect("wait path")
                        self.assertIsNone(s.decision().grade)
                        b.expect("post")
                    b.expect("review")
                    self.assertTrue(s.decision().complete)
                    self.assertEqual(b.spans("read"), [(0, b.target.blocks)])
                    for method in ("label", "clear", "write"):
                        self.assertEqual(len(b.spans(method)), 1)

    def test_pause_explains_a_counter_change_until_matching_path_evidence_arrives(self):
        from disktest.console import panel, status_rows
        for row, before in zip(CASES[6:], (126,142)):
            for changed in (False,True):
                with self.subTest(case=row["case"], changed=changed):
                    b = example(row,order=replace(ORDER,scratch=True))
                    s = b.session
                    b.health = replace(GOOD,non_medium=before)
                    b.expect("baseline label")
                    b.health = replace(GOOD,non_medium=before+int(changed))
                    b.expect("activity health")
                    if changed:
                        b.inject("path","busy")
                        b.expect("path")
                    b.expect("read clear write flush compare wear verify post")
                    change = "Non-medium counter  %d to %d" % (before,before+1)
                    if changed:
                        self.assertEqual(s.decision().missing,("path",))
                        self.assertTrue(control(s,Command.INTERRUPT))
                        saved = s.decision(), s.counter_change, dict(s.attempts)
                        rows = status_rows(s,b.now)
                        self.assertIn("Errors  0  Open issues  1",rows)
                        self.assertIn(change,rows)
                        self.assertIn("Path evidence  missing for this change",rows)
                        self.assertNotIn("Path evidence  matched",rows)
                        narrow = panel(s,b.now,width=24,unicode=False)
                        self.assertLessEqual(max(map(len,narrow.splitlines())),24)
                        self.assertIn("%d to %d" % (before,before+1)," ".join(narrow.split()))
                        self.assertEqual(saved,(s.decision(),s.counter_change,dict(s.attempts)))
                        self.assertTrue(control(s,Command.RESUME))
                        b.expect("wait path")
                        self.assertIsNone(s.decision().grade)
                        self.assertIn("Path evidence  matched",status_rows(s,b.now))
                        b.expect("post")
                    b.expect("review")
                    rows = status_rows(s,b.now)
                    self.assertEqual(s.decision().grade,"PASS")
                    self.assertNotIn("Path evidence  missing for this change",rows)
                    self.assertEqual(change in rows,changed)
                    self.assertEqual("Path evidence  matched" in rows,changed)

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
                    elif scenario == "recurrent":
                        # A22. The independent observations survive a healthy
                        # closing sample. There is no reason to repeat it.
                        self.assertEqual(s.decision().grade,"FAIL")
                        self.assertEqual(s.decision().failures,("recurrent-medium-fault",))
                        self.assertFalse(s.decision().complete)
                        self.assertIsNone(s.stop)
                        self.assertEqual(s.attempts["post"],1)
                        self.assertLess(s.proofs["verify"],s.proofs["post"])
                        self.assertEqual(s.choose(b.now).method,"review")
                        self.assertTrue(control(s,Command.EXIT))
                        self.assertEqual(s.decision().grade,"FAIL")
                    else:
                        self.assertEqual(scenario,"growth")
                        self.assertIsNone(s.decision().grade)
                        self.assertIn("media-growth",s.decision().missing)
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
