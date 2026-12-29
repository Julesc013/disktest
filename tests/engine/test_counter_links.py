"""A17–A20/A28. Only a witnessed native change can match a recovery trial."""
from dataclasses import replace
from tempfile import TemporaryDirectory
from unittest import TestCase

from .bench import Bench, GOOD, HDD, Report
from .test_assessment import GOOD as TRIAL, INCIDENT, counts, surface
from .test_guarded_dispatch import scope
from . import test_review_history
from disktest.binding import guard
from disktest.evidence import new_journal, replay


def bind(session, item):
    return replace(item, capture=replace(item.capture, session=session.evidence_scope,
                                         target=session.plan.target))


def trial(session):
    return (replace(INCIDENT, before=bind(session, INCIDENT.before), initial=bind(session, INCIDENT.initial)),
            tuple(bind(session, item) for item in TRIAL))


def report(session, sample):
    return Report(session.plan.target, "ok", replace(GOOD, media_errors=sample.uncorrected), counters=sample)


class CounterLinks(TestCase):
    def start(self, alter=lambda sample: sample):
        b = Bench()
        b.admit()
        s = b.session
        incident, series = trial(s)
        b.inject("baseline", report(s, incident.before))
        b.expect("baseline write flush compare zero flush verify")
        b.now = 12
        first = alter(series[2])
        b.inject("post", report(s, first) if first else Report(HDD, "ok", replace(GOOD, media_errors=3)))
        b.expect("post")
        self.assertIsNone(s.decision().grade)
        return b, s, incident, series

    def test_discharge_requires_original_change_then_a_fresh_closing_reading(self):
        b, s, incident, series = self.start()
        self.assertIn("media-growth", s.decision().missing)
        s.observe_remap(incident, series[:3], 12)
        self.assertIn("media-growth", s.decision().missing)
        s.observe_remap(incident, series, 7212)
        self.assertIn("media-growth", s.resolutions)
        self.assertEqual(s.baseline.media_errors, 2)
        self.assertIn("final health", s.decision().missing)
        b.now = 7213
        b.inject("post", report(s, bind(s, counts(11, b.now))))
        b.expect("post review")
        self.assertEqual(s.decision().grade, "PASS")
        self.assertEqual(s.observe_remap(incident, series + (bind(s, surface(12, 8000, "medium-fault")),),
                                         8000).disposition, "rejected")
        self.assertEqual(s.decision().grade, "FAIL")

    def test_equal_scalar_is_insufficient_and_unmatched_evidence_survives(self):
        for alter in (lambda v: None, lambda v: replace(v, capture=replace(v.capture, raw_id="elsewhere")),
                      lambda v: replace(v, domain="new-epoch"), lambda v: replace(v, pending=1),
                      lambda v: replace(v, remapped=7), lambda v: replace(v, remapped=True)):
            with self.subTest(alter=alter):
                b, s, incident, series = self.start(alter)
                s.observe_remap(incident, series, 7212)
                b.now = 7213
                b.inject("post", report(s, bind(s, counts(11, b.now))))
                b.expect("post")
                self.assertIsNone(s.decision().grade)
                self.assertNotIn("media-growth", s.resolutions)

    def test_growth_reset_pending_or_cached_closure_never_certifies_stability(self):
        for update in (counts(11, 7213, remapped=7), counts(11, 7213, uncorrected=4),
                       counts(11, 7213, pending=1), counts(11, 7213, remapped=5),
                       counts(11, 7213, uncorrected=2), TRIAL[-1],
                       replace(counts(11, 7213), domain="new-domain"),
                       replace(counts(11, 7213), capture=replace(counts(11, 7213).capture,
                                                              raw_id=TRIAL[2].capture.raw_id))):
            with self.subTest(update=update):
                b, s, incident, series = self.start()
                s.observe_remap(incident, series, 7212)
                b.now = 7213
                b.inject("post", report(s, bind(s, update)))
                b.expect("post")
                self.assertIsNone(s.decision().grade)
                self.assertFalse(s.failures)

    def test_new_pending_or_remapped_alone_at_constant_error_count_blocks_pass(self):
        for update in (counts(2, 2, remapped=5, pending=1, uncorrected=2),
                       counts(2, 2, remapped=6, uncorrected=2)):
            b = Bench()
            b.admit()
            s = b.session
            b.inject("baseline", report(s, bind(s, INCIDENT.before)))
            b.expect("baseline write flush compare zero flush verify")
            b.now = 2
            b.inject("post", report(s, bind(s, update)))
            b.expect("post")
            self.assertIsNone(s.decision().grade)
            self.assertFalse(s.failures)

    def test_counter_only_change_is_visible_in_the_final_assessment(self):
        from disktest.echo import _summary
        for remapped, pending, expected in ((5, 1, "Pending 0 -> 1"), (6, 0, "Remapped 5 -> 6"),
                                             (5, 0, "No change in reported counters")):
            live = scope()
            with self.subTest(change=expected), TemporaryDirectory() as root, new_journal(root) as store, \
                    guard(root, lambda: live) as held:
                b = test_review_history.ReviewHistory().start(store, held)
                s = b.session
                b.inject("baseline", report(s, bind(s, counts(1, 0, remapped=5, uncorrected=0))))
                b.expect("baseline write flush compare zero flush verify")
                last = counts(2, 0, remapped=remapped, pending=pending, uncorrected=0)
                b.inject("post", report(s, bind(s, last)))
                b.expect("post")
                row = replay(root, s.journal_witness).history.review
                fields = {line.key.strip(): line.text for line in _summary(s, row)}
                self.assertIn(expected, fields["Health change"])
                if remapped == 6 or pending:
                    self.assertNotIn("No change", fields["Health change"])
                    self.assertIsNone(s.decision().grade)
                else:
                    self.assertEqual(s.decision().grade, "PASS")

    def test_private_review_links_the_native_source_even_with_operator_output_off(self):
        live = scope()
        with TemporaryDirectory() as root, new_journal(root) as store, guard(root, lambda: live) as held:
            b = test_review_history.ReviewHistory().start(store, held)
            s = b.session
            reading = bind(s, counts(1, 0, uncorrected=0))
            b.inject("baseline", report(s, reading))
            b.expect("baseline write flush compare zero flush verify")
            reading = bind(s, counts(2, 0, uncorrected=0))
            b.inject("post", report(s, reading))
            b.expect("post review")
            row = replay(root, s.journal_witness).history.review
            self.assertEqual(row.decision.grade, "PASS")
            self.assertEqual(row.counter.raw_id, reading.capture.raw_id)
            self.assertEqual(row.counter.domain, reading.domain)
            self.assertEqual(row.counter.remapped, reading.remapped)
