"""A16–A24. An observation may change a finding without settling an actor."""
from dataclasses import replace
from unittest import TestCase

from .bench import Bench, GOOD, HDD, Report
from .test_assessment import INCIDENT, GOOD as RECOVERED, counts
from .test_control_traces import ObservableActor, CASES, compare
from ..assessment import assess_remap, Capture, SurfaceEvidence


def pair(s):
    def capture(seq):
        observed = Capture(HDD, s.evidence_scope, seq, "sensor-%d" % seq, 0, 0)
        return SurfaceEvidence(observed, "medium-fault", (4, 5), "same-command")
    return capture(1), capture(2)


class Attribution(TestCase):
    def test_generic_mismatch_or_growth_invites_investigation(self):
        for method, report, reason in (
                ("compare", "mismatch", "comparison"),
                ("post", Report(HDD, "ok", replace(GOOD, media_errors=1)), "media-growth"),
                ("zero", Report(HDD, "fault", hole=(7, 8)), "unattributed-write")):
            b = Bench()
            b.admit()
            b.inject(method, report)
            for _ in range(22):
                if b.step() == "review":
                    break
            self.assertIsNone(b.session.decision().grade)
            self.assertIn(reason, b.session.decision().missing)

    def test_pending_interval_cannot_be_erased_by_last_report(self):
        series = RECOVERED[:4] + (counts(7, 100, pending=1),) + RECOVERED[4:]
        ordered = tuple(replace(v, capture=replace(v.capture, sequence=n, raw_id="src-%d" % n))
                        for n, v in enumerate(series, 3))
        self.assertEqual(assess_remap(INCIDENT, ordered).disposition, "unresolved")
        self.assertEqual(assess_remap(INCIDENT, RECOVERED).disposition, "recovered")

    def test_dual_observation_is_scoped_and_cannot_release_the_writer(self):
        actor = ObservableActor()
        actor.run("approved-zero-0:32")
        s, active = actor.session, actor.principal
        first, second = pair(s)
        for altered in (first, replace(second, operation="unresolved-io"),
                        replace(second, span=(6, 7)),
                        replace(second, capture=replace(second.capture, session="unrelated")),
                        replace(second, capture=replace(second.capture, target=replace(HDD, instance=42)))):
            with self.assertRaises(ValueError):
                s.observe_failure(active, first, altered, 0)
            self.assertIsNone(s.decision().grade)
        s.observe_failure(active, first, second, 0)
        self.assertEqual(s.decision().grade, "FAIL")
        self.assertIs(s.active, active)
        self.assertEqual(s.gaps(), ((0, 32),))
        self.assertEqual(s.choose(0).method, "settle")
        with self.assertRaises(ValueError):
            s.observe_failure(replace(active), first, second, 0)

    def test_no_response_exceptions(self):
        for name in ("established-fail", "end-uncertain", "late", "replaced"):
            with self.subTest(name=name):
                observed = ObservableActor().trace(e for e, _, _ in CASES[name])
                compare(name, observed)
