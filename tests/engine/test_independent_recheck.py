"""Recheck f01d7f3f at the final binding, launch and recovery boundaries."""
from contextlib import redirect_stdout
from dataclasses import replace
from io import StringIO
import signal
from unittest import TestCase
from unittest.mock import patch

from disktest.simulation import rehearse
from .bench import Bench, ORDER, SSD, Report
from .test_continuity import finish, revise, request
from .test_file_workloads import exercise, report
from .test_health_provider import begin
from disktest.controls import Command, EffectReceipt, Effect
from disktest.evidence import _Journal, replay
from disktest.operator_io import Output


class Recheck(TestCase):
    def test_health_binding_cannot_be_retargeted_or_bypassed(self):
        for key, value in (("route", None), ("namespaced", False), ("attributes", 3), ("domain", "old")):
            with self.subTest(field=key):
                b, channel = begin("nvme")
                with self.assertRaises(AttributeError):
                    setattr(channel, key, value if value is not None else replace(channel.route, unit=9))
        b, channel = begin("nvme")
        b.expect("baseline")
        self.assertIsNone(b.session.baseline)
        self.assertEqual(b.session.choose(0).method, "wait")
        control = Bench(SSD)
        control.admit()
        self.assertEqual(finish(control), "PASS")

    def test_cancel_after_sync_refuses_elective_label_and_preserves_obligatory_clear(self):
        original = _Journal.intent
        for interrupt in ("label", "clear", None):
            seen = []
            def record(store, intent):
                witness = original(store, intent)
                seen.append(intent.method)
                if intent.method == interrupt:
                    signal.raise_signal(signal.SIGINT)
                return witness
            out = StringIO()
            with self.subTest(method=interrupt), patch.object(_Journal, "intent", record), redirect_stdout(StringIO()):
                result = rehearse.exercise("read", report_to=out, fixture="hpe-ssd")
                self.assertEqual(result, 3 if interrupt else 0)
                if interrupt == "label":
                    self.assertEqual(seen, ["label"])
                    self.assertIn("Effect  #2 absent", out.getvalue())
                    self.assertNotIn("Observed scratch metadata  68608", out.getvalue())
                else:
                    self.assertEqual(seen, ["label", "clear"] if interrupt else ["label", "clear", "write"])
                    self.assertIn("Observed scratch metadata  68608", out.getvalue())

    def test_check_path_identity_at_dispatch_settlement_and_after_evidence_replay(self):
        for point in ("dispatch", "receive", "replay", None):
            with self.subTest(point=point), exercise("write") as (s, worker, root, file):
                screen = StringIO()
                s.output = Output("normal", screen, "none", None)
                old = file.path.with_name("old")
                def swap():
                    file.path.rename(old)
                    file.path.write_bytes(b"q"*file.capacity)
                    file.path.chmod(0o600)
                verify = s.journal.verify_final
                def verify_then_swap(witness):
                    verify(witness)
                    if point == "replay":
                        swap()
                try:
                    with patch.object(s.journal, "verify_final", verify_then_swap):
                        for _ in range(24):
                            action = s.choose(0)
                            if action.method == "review" or s.lost:
                                break
                            if action.method == "post" and point == "dispatch":
                                swap()
                                with self.assertRaises(PermissionError):
                                    s.launch(action, s.plan.target, 0)
                                break
                            t = s.launch(action, s.plan.target, 0)
                            if action.method == "post" and point == "receive":
                                swap()
                            s.settle(t, report(s, worker, t), 0)
                    self.assertEqual(s.lost, bool(point))
                    self.assertEqual(s.decision().grade, None if point else "PASS")
                    s.output.finish()
                    self.assertEqual("Result                PASS" in screen.getvalue(), not point)
                    record = replay(root, s.journal_witness)
                    self.assertTrue(record.verified)
                    self.assertEqual(record.history.review.decision, s.decision())
                finally:
                    if old.exists():
                        file.path.unlink()
                        old.rename(file.path)

    def test_reconciled_discard_and_observed_discard_both_allow_only_safe_closure(self):
        for effect in ("complete", "reconciled", "absent"):
            with self.subTest(effect=effect):
                b = Bench(SSD)
                order = replace(ORDER, discard=True)
                b.admit(order)
                s = b.session
                b.expect("baseline read write flush compare wear")
                if effect == "complete":
                    b.expect("discard")
                t = s.launch(s.choose(0), SSD, 0)
                if effect == "reconciled":
                    b.perform(t.action)
                s.settle(t, Report(None, "lost"), 0)
                back = replace(SSD, instance=2)
                s.settle(s.launch(s.choose(1), back, 1), Report(back, "ok"), 1)
                s.observe_return(back, actor_settled=True)
                if effect != "complete":
                    settled = Effect.ABSENT if effect == "absent" else Effect.COMPLETE
                    s.resolve_effect(EffectReceipt(t, back, True, settled, "separate witness"))
                candidate = revise(back, order)
                s.approve_return(s.preview_return(candidate), back)
                new = Bench(back)
                new.session, new.plan, new.order, new.now, new.allow = s, candidate, order, 1, True
                self.assertEqual(finish(new), "PASS" if effect == "absent" else None)
                self.assertEqual(len(new.spans("discard")) + len(b.spans("discard")), 1)
                if effect != "absent":
                    self.assertFalse(new.spans("write"))
                    self.assertFalse(request(s, Command.REOPEN))
                self.assertTrue(request(s, Command.EXIT))

    def test_only_an_overlapping_later_sample_restarts_stability(self):
        for lo in (0, 1):
            with self.subTest(start=lo):
                b = Bench(SSD)
                b.admit()
                b.inject("read", Report(SSD, "fault", hole=(lo, lo+2)))
                b.expect("baseline read read read write flush compare")
                b.now = 10
                self.assertEqual(finish(b), "PASS")
                self.assertEqual(b.now, 12 if lo == 0 else 10)

    def test_verified_blank_after_zero_is_an_expected_transition(self):
        from .bench import HDD
        for initial in (False, True):
            with self.subTest(label=initial):
                b = Bench()
                b.layout = initial
                b.admit()
                self.assertEqual(finish(b), "PASS")
                s = b.session
                self.assertTrue(request(s, Command.REOPEN))
                b.order = replace(ORDER, long_step="write")
                b.plan = revise(HDD, b.order)
                s.approve_reopen(s.preview_reopen(b.plan))
                self.assertEqual(finish(b), "PASS")
                self.assertEqual(b.spans("zero"), [(0, 32)])

    def test_an_epoch_change_cannot_normalise_a_wear_reset(self):
        from .bench import RULES
        from .test_health_provider import acquire, log
        from disktest.health_provider import Channel
        b, ch = begin("nvme")
        s = b.session
        acquire(b, ch, log(90))
        b.expect("read write flush compare")
        acquire(b, ch, log(90))
        b.expect("verify")
        acquire(b, ch, log(90))
        b.expect("review")
        self.assertTrue(request(s, Command.REOPEN))
        s.approve_reopen(s.preview_reopen(revise(SSD, ORDER, RULES.replace("64", "65"))))
        ch = Channel(s, replace(ch.route, epoch="power-epoch-2"), per_namespace=True)
        acquire(b, ch, log(0))
        self.assertIn("wear-regression", s.decision().missing)

    def test_activity_cannot_use_another_lun_or_an_edited_idle_receipt(self):
        from .test_health_provider import acquire, scsi
        from .test_sas_activity import ACTIVE, observation, page
        from disktest.sas_activity import activity
        for fault in ("edited", "other", "bare", None):
            with self.subTest(fault=fault):
                b, ch = begin("sas")
                s = b.session
                acquire(b, ch, scsi(10))
                b.expect("label")
                t = s.launch(s.choose(0), SSD, 0)
                raw = page(ACTIVE) if fault in ("edited", "bare") else page()
                lun = 9 if fault == "other" else 3
                sample = replace(observation(s, 2, raw, at=0), lun=lun)
                reply = activity(s, t, sample, lun=lun, now=0)
                if fault in ("edited", "bare"):
                    with self.assertRaises(PermissionError):
                        s.settle(t, replace(reply, result="ok") if fault == "edited" else Report(SSD, "ok"), 0)
                s.settle(t, reply, 0)
                self.assertEqual(s.choose(0).method, "wait" if fault else "health")

    def test_cannot_retarget_an_active_diagnostic(self):
        from .test_sas_activity import ACTIVE, OLD, observation, page, SasActivity
        b, t, run = SasActivity().begin()
        active = observation(b.session, 2, page(ACTIVE, OLD), quiet=False)
        b.session.settle(t, run.poll(active, now=2), 2)
        with self.assertRaises(AttributeError):
            run.lun = 9

    def test_discard_is_irreversible_even_across_repeated_amendments(self):
        for already in (False, True):
            with self.subTest(already=already):
                b = Bench(SSD)
                b.admit(replace(ORDER, discard=already))
                self.assertEqual(finish(b), "PASS")
                s = b.session
                self.assertTrue(request(s, Command.REOPEN))
                if already:
                    with self.assertRaises(PermissionError):
                        s.preview_reopen(revise(SSD, ORDER))
                    self.assertTrue(request(s, Command.DECLINE))
                    self.assertTrue(request(s, Command.REOPEN))
                b.order = replace(ORDER, discard=True)
                b.plan = revise(SSD, b.order)
                s.approve_reopen(s.preview_reopen(b.plan))
                self.assertEqual(finish(b), "PASS")
                self.assertEqual(len(b.spans("discard")), 1)
                self.assertEqual(len(b.spans("read")), 1)
                # Even a missing proof must not renew permission to deallocate.
                s.proofs.pop("discard")
                self.assertIsNone(s.decision().grade)
                self.assertNotEqual(s.choose(b.now).method, "discard")
