"""A16–A24. An observation may change a finding without settling an actor."""
from dataclasses import replace
from unittest import TestCase

from .bench import Bench, GOOD, HDD, Report
from .test_assessment import INCIDENT, GOOD as RECOVERED, counts
from .test_control_traces import ObservableActor, CASES, compare, pair
from disktest.assessment import assess_remap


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
                if b.session.choose(b.now).method == "reconcile" or b.step() == "review":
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

    def test_live_incident_blocks_then_recovers_then_reopens_on_recurrence(self):
        from .test_assessment import surface
        b = Bench()
        b.admit()
        b.expect("baseline write flush compare zero flush verify")
        s = b.session
        def bound(item):
            return replace(item, capture=replace(item.capture, session=s.evidence_scope))
        incident = replace(INCIDENT, before=bound(INCIDENT.before), initial=bound(INCIDENT.initial))
        evidence = tuple(map(bound, RECOVERED))
        active = s.launch(s.choose(0), HDD, 0)
        self.assertEqual(s.observe_remap(incident, evidence[:3], 12).disposition, "unresolved")
        s.settle(active, Report(HDD, "ok", GOOD), 12)
        self.assertIn("final health", s.decision().missing)
        self.assertIsNone(s.decision().grade)
        with self.assertRaises(ValueError):
            s.observe_remap(incident, evidence[1:], 7212)
        self.assertEqual(s.observe_remap(incident, evidence, 7212).disposition, "recovered")
        b.now = 7212
        b.expect("post review")
        self.assertEqual(s.decision().grade, "PASS")
        relapse = evidence + (bound(surface(11, 8000, "medium-fault")),)
        self.assertEqual(s.observe_remap(incident, relapse, 8000).disposition, "rejected")
        self.assertEqual(s.decision().grade, "FAIL")
        self.assertIn("final health", s.decision().missing)
