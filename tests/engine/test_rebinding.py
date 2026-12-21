"""A04/A05/A14/A28. Never reuse the former open object or approve a stale return."""
from dataclasses import replace
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from .bench import GOOD, ORDER, RULES, Bench
from .test_guarded_dispatch import scope, intake, DISK
from disktest.binding import guard
from disktest.controls import EffectReceipt, Effect
from disktest.evidence import JournalUncertain, new_journal, replay
from disktest.model import Report
from disktest.policy import plan
from disktest.topology import Use


class Rebinding(TestCase):
    def test_replacement_requires_new_open_handle_and_current_lease(self):
        original = scope()
        live = replace(DISK, instance=10)
        graph = original.graph
        current = replace(graph, blocks=(replace(graph.blocks[0], instance=10),)+graph.blocks[1:])
        returned = replace(original, graph=current, target=live, handle=object())
        actual = [returned]
        with TemporaryDirectory() as root, new_journal(root) as store:
            with guard(root, lambda: original) as prior:
                ui = intake(journal=store, session_id="bound-return", binding=prior)
                ui.answer("approve")
                s = ui.session
                s.settle(s.launch(s.choose(0), DISK, 0), Report(DISK, "ok", GOOD), 0)
                ticket = s.launch(s.choose(0), DISK, 0)
                s.settle(ticket, Report(None, "lost"), 0)
                s.settle(s.launch(s.choose(1), live, 1), Report(live, "ok"), 1)
            with self.assertRaises(PermissionError):
                s.observe_return(live, actor_settled=True)
            for incompatible in (replace(returned, namespace="lun-2"), replace(returned, handle=original.handle)):
                with guard(root, lambda: incompatible) as offered, self.assertRaises(PermissionError):
                    s.observe_return(live, actor_settled=True, binding=offered)
            with guard(root, lambda: actual[0]) as held, TemporaryDirectory() as fresh, new_journal(fresh) as new:
                s.observe_return(live, actor_settled=True, binding=held)
                receipt = EffectReceipt(ticket, live, True, Effect.ABSENT, "no-submit")
                with patch("os.fsync", side_effect=OSError("no ack")), self.assertRaises(JournalUncertain):
                    s.resolve_effect(receipt)
                s.recover_journal(new, None, live, 2, source=root)
                self.assertFalse(s.approved)
                self.assertEqual(s.surface.write_budget, 1)
                candidate = plan(live, ORDER, RULES)
                preview = s.preview_return(candidate)
                actual[0] = replace(returned, graph=replace(current, uses=(Use(returned.device, "mount"),)))
                with self.assertRaises(PermissionError):
                    s.approve_return(preview, live)
                self.assertFalse(s.approved)
                actual[0] = returned
                with self.assertRaises(PermissionError):
                    s.approve_return(preview, live)
                s.approve_return(s.preview_return(candidate), live)
                b = Bench(live)
                b.session, b.plan, b.allow, b.order, b.now = s, candidate, True, ORDER, 2
                b.expect("baseline write flush compare zero flush verify post review")
                self.assertIs(s.binding, held)
                self.assertEqual(s.decision().grade, "PASS")
                state = replay(fresh, s.journal_witness, collect=False).history
                self.assertEqual(state.review.decision, s.decision())
                self.assertEqual(state.sample_bytes, 512)
                self.assertEqual(state.last.generation, 10)
                self.assertEqual(state.last.revision, 2)

    def test_stale_non_effect_health_cannot_enter_a_new_review_when_the_lease_is_lost(self):
        live = scope()
        observed = [live]
        with TemporaryDirectory() as root, new_journal(root) as store, guard(root, lambda: observed[0]) as held:
            ui = intake(journal=store, session_id="changed-at-post", binding=held)
            ui.answer("approve")
            b = Bench(DISK)
            s = b.session = ui.session
            b.plan, b.order, b.allow = ui.preview, ORDER, True
            b.expect("baseline write flush compare zero flush verify")
            t = s.launch(s.choose(0), DISK, 0)
            observed[0] = replace(live, handle=object())
            s.settle(t, Report(DISK, "ok", GOOD), 0)
            self.assertIsNone(s.decision().grade)
            self.assertTrue(s.lost)
            self.assertFalse(s.approved)
            self.assertNotIn("post", s.proofs)
            self.assertNotEqual(replay(root, s.journal_witness).history.review.decision.grade, "PASS")
