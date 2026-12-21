"""A03/A20/A23/A28. One capacity projection for start, revision and execution."""
from contextlib import contextmanager
from dataclasses import replace
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from .bench import RULES, GOOD, ORDER
from .test_file_workloads import report, NONCE
from .test_guarded_dispatch import scope
from disktest.binding import guard
from disktest.controls import Command, ControlRequest
from disktest.disposable import disposable_file
from disktest.evidence import new_journal, replay
from disktest.file_provider import FileWorker
from disktest.intake import Intake
from disktest.model import LayoutObservation, LayoutState
from disktest.policy import plan


@contextmanager
def checkpoint_work(mode, blocks=32, unit=512, window=1, limit=200000):
    live = scope()
    disk = replace(live.target, blocks=blocks, logical=unit)
    graph = replace(live.graph, edges=(), blocks=tuple(b for b in live.graph.blocks if b.physical))
    with disposable_file(blocks*unit) as storage, TemporaryDirectory() as root, \
            new_journal(root, limit=limit) as records:
        view = replace(live, graph=graph, handle=storage, target=disk)
        with guard(root, lambda: view) as binding:
            ui = Intake(RULES, allow_writes=True, long_step=mode, journal=records,
                        binding=binding, session_id=NONCE.hex(), transfer_blocks=window)
            ui.answer(disk)
            ui.answer(GOOD, layout=LayoutObservation(disk, LayoutState.BLANK))
            for answer in (ORDER.number, ORDER.brand, "none", "approve"):
                ui.answer(answer)
            yield ui.session, FileWorker(ui.session, storage), root


def finish(session, worker, *, damage=False):
    actions = []
    for _ in range(160):
        action = session.choose(session.clock)
        if action.method == "review":
            break
        ticket = session.launch(action, session.plan.target, session.clock)
        actions.append(ticket.action)
        last = action.method == "readback" and ticket.action.span[1] == session.plan.target.blocks
        if damage and last:
            last_byte = worker.storage.read(worker.storage.capacity-1, 1)
            worker.storage.write(worker.storage.capacity-1, bytes([last_byte[0] ^ 1]))
        session.settle(ticket, report(session, worker, ticket), session.clock)
        if damage and last:
            break
    return actions


class Checkpoints(TestCase):
    def test_revised_order_requires_space_twice_and_counts_reusable_work(self):
        for budget in (48000, 200000):
            with checkpoint_work("read", limit=budget) as (s, w, root):
                finish(s, w)
                self.assertEqual(s.decision().grade, "PASS")
                self.assertTrue(s.control(ControlRequest(s.control_revision, None, Command.REOPEN)))
                first = s.journal_witness
                amended = plan(s.plan.target, replace(s.plan.order, long_step="verify"), RULES)
                if budget == 48000:
                    with self.assertRaisesRegex(PermissionError, "capacity"):
                        s.preview_reopen(amended)
                    self.assertEqual(s.journal_witness, first)
                    # A bounded continuation fits when the completed sweep is reused.
                    preview = s.preview_reopen()
                    s.approve_reopen(preview)
                    self.assertFalse(any(a.method == "read" for a in finish(s, w)))
                else:
                    preview = s.preview_reopen(amended)
                    with patch("os.fstatvfs", return_value=SimpleNamespace(f_bavail=0, f_frsize=4096)):
                        with self.assertRaisesRegex(PermissionError, "storage"):
                            s.approve_reopen(preview)
                    self.assertEqual(s.approval_revision, 1)
                    self.assertEqual(s.journal_witness, first)
                    s.approve_reopen(preview)
                    finish(s, w)
                self.assertEqual(s.decision().grade, "PASS")
                self.assertTrue(replay(root, s.journal_witness).verified)

    def test_declared_checkpoints_include_every_comparison_slice_and_last_partial(self):
        for defect in (False, True):
            with checkpoint_work("verify", blocks=31, window=8) as (s, w, root):
                start = len(replay(root).observed)
                actions = finish(s, w, damage=defect)
                spans = [(0,8), (8,16), (16,24), (24,31)]
                for method in ("pattern", "readback"):
                    self.assertEqual([a.span for a in actions if a.method == method], spans)
                self.assertEqual(s.surface.coverage.count("compared"), 24 if defect else 31)
                if defect:
                    self.assertIsNone(s.decision().grade)
                else:
                    self.assertEqual(s.decision().grade, "PASS")
                    self.assertTrue(s.control(ControlRequest(s.control_revision, None, Command.EXIT)))
                    expected = s.plan.procedure.evidence_records(31, "pattern", 8)
                    self.assertEqual(len(replay(root).observed) - start + 1, expected)

    def test_capacity_scales_with_checkpoints_instead_of_individual_block_count(self):
        for unit in (512, 4096):
            target = replace(scope().target, blocks=14*10**12//unit, logical=unit)
            window = (1 << 30)//unit
            order = plan(target, replace(ORDER, long_step="verify"), RULES)
            n = (target.blocks+window-1)//window
            self.assertEqual(order.procedure.evidence_records(target.blocks, "pattern", window),
                             15 + 4*(n-1))
