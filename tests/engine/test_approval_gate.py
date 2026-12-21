"""A04/A06/A09/A11/A24/A28. Guarded approval requires its witnessed preview."""
from dataclasses import replace
from tempfile import TemporaryDirectory
from unittest import TestCase

from .bench import GOOD, ORDER, RULES
from .test_guarded_dispatch import DISK, intake, scope
from .test_intent_gate import damage
from disktest.binding import guard
from disktest.evidence import new_journal, replay
from disktest.policy import plan
from disktest.session import Session


class ApprovalGate(TestCase):
    def test_a_bare_plan_and_an_empty_private_file_cannot_replace_the_preview(self):
        live = scope()
        with TemporaryDirectory() as root, new_journal(root) as journal, guard(root, lambda: live) as held:
            p = plan(DISK, ORDER, RULES)
            s = Session(p, inspection=GOOD, journal=journal, session_id="owner", binding=held)
            with self.assertRaises(PermissionError):
                s.approve(p)
            self.assertFalse(s.approved)
            self.assertIsNone(s.active)
            self.assertEqual(replay(root).observed, ())

    def test_changed_header_or_observations_reject_start_before_an_approval_record(self):
        live = scope()
        for change in ("byte", "health", "session", "binding"):
            with self.subTest(change=change), TemporaryDirectory() as root, new_journal(root) as journal:
                with guard(root, lambda: live) as held:
                    ui = intake(journal=journal, binding=held, session_id="one")
                    if change == "byte":
                        damage(root, "byte")
                    elif change == "health":
                        ui.initial = replace(GOOD, media_errors=9)
                    elif change == "session":
                        ui.session_id = "another"
                    else:
                        held.observe = lambda: replace(live, handle=object())
                    with self.assertRaises((ValueError, OSError)):
                        ui.start(ui.preview)
                    self.assertIsNone(journal.history.review)
                    self.assertIsNone(ui.session)

    def test_one_approved_header_cannot_authorise_a_second_live_owner(self):
        live = scope()
        with TemporaryDirectory() as root, new_journal(root) as journal, guard(root, lambda: live) as held:
            ui = intake(journal=journal, binding=held, session_id="one")
            ui.start(ui.preview)
            original = ui.session.journal_witness
            second = Session(ui.preview, inspection=GOOD, journal=journal, session_id="one", binding=held)
            with self.assertRaises(PermissionError):
                second.approve(ui.preview)
            self.assertFalse(second.approved)
            self.assertEqual(replay(root, original).observed, replay(root, original).synced)
            self.assertEqual(ui.session.choose(0).method, "baseline")

    def test_racing_first_approval_leaves_only_the_winning_session_eligible(self):
        from unittest.mock import patch
        live = scope()
        with TemporaryDirectory() as root, new_journal(root) as journal, guard(root, lambda: live) as held:
            ui = intake(journal=journal, binding=held, session_id="one")
            first, second = (Session(ui.preview, inspection=GOOD, journal=journal,
                                     session_id="one", binding=held) for _ in range(2))
            check = journal.check_preview
            def race(preview):
                check(preview)
                with patch.object(journal, "check_preview", check):
                    first.approve(ui.preview)
            with patch.object(journal, "check_preview", race), self.assertRaises(ValueError):
                second.approve(ui.preview)
            self.assertTrue(first.approved)
            self.assertFalse(second.approved)
            self.assertIsNone(second.pending_review)
            rows = replay(root, first.journal_witness)
            self.assertEqual(rows.synced, rows.observed)
            self.assertEqual(len(rows.synced), 2)
