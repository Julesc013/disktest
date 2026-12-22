"""A09/A23/A28. Count planned review frames before committing to an order."""
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from .bench import GOOD, ORDER, RULES
from .test_guarded_dispatch import scope
from disktest.binding import guard
from disktest.evidence import new_journal, replay
from disktest.intake import Intake


class EvidenceAdmission(TestCase):
    def test_an_insufficient_record_budget_refuses_before_approval(self):
        live = scope()
        for segments in (1, 16):
            with self.subTest(segments=segments), TemporaryDirectory() as folder, \
                    new_journal(folder, limit=4800, segments=segments) as journal, \
                    guard(folder, lambda: live) as lease:
                ui = Intake(RULES, allow_writes=True, journal=journal, binding=lease, session_id="space")
                ui.answer(live.target)
                ui.answer(GOOD)
                for reply in (ORDER.number, ORDER.brand):
                    ui.answer(reply)
                if segments == 1:
                    with self.assertRaisesRegex(PermissionError, "capacity"):
                        ui.answer("none")
                    self.assertIsNone(ui.session)
                    self.assertIsNone(ui.preview_witness)
                    self.assertEqual(len(replay(folder).observed), 0)
                else:
                    ui.answer("none")
                    ui.start(ui.preview)
                    self.assertTrue(ui.session.approved)

    def test_check_available_bytes_again_at_start_and_account_for_actual_work_units(self):
        live = scope()
        for window, free, accepted in ((4, 1024, False), (1, 32768, False), (4, 131072, True)):
            with self.subTest(window=window, free=free), TemporaryDirectory() as folder, \
                    new_journal(folder, limit=131072) as journal, guard(folder, lambda: live) as lease:
                ui = Intake(RULES, allow_writes=True, journal=journal, binding=lease,
                            session_id="space", transfer_blocks=window)
                ui.answer(live.target)
                ui.answer(GOOD)
                for reply in (ORDER.number, ORDER.brand, "none"):
                    ui.answer(reply)
                with patch("os.fstatvfs", return_value=SimpleNamespace(f_bavail=free, f_frsize=1)):
                    if accepted:
                        ui.start(ui.preview)
                        self.assertEqual(ui.session.transfer_blocks, window)
                    else:
                        with self.assertRaises(PermissionError):
                            ui.start(ui.preview)
                        self.assertIsNone(ui.session)
                        self.assertIsNone(journal.history.review)

    def test_shorter_pattern_and_readback_must_fit_the_remaining_journal(self):
        from dataclasses import replace
        from .test_file_workloads import report, NONCE
        from disktest.disposable import disposable_file
        from disktest.file_provider import FileWorker
        from disktest.model import LayoutObservation, LayoutState
        for method, window in (("pattern", None), ("readback", None), ("readback", 64), (None, None)):
            live = scope()
            target = replace(live.target, blocks=64)
            graph = replace(live.graph, edges=(), blocks=tuple(b for b in live.graph.blocks if b.physical))
            with self.subTest(shrink=method, window=window), disposable_file(64*512) as file, \
                    TemporaryDirectory() as folder, new_journal(folder, limit=20000) as journal:
                view = replace(live, handle=file, target=target, graph=graph)
                with guard(folder, lambda: view) as lease:
                    ui = Intake(RULES, allow_writes=True, long_step="verify", journal=journal,
                                session_id=NONCE.hex(), binding=lease, transfer_blocks=window)
                    ui.answer(target)
                    ui.answer(GOOD, layout=LayoutObservation(target, LayoutState.BLANK))
                    for value in (ORDER.number, ORDER.brand, "none", "approve"):
                        ui.answer(value)
                    s = ui.session
                    w = FileWorker(s, file)
                    for _ in range(20):
                        action = s.choose(0)
                        if action.method == "review":
                            break
                        if action.method == method:
                            before = s.journal_witness
                            with self.assertRaises(PermissionError):
                                s.launch(action, target, 0, limit=1)
                            self.assertEqual(s.journal_witness, before)
                        t = s.launch(action, target, 0)
                        s.settle(t, report(s, w, t), 0)
                    self.assertEqual(s.decision().grade, "PASS")

    def test_hpe_path_correlation_fits_the_projection(self):
        from .bench import SSD
        from .test_continuity import revise
        from dataclasses import replace
        plan = revise(SSD, replace(ORDER, scratch=True))
        self.assertGreaterEqual(plan.procedure.evidence_records(128, "read"), 21)

    def test_over_budget_revision_keeps_the_previous_witness_and_plan_usable(self):
        from disktest.model import LayoutObservation, LayoutState
        live = scope()
        with TemporaryDirectory() as folder, new_journal(folder, limit=32000) as journal, \
                guard(folder,lambda:live) as lease:
            ui = Intake(RULES, allow_writes=True, long_step="read", journal=journal, binding=lease,
                        session_id="space", transfer_blocks=4)
            ui.answer(live.target)
            ui.answer(GOOD, layout=LayoutObservation(live.target, LayoutState.BLANK))
            for answer in (ORDER.number, ORDER.brand, "none"):
                ui.answer(answer)
            before = ui.preview, ui.preview_witness
            with self.assertRaisesRegex(PermissionError, "capacity"):
                ui.edit(long_step="verify")
            self.assertEqual((ui.preview, ui.preview_witness), before)
            ui.start(ui.preview)
            self.assertTrue(ui.session.approved)
