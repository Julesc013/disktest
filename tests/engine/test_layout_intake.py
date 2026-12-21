"""A09/A10/A11. A known layout may conflict with the approved effects."""
from dataclasses import replace
import unittest

from .bench import Bench, GOOD, HDD, ORDER, RULES
from disktest.intake import Intake
from disktest.policy import plan


class LayoutIntake(unittest.TestCase):
    def witness(self, target, state):
        from disktest.model import LayoutObservation, LayoutState
        return LayoutObservation(target, LayoutState[state])

    def enter(self, disk, witness, choice="read"):
        intake = Intake(RULES, simulation=True, allow_writes=True, long_step=choice)
        intake.answer(disk)
        intake.answer(GOOD, layout=witness)
        intake.answer(ORDER.number)
        intake.answer(ORDER.brand)
        return intake

    def test_known_label_hdd_read_refuses_before_approval(self):
        received = self.witness(HDD, "LABELLED")
        intake = self.enter(HDD, received)
        self.assertEqual(intake.prompt, "transfer")
        self.assertIn("blank final layout", intake.preview.transfer)
        self.assertIsNone(intake.session)
        with self.assertRaises(ValueError):
            intake.answer("approve")

        for choice in ("write", "verify"):
            with self.subTest(choice=choice):
                self.assertEqual(self.enter(HDD, received, choice).prompt, "recording")

    def test_blank_fact_is_bound_and_still_requires_closing_observation(self):
        witnessed = self.enter(HDD, self.witness(HDD, "BLANK"))
        unknown = self.enter(HDD, self.witness(HDD, "UNKNOWN"))
        self.assertEqual(witnessed.prompt, "recording")
        self.assertEqual(unknown.prompt, "transfer")
        self.assertNotEqual(witnessed.preview.scope_digest, unknown.preview.scope_digest)
        self.assertEqual(witnessed.preview.digest, unknown.preview.digest)

        witnessed.answer("none")
        witnessed.answer("approve")
        drive = Bench(HDD)
        drive.layout = False
        drive.admit(replace(ORDER, long_step="read"))
        drive.layout = True  # observed blank at intake, changed before closure
        drive.session = witnessed.session
        drive.plan = witnessed.preview
        drive.expect("baseline read write flush compare verify")
        self.assertIn("end layout", drive.session.decision().missing)
        self.assertIsNone(drive.session.decision().grade)
        self.assertFalse(drive.spans("clear"))

    def test_foreign_or_malformed_layout_cannot_earn_a_blank_fact(self):
        for foreign in (replace(HDD, identity="other", instance=2), replace(HDD, instance=2)):
            with self.subTest(foreign=foreign):
                with self.assertRaises(ValueError):
                    self.enter(HDD, self.witness(foreign, "BLANK"))
        with self.assertRaises(ValueError):
            plan(HDD, replace(ORDER, long_step="read"), RULES, layout="blank")
