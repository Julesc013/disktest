"""W14-02/04, A12/A17–A20/A28. Only witnessed native receipts count."""
from dataclasses import replace
from unittest import TestCase

from .test_health_provider import begin, acquire, log
from . import test_sas_activity as sas
from .bench import SSD, Report
from ..assessment import Capture
from ..health_provider import Channel, Frame
from ..model import SelfTestOutcome, SelfTestReceipt
from ..sas_activity import ExtendedRun


def post(used=50):
    b, channel = begin("nvme")
    first = acquire(b, channel, log(used))
    b.expect("read write flush compare")
    acquire(b, channel, log(used))
    b.expect("verify")
    return b, channel, first


class AcquisitionOwner(TestCase):
    def test_final_value_cannot_be_altered_or_backdated(self):
        for fault in ("edited", "future", "clean"):
            with self.subTest(fault=fault):
                b, channel, _ = post()
                s = b.session
                t = s.launch(s.choose(0), SSD, 0)
                capture = Capture(SSD, s.evidence_scope, t.sequence, "final", 10, 50)
                r = channel.receive(Frame(channel.route, capture, t, log(100 if fault == "edited" else 50),
                                          path_count=10), now=50)
                if fault == "edited":
                    with self.assertRaises(PermissionError):
                        s.settle(t, replace(r, health=replace(r.health, life_used=15)), 50)
                if fault == "future":
                    with self.assertRaises((PermissionError, ValueError)):
                        s.settle(t, r, 0)
                self.assertIs(s.active, t)
                s.settle(t, r, 50)
                self.assertEqual(s.decision().grade, "FAIL" if fault == "edited" else "PASS")

    def test_replacing_the_channel_cannot_reset_identity_sequence_or_timing(self):
        for seq, raw, ok in ((1, "raw-1", False), (1, "new", False), (15, "raw-1", False), (15, "new", True)):
            with self.subTest(seq=seq, raw=raw):
                b, channel, _ = post()
                s = b.session
                current = Channel(s, channel.route, per_namespace=True)
                r = acquire(b, current, log(51), capture=Capture(SSD, s.evidence_scope, seq, raw, 0, 0))
                self.assertEqual(r.result == "ok", ok)
                self.assertEqual(s.decision().grade, "PASS" if ok else None)

    def test_forged_digest_and_regressed_endurance_cannot_clear_health(self):
        for fault in ("regression", "unissued", "steady"):
            with self.subTest(fault=fault):
                b, channel, first = post(90)
                s = b.session
                if fault == "unissued":
                    t = s.launch(s.choose(0), SSD, 0)
                    s.settle(t, replace(first, captured_for=t, health=replace(first.health, observation="f"*64)), 0)
                else:
                    acquire(b, channel, log(0 if fault == "regression" else 90))
                self.assertEqual(s.decision().grade, "PASS" if fault == "steady" else None)

    def test_one_firmware_owner_must_observe_quiescence(self):
        for fault in ("duplicate", "injected", "normal"):
            with self.subTest(fault=fault):
                b, t, run = sas.SasActivity().begin()
                s = b.session
                active = sas.observation(s, 2, sas.page(sas.ACTIVE, sas.OLD), quiet=False)
                s.settle(t, run.poll(active, now=2), 2)
                if fault == "injected":
                    with self.assertRaises(PermissionError):
                        s.settle(t, Report(b.target, "ok", self_test=SelfTestReceipt(t, SelfTestOutcome.PASSED)), 2)
                if fault == "duplicate":
                    with self.assertRaises(PermissionError):
                        ExtendedRun(s, t, sas.observation(s, 1, sas.page(sas.OLD), at=0), lun=3, accepted=True)
                self.assertIs(s.active, t)
                done = run.poll(sas.observation(s, 3, sas.page(sas.DONE, sas.OLD)), now=3)
                s.settle(t, done, 3)
                b.now = 3
                b.expect("verify post review")
                self.assertEqual(s.decision().grade, "PASS")
