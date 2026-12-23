"""A04–A06/A13/A14/A28. Revalidate the opened scope after durable intent."""
from dataclasses import replace
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from .bench import Bench, GOOD, HDD, ORDER, RULES, Report
from . import test_topology
from disktest.evidence import JournalUncertain, new_journal, replay
from disktest.intake import Intake
from disktest.records import Preview, Review
from disktest.model import SelfTestOutcome, SelfTestReceipt
from disktest.topology import Block, Use


DISK = replace(HDD, identity="SAS-A", instance=4, extended_self_test_supported=True)


def intake(level="none", **options):
    ui = Intake(RULES, allow_writes=True, **options)
    for response in (DISK, GOOD, ORDER.number, ORDER.brand, level):
        ui.answer(response)
    return ui


def scope():
    from disktest.binding import OpenView
    graph = test_topology.Topology().graph()
    graph = replace(graph, blocks=graph.blocks + (Block((8, 32), 7, "evidence", True),))
    return OpenView(DISK, (8, 0), "lun-1", object(), graph, ((8, 32),))


class GuardedDispatch(TestCase):
    def test_private_store_required_at_every_recording_level(self):
        for level in ("none", "concise", "normal", "verbose"):
            ui = intake(level)
            with self.subTest(level=level):
                with self.assertRaises(PermissionError):
                    ui.answer("approve")
                self.assertIsNone(ui.session)

    def test_lock_contention_release_order_and_sibling(self):
        from disktest.binding import guard
        live = scope()
        sibling = replace(live, target=replace(DISK, identity="SATA-B", instance=8),
                          device=(8, 16))
        with TemporaryDirectory() as root:
            with guard(root, lambda: live) as first:
                with self.assertRaises(BlockingIOError), guard(root, lambda: live):
                    self.fail("duplicate coverage")
                for conflict in (replace(sibling, backing=((8, 0),)),
                                 replace(sibling, device=(8, 32), backing=((8, 16),),
                                         target=replace(DISK, identity="evidence", instance=7))):
                    with self.subTest(device=conflict.device), self.assertRaises(BlockingIOError):
                        with guard(root, lambda: conflict):
                            pass
                with guard(root, lambda: sibling) as second:
                    first.check(DISK)
                    second.check(sibling.target)
                with self.assertRaises(PermissionError):
                    second.check(sibling.target)
            with guard(root, lambda: live) as third:
                third.check(DISK)
            with self.assertRaises(PermissionError):
                first.check(DISK)

    def test_post_sync_substitution_denies_every_launch(self):
        from disktest.binding import guard
        before = scope()
        mounted = replace(before.graph, uses=(Use((8, 1), "mount"),))
        for change in (dict(handle=object()), dict(namespace="lun-2"), dict(device=(8, 16)),
                       dict(backing=((8, 1),)), dict(backing=()), dict(graph=mounted),
                       dict(graph=replace(before.graph, complete=False)),
                       dict(target=replace(DISK, exclusive=False)), dict(target=replace(DISK, instance=9))):
            state = [before]
            with self.subTest(fields=list(change)), TemporaryDirectory() as root, new_journal(root) as journal:
                with guard(root, lambda: state[0]) as held:
                    ui = intake(journal=journal, session_id="guarded", binding=held)
                    ui.answer("approve")
                    s = ui.session
                    t = s.launch(s.choose(0), DISK, 0)
                    s.settle(t, Report(DISK, "ok", GOOD), 0)
                    save = journal.intent
                    def race(intent):
                        witness = save(intent)
                        state[0] = replace(before, **change)
                        return witness
                    with patch.object(journal, "intent", side_effect=race), self.assertRaises(PermissionError):
                        s.launch(s.choose(0), DISK, 0)
                    self.assertFalse(s.approved)
                    self.assertIsNone(s.active)
                    self.assertEqual(s.attempts["write"], 0)
                    self.assertEqual(s.surface.write_budget, 1)
                    intent, result, review = replay(root, s.journal_witness).synced[-3:]
                    self.assertEqual((result.intent, result.effect), (intent, "absent"))
                    self.assertEqual((review.method,review.result,review.decision),("custody","lost",s.decision()))
                    self.assertIsNone(s.decision().grade)

    def test_independent_recording_includes_owned_firmware(self):
        from disktest.binding import guard
        live = scope()
        with TemporaryDirectory() as root, new_journal(root) as journal, guard(root, lambda: live) as held:
            ui = intake(journal=journal, session_id="guarded", binding=held, extended_self_test=True)
            ui.answer("approve")
            b = Bench(DISK)
            s = b.session = ui.session
            b.plan, b.order, b.allow = ui.preview, ui.preview.order, True
            b.expect("baseline write flush compare zero flush")
            t = s.launch(s.choose(0), DISK, 0)
            self.assertEqual(t.action.method, "extended-self-test")
            w = s.journal_witness
            self.assertEqual(replay(root, w).synced[-1].method, t.action.method)
            s.settle(t, Report(DISK, "ok"), 2)
            self.assertIs(s.active, t)
            self.assertEqual(s.journal_witness, w)
            s.settle(t, Report(DISK, "ok", self_test=SelfTestReceipt(t, SelfTestOutcome.PASSED)), 4)
            b.now = 4
            b.expect("verify post review")
            self.assertEqual(s.decision().grade, "PASS")
            history = [r for r in replay(root, s.journal_witness).synced if not isinstance(r, (Preview, Review))]
            self.assertEqual([row.method for row in history[::2]], ["write", "zero", "extended-self-test"])
            self.assertEqual(history[-1].effect, "complete")

    def test_failed_denial_sync_recovers_without_issuing_the_denied_operation(self):
        from disktest.binding import guard
        live = scope()
        with TemporaryDirectory() as root, new_journal(root) as journal:
            with guard(root, lambda: live) as held:
                ui = intake(journal=journal, session_id="denial", binding=held)
                ui.answer("approve")
                s = ui.session
                t = s.launch(s.choose(0), DISK, 0)
                s.settle(t, Report(DISK, "ok", GOOD), 0)
            with patch.object(journal, "settlement", side_effect=JournalUncertain("sync lost")):
                with self.assertRaises(JournalUncertain):
                    s.launch(s.choose(0), DISK, 0)
            self.assertFalse(s.approved)
            self.assertEqual(s.choose(5).method, "wait")
            self.assertEqual(s.attempts["write"], 0)
            prefix = replay(root, s.journal_witness).synced
            with TemporaryDirectory() as next_root, new_journal(next_root) as successor:
                s.recover_journal(successor, prefix, DISK, 5)
                result = replay(next_root, s.journal_witness).synced
                self.assertEqual((result[:-2], result[-2].effect), (prefix, "absent"))
                self.assertEqual((result[-1].method,result[-1].decision),("custody",s.decision()))
                self.assertTrue(s.lost)
                self.assertFalse(s.approved)
                self.assertEqual(s.choose(5).method, "identify")

    def test_lock_loss_downgrade_and_relocked_replacement_cannot_retain_a_claim(self):
        import fcntl
        import os
        from disktest.binding import guard
        current = scope()
        with TemporaryDirectory() as folder:
            with guard(folder,lambda:current) as held:
                count = len(held.locks)
                held.check(current.target)
            for i in range(count):
                for damage in ("loss", "mode", "reopen"):
                    with self.subTest(i=i,damage=damage), guard(folder,lambda:current) as held:
                        name, fd = held.locks[i]
                        with open(held.root/name, "r+b") as other:
                            with self.assertRaises(BlockingIOError):
                                fcntl.flock(other, fcntl.LOCK_EX | fcntl.LOCK_NB)
                            with open("/proc/thread-self/fdinfo/%d" % fd) as info:
                                exclusive = "WRITE" in info.read().split()
                            old = fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH
                            if damage == "loss":
                                fcntl.flock(fd, fcntl.LOCK_UN)
                                fcntl.flock(other, fcntl.LOCK_EX | fcntl.LOCK_NB)
                            elif damage == "mode":
                                fcntl.flock(fd, fcntl.LOCK_SH if exclusive else fcntl.LOCK_EX)
                            else:
                                fcntl.flock(fd,fcntl.LOCK_UN)
                                fcntl.flock(other,old)
                                os.dup2(other.fileno(),fd,inheritable=False)
                            with self.assertRaises(PermissionError):
                                held.check(current.target)
