"""A01/A03/A13/A16/A20/A23/A24/A28. File bytes, guarded journal and injected facts."""
from contextlib import contextmanager
from dataclasses import replace
import hashlib
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from .bench import GOOD, ORDER, RULES
from .test_decisions import profile
from .test_guarded_dispatch import scope
from disktest.binding import guard
from disktest.controls import Command, ControlRequest, Effect, EffectReceipt
from disktest.disposable import disposable_file
from disktest.evidence import JournalUncertain, new_journal, replay
from disktest.intake import Intake
from disktest.layout import inspect
from disktest.model import LayoutObservation, Report, SelfTestOutcome, SelfTestReceipt

NONCE = bytes(range(16))
STEPS = ("auto", "read", "write", "verify", "smart")


@contextmanager
def exercise(method, size=512, *, children=False, interior=False, tail=False):
    from disktest.file_provider import FileWorker
    view = scope()
    if not children:
        graph = replace(view.graph, edges=(), blocks=tuple(b for b in view.graph.blocks if b.physical))
        view = replace(view, graph=graph)
    disk = replace(view.target, blocks=128 if interior else 9, logical=size, media="ssd" if method == "read" else "hdd")
    with disposable_file(disk.blocks * size) as file, TemporaryDirectory() as root:
        if interior:
            # Eight nonzero blocks strictly between both metadata regions.
            file.write(48*size, b"z" * (8*size))
        elif method not in ("read", "smart"):
            file.write(0, b"z" * disk.blocks * size)
        view = replace(view, target=disk, handle=file)
        with new_journal(root, limit=8192, segments=16) as store, guard(root, lambda: view) as held:
            rules = profile("hdd", allow_firmware_long_step=True) if method == "smart" else RULES
            ui = Intake(rules, allow_writes=True, long_step=method, journal=store, tail_sample=tail,
                        session_id=NONCE.hex(), binding=held)
            ui.answer(disk)
            ui.answer(GOOD, layout=LayoutObservation(disk, inspect(file, size).state))
            for value in (ORDER.number, ORDER.brand, "none", "approve"):
                ui.answer(value)
            yield ui.session, FileWorker(ui.session, file), root, file


def report(s, worker, ticket):
    method = ticket.action.method
    target = s.plan.target
    if method in ("baseline", "post", "wear"):
        return Report(target, "ok", GOOD)
    if method == "extended-self-test":
        return Report(target, "ok", self_test=SelfTestReceipt(ticket, SelfTestOutcome.PASSED))
    return worker.execute(ticket)


class FileWorkloads(TestCase):
    def test_pattern_has_an_independent_high_address_oracle(self):
        from disktest.file_provider import Pattern
        target = "fixture"
        address = 2**32 + 3
        for size in (512, 4096):
            domain = b"DiskTest/verify/v2\0" + NONCE + hashlib.sha256(target.encode()).digest()
            header = domain + bytes(7) + b"\x01" + size.to_bytes(4, "big")
            expected = b"".join(hashlib.shake_256(header + i.to_bytes(8, "big")).digest(size)
                                for i in (address, address+1))
            p = Pattern(NONCE, target, 1, size)
            self.assertEqual(expected, p.generate(address, 2))
            self.assertEqual(expected, p.generate(address, 1) + p.generate(address+1, 1))
            self.assertTrue(p.matches(address, expected))
            for bad in (expected[:-1], expected[size:]+expected[:size], p.generate(3, 2),
                        Pattern(NONCE, "other", 1, size).generate(address, 2),
                        Pattern(NONCE, target, 2, size).generate(address, 2),
                        Pattern(bytes(16), target, 1, size).generate(address, 2)):
                self.assertFalse(p.matches(address, bad))

    def drive(self, method, size, mode):
        with exercise(method, size, interior=method in ("read", "smart")) as (s, worker, root, file):
            d = s.plan.target
            writes = []
            for _ in range(48):
                action = s.choose(s.clock)
                if action.method == "review":
                    break
                limit = min(4, action.span[1]-action.span[0]) if action.method == s.plan.surface else None
                ticket = s.launch(action, d, s.clock, limit=limit)
                if action.method == "write":
                    self.assertTrue(s.control(ControlRequest(s.control_revision, ticket.sequence, Command.INTERRUPT)))
                    self.assertTrue(s.observe_paused(ticket, s.actor_revision))
                    with self.assertRaises(PermissionError):
                        worker.execute(ticket)
                    self.assertTrue(s.control(ControlRequest(s.control_revision, ticket.sequence, Command.RESUME)))
                    self.assertTrue(s.observe_resumed(ticket, s.actor_revision))
                received = report(s, worker, ticket)
                if action.method in ("write", "zero", "pattern"):
                    writes.append(ticket.action.span)
                    with self.assertRaises(PermissionError):
                        worker.execute(ticket)
                if action.method == "write" and mode != "clean":
                    s.settle(ticket, Report(d, "unknown"), s.clock)
                    self.assertEqual(s.choose(50400).method, "reconcile")
                    if mode == "open":
                        self.assertIsNone(s.decision().grade)
                        self.assertEqual(writes, [(0, 1)])
                        self.assertTrue(replay(root, s.journal_witness).history.unresolved)
                        return
                    self.assertEqual(file.read(0, size), bytes([0xA5])*size)
                    s.resolve_effect(EffectReceipt(ticket, d, True, Effect.COMPLETE, "synced-file-receipt"))
                else:
                    s.settle(ticket, received, s.clock)
                last = replay(root, s.journal_witness, collect=False).history.review
                self.assertEqual((last.decision, last.next_action), (s.decision(), s.choose(s.clock)))
            self.assertEqual(s.choose(s.clock).method, "review")
            self.assertEqual(s.decision().grade, "PASS")
            self.assertEqual(writes[0], (0, 1))
            actual = file.path.read_bytes()
            if method in ("read", "smart"):
                self.assertEqual(writes, [(0, 1)])
                self.assertEqual(actual, bytes([0xA5])*size + bytes(47*size) + b"z"*(8*size) + bytes(72*size))
            else:
                self.assertEqual(writes[1:], [(0, 4), (4, 8), (8, 9)])
                if method == "verify":
                    self.assertTrue(worker.pattern.matches(0, actual))
                else:
                    self.assertEqual(actual, bytes(9*size))

    def test_clean_recovered_and_unresolved_for_each_principal(self):
        for method in STEPS:
            for size in (512, 4096):
                for mode in ("clean", "recovered", "open"):
                    with self.subTest(method=method, size=size, mode=mode):
                        self.drive(method, size, mode)

    def test_store_loss_after_a_real_write_recovers_no_second_submission(self):
        with exercise("write") as (s, worker, root, file):
            disk = s.plan.target
            baseline = s.launch(s.choose(0), disk, 0)
            s.settle(baseline, report(s, worker, baseline), 0)
            ticket = s.launch(s.choose(0), disk, 0)
            receipt = worker.execute(ticket)
            with patch("os.fsync", side_effect=OSError("writeback lost")), self.assertRaises(JournalUncertain):
                s.settle(ticket, receipt, 0)
            with TemporaryDirectory() as fresh, new_journal(fresh) as new:
                with patch.object(file, "write", side_effect=AssertionError("reissued")):
                    s.recover_journal(new, replay(root, s.journal_witness).synced, disk, 2)
                    self.assertEqual(s.choose(2).method, "flush")
                    self.assertEqual(file.read(0, 512), bytes([0xA5])*512)
                    self.assertEqual(replay(fresh, s.journal_witness).history.sample_bytes, 512)
