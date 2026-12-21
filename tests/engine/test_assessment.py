"""A17–A22. Synthetic settled receipts for one attributable remapped LBA."""
from dataclasses import replace
import unittest

from disktest.assessment import (Capture, CounterSample, RecoveryRule, RemapIncident,
                             SurfaceEvidence, assess_remap)
from .bench import HDD

LOCAL = (7, 8)
SCOPE = "whole-drive fixture, checked SMART field definitions and reset epoch"
SESSION = "fixture-order-revision-1"
GENERATION = "approved-content-2"


def capture(seq, t):
    return Capture(HDD, SESSION, seq, "observation-%d" % seq, t, t)


def surface(seq, t, method, span=LOCAL, generation=GENERATION):
    return SurfaceEvidence(capture(seq, t), method, span, generation)


def counts(seq, t, remapped=6, pending=0, uncorrected=3):
    return CounterSample(capture(seq, t), SCOPE, remapped, pending, uncorrected)


INCIDENT = RemapIncident(counts(1, 0, remapped=5, uncorrected=2),
                         surface(2, 5, "medium-fault"))
GOOD = (
    surface(3, 10, "persisted-repair"),
    surface(4, 11, "independent-match"),
    counts(5, 12),
    surface(6, 20, "clean-read", (0, 16)),
    surface(7, 1811, "independent-match"),
    surface(8, 7010, "clean-read", (16, 32)),
    surface(9, 7211, "independent-match"),
    counts(10, 7212),
)


class RecoveredRemap(unittest.TestCase):
    def test_isolated_remap_has_complete_recovery_and_no_drive_verdict(self):
        assessment = assess_remap(INCIDENT, GOOD)
        self.assertEqual(assessment.disposition, "recovered")
        self.assertEqual(assessment.evidence, tuple(range(1, 11)))
        self.assertFalse(assessment.missing)

    def test_each_material_receipt_is_required(self):
        for i in range(len(GOOD)):
            with self.subTest(omitted=GOOD[i].capture.sequence):
                self.assertEqual(assess_remap(INCIDENT, GOOD[:i] + GOOD[i+1:]).disposition,
                                 "unresolved")

    def test_successful_repair_alone_cannot_resolve_remap(self):
        self.assertEqual(assess_remap(INCIDENT, GOOD[:3]).disposition, "unresolved")

    def test_delayed_match_must_start_after_threshold(self):
        received_late = replace(GOOD[-2], capture=replace(GOOD[-2].capture, started=7210))
        self.assertEqual(assess_remap(INCIDENT, GOOD[:-2] + (received_late, GOOD[-1])).disposition,
                         "unresolved")

    def test_timing_can_change_for_a_reviewed_trial(self):
        shortened = RecoveryRule(delays=(30,), require_full_read=False)
        assessment = assess_remap(INCIDENT, GOOD[:4] + (surface(7, 41, "independent-match"),
                                                       counts(8, 42)), rule=shortened)
        self.assertEqual(assessment.disposition, "recovered")
        for delays in ((), (False,), (0,), (30, 30), (30, 29)):
            with self.subTest(delays=delays), self.assertRaises(ValueError):
                RecoveryRule(delays=delays)

    def test_cannot_use_a_repeated_capture_or_unrelated_scope(self):
        last = GOOD[-1]
        for bad in (replace(last, domain="controller-wide different epoch"),
                    replace(last, capture=replace(last.capture, raw_id=GOOD[2].capture.raw_id)),
                    replace(last, capture=replace(last.capture, session="old approved order")),
                    replace(last, capture=replace(last.capture, target=replace(HDD, instance=2)))):
            with self.subTest(bad=bad):
                self.assertEqual(assess_remap(INCIDENT, GOOD[:-1]+(bad,)).disposition, "unresolved")

    def test_missing_or_regressed_or_pending_health_cannot_clear_remap(self):
        for bad in (counts(10, 7212, remapped=4), counts(10, 7212, uncorrected=1),
                    counts(10, 7212, pending=1), counts(10, 7212, remapped=None),
                    counts(10, 7212, remapped=True)):
            with self.subTest(bad=bad):
                self.assertEqual(assess_remap(INCIDENT, GOOD[:-1]+(bad,)).disposition, "unresolved")

    def test_aggregate_growth_does_not_prove_an_address_or_a_drive_failure(self):
        for span in (None, (7, 9)):
            incident = replace(INCIDENT, initial=replace(INCIDENT.initial, span=span))
            self.assertEqual(assess_remap(incident, GOOD).disposition, "unresolved")
        changes = list(GOOD)
        changes[2] = counts(5, 12, remapped=7)
        changes[-1] = counts(10, 7212, remapped=7)
        self.assertEqual(assess_remap(INCIDENT, changes).disposition, "unresolved")

    def test_comparison_scope_holes_and_stale_content_keep_it_open(self):
        for original, bad in ((8, surface(8, 7010, "clean-read", (17, 32))),
                              (4, surface(4, 11, "independent-match", generation="old")),
                              (4, surface(4, 11, "independent-match", (8, 9))),
                              (9, surface(9, 7211, "independent-match", (6, 7)))):
            with self.subTest(seq=original):
                items = tuple(bad if item.capture.sequence == original else item for item in GOOD)
                self.assertEqual(assess_remap(INCIDENT, items).disposition, "unresolved")

    def test_any_possible_overlapping_rewrite_revokes_old_recovery(self):
        additional = (surface(11, 7300, "possible-write"), counts(12, 7310))
        self.assertEqual(assess_remap(INCIDENT, GOOD+additional).disposition, "unresolved")

    def test_closing_health_must_be_after_latest_observed_evidence(self):
        self.assertEqual(assess_remap(INCIDENT, GOOD+(surface(11, 7301, "clean-read", (0, 32)),))
                         .disposition, "unresolved")

    def test_recurrent_attributed_fault_is_retained_through_healthy_summary(self):
        relapse = (surface(11, 8000, "medium-fault"), counts(12, 8001))
        assessment = assess_remap(INCIDENT, GOOD+relapse)
        self.assertEqual(assessment.disposition, "rejected")
        self.assertEqual(assessment.reason, "recurrent-medium-fault")
        self.assertIn(11, assessment.evidence)

    def test_increasing_comparable_trend_rejects_but_later_reset_does_not_clear(self):
        for growth in (counts(11, 8000, remapped=7), counts(11, 8000, uncorrected=4)):
            assessment = assess_remap(INCIDENT, GOOD+(growth, counts(12, 8001)))
            self.assertEqual(assessment.disposition, "rejected")
            self.assertEqual(assessment.reason, "post-repair-media-growth")
            self.assertIn(11, assessment.evidence)

    def test_ambiguous_recurrence_reopens_without_rejecting(self):
        failed = (surface(11, 8000, "unresolved-io"), counts(12, 8001))
        self.assertEqual(assess_remap(INCIDENT, GOOD+failed).disposition, "unresolved")

    def test_same_initial_fault_can_be_repeated_to_localise_before_repair(self):
        incident = RemapIncident(INCIDENT.before, replace(INCIDENT.initial, capture=capture(2, 3)))
        repeated = surface(3, 4, "medium-fault")
        later = tuple(replace(e, capture=replace(e.capture, sequence=e.capture.sequence+1))
                      for e in GOOD)
        # Give the original repair a fresh observation identifier too.
        later = (replace(later[0], capture=replace(later[0].capture, raw_id="repair")),)+later[1:]
        self.assertEqual(assess_remap(incident, (repeated,)+later).disposition, "recovered")

    def test_initial_delay_lateness_cannot_collapse_two_checks_into_one_window(self):
        same_window = (surface(6, 20, "clean-read", (0, 32)),
                       surface(7, 7211, "independent-match"),
                       surface(8, 7211, "independent-match"), counts(9, 7212))
        self.assertEqual(assess_remap(INCIDENT, GOOD[:3]+same_window).disposition, "unresolved")

    def test_second_authorised_repair_does_not_erase_proven_deterioration(self):
        more = (surface(11, 7300, "persisted-repair"), surface(12, 7301, "independent-match"),
                counts(13, 7302, uncorrected=4))
        self.assertEqual(assess_remap(INCIDENT, GOOD+more).disposition, "rejected")

    def test_new_localisation_is_separate_work(self):
        neighbor = surface(11, 7300, "medium-fault", (8, 9))
        verdict = assess_remap(INCIDENT, GOOD+(neighbor,))
        self.assertEqual(verdict.disposition, "unresolved")
        self.assertEqual(verdict.reason, "new-medium-fault")
