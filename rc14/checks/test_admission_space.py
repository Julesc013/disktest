"""A09/A23/A28. Count planned review frames before committing to an order."""
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from .bench import GOOD, ORDER, RULES
from .test_guarded_dispatch import scope
from ..binding import guard
from ..evidence import new_journal, replay
from ..intake import Intake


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
                for reply in (ORDER.number, ORDER.brand, "none"):
                    ui.answer(reply)
                if segments == 1:
                    with self.assertRaises(PermissionError):
                        ui.start(ui.preview)
                    self.assertIsNone(ui.session)
                    self.assertEqual(len(replay(folder).observed), 1)
                else:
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
