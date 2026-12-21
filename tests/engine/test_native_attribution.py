"""A02/A16–A18. Observe decoded responses separately from controller strings."""
from dataclasses import replace
from unittest import TestCase

from .bench import Bench, HDD, SSD, Report
from .test_control_traces import pair
from .test_sas_sense import fixed, descriptor, information
from disktest.assessment import Capture
from disktest.controls import Command, ControlRequest
from disktest.sas_sense import CommandScope


def fault(s, number, address, *, frame=None, lun=3, returned=None, status=True):
    from disktest.sas_sense import read_observation
    target = s.plan.target
    observed = Capture(target, s.evidence_scope, number, "raw-%d" % number, s.clock, s.clock)
    issued = CommandScope(target.identity, lun, target.instance, number, 0, 0x88, (0, target.blocks))
    return read_observation(fixed(info=address) if frame is None else frame, issued,
                            issued if returned is None else returned, observed,
                            lun=3, check_condition=status, generation="read-image")


class NativeAttribution(TestCase):
    def test_keyword_with_no_supporting_observation_is_not_a_verdict(self):
        b = Bench(SSD)
        b.admit()
        b.expect("baseline")
        b.inject("read", Report(SSD, "medium", hole=(31, 32)))
        b.expect("read")
        self.assertIsNone(b.session.decision().grade)
        self.assertIn("unconfirmed-medium", b.session.decision().missing)
        self.assertEqual(b.session.choose(0).method, "localise")
        self.assertEqual(b.session.gaps(), ((31, 32),))
        for _ in range(20):
            if b.step() == "review":
                break
        self.assertIsNone(b.session.decision().grade)

    def test_fixed_and_descriptor_agree_only_on_matched_commands(self):
        b = Bench(SSD)
        b.admit()
        b.expect("baseline")
        s = b.session
        active = s.launch(s.choose(0), SSD, 0)
        first = fault(s, 1, 31)
        for bad in (dict(lun=4), dict(status=1), dict(frame=fixed(info=31, code=0xF1)),
                    dict(frame=fixed(info=31)[:-1]), dict(frame=fixed(info=32)),
                    dict(returned=CommandScope(SSD.identity, 3, 1, 1, 0, 0x88, (0, 32)))):
            self.assertIsNone(fault(s, 2, 31, **bad))
        with self.assertRaises(ValueError):
            s.observe_failure(active, first, fault(s, 2, 30), 0)
        second = fault(s, 2, 31, frame=descriptor(body=information(31)))
        s.observe_failure(active, first, second, 0)
        self.assertIs(s.active, active)
        s.settle(active, Report(SSD, "medium", hole=(31, 32)), 0)
        self.assertEqual(s.decision().failures, ("recurrent-medium-fault",))
        self.assertNotIn("unconfirmed-medium", s.decision().missing)
        self.assertEqual(s.choose(0).method, "localise")

    def test_identical_reapproval_cannot_reuse_old_capture_pair(self):
        b = Bench()
        b.admit()
        s = b.session
        b.expect("baseline write flush compare")
        older = pair(s)
        self.assertTrue(s.control(ControlRequest(s.control_revision, None, Command.END)))
        b.expect("verify post review")
        self.assertTrue(s.control(ControlRequest(s.control_revision, None, Command.REOPEN)))
        s.approve_reopen(s.preview_reopen())
        t = s.launch(s.choose(0), HDD, 0)
        with self.assertRaises(ValueError):
            s.observe_failure(t, *older, 0)
        self.assertIsNone(s.decision().grade)
        s.observe_failure(t, *pair(s), 0)
        self.assertEqual(s.decision().grade, "FAIL")

    def test_unconfirmed_write_can_be_disproved_only_by_its_own_receipt(self):
        from disktest.controls import Effect, EffectReceipt
        b = Bench()
        b.admit()
        b.expect("baseline write flush compare")
        s = b.session
        t = s.launch(s.choose(0), HDD, 0)
        s.settle(t, Report(HDD, "fault", hole=(4, 5)), 0)
        with self.assertRaises(PermissionError):
            s.resolve_effect(EffectReceipt(replace(t), HDD, True, Effect.ABSENT, "unrelated"))
        self.assertIn("unattributed-write", s.decision().missing)
        s.resolve_effect(EffectReceipt(t, HDD, True, Effect.ABSENT, "proved-no-submission"))
        b.expect("wait zero flush verify post review")
        self.assertIn("unattributed-write", s.resolutions)
        self.assertEqual(s.decision().grade, "PASS")
