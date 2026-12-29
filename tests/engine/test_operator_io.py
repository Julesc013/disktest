"""A24–A28. Keep display, optional log and private evidence independent."""
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from .bench import Bench, GOOD, RULES, ORDER
from .test_guarded_dispatch import DISK, scope
from disktest.binding import guard
from disktest.evidence import new_journal, replay
from disktest.intake import Intake

LEVELS = ("none", "concise", "normal", "verbose")


class Broken:
    def write(self, text):
        raise BrokenPipeError()


class OperatorIO(TestCase):
    def test_choice_history_is_bounded_and_level_filtered(self):
        from disktest.operator_io import Output
        from unittest.mock import patch
        for level in LEVELS[1:]:
            screen, log = StringIO(), StringIO()
            output = Output("concise", screen, "none", None)
            for n in range(70):
                output.choice("Refused", {"Workload": ("auto", "case-%d" % n)}, "x"*700)
            output.choice("Applied", {"Workload": ("auto", "read")})
            self.assertEqual(screen.getvalue(), "")
            with patch("disktest.operator_io.Echo.rows", return_value=()):
                output.attach_recording(level, log, None)
            body = log.getvalue()
            self.assertFalse(output._choices)
            self.assertNotIn("case-0 ", body)
            self.assertEqual("7 earlier" in body, level != "concise")
            self.assertEqual("auto -> read" in body, level != "concise")
            self.assertEqual("case-69 " in body, level == "verbose")
            self.assertLess(len(body), 35000)

    def test_missing_reference_and_observed_maker_survive_preview_and_replay(self):
        import json
        from dataclasses import replace
        from disktest.operator_io import Output, activity_file
        from disktest.policy import plan
        live = scope()
        rules = json.dumps(dict(json.loads(RULES), allow_missing_order=True))
        screen, log = StringIO(), StringIO()
        with TemporaryDirectory() as d, new_journal(d) as journal, guard(d, lambda: live) as held:
            ui = Intake(rules, allow_writes=True, journal=journal, binding=held,
                        session_id="missing", output=Output("normal", screen, "normal", log))
            for value in (DISK, GOOD, "", "", "normal"):
                ui.answer(value)
            saved = replay(d, ui.preview_witness)
            self.assertTrue(saved.verified)
            header = saved.synced[0]
            self.assertIsNone(header.order)
            self.assertTrue(header.observed_brand)
            self.assertEqual(header.brand, DISK.brand)
            self.assertIn("No reference", log.getvalue())
            self.assertIn("observed", screen.getvalue())
            actual = ui.preview.order
            self.assertNotEqual(plan(DISK, replace(actual, observed_brand=False), rules).scope_digest,
                                ui.preview.scope_digest)
            with self.assertRaises(ValueError):
                plan(DISK, replace(actual, brand="different"), rules)
            with self.assertRaises(ValueError):
                plan(DISK, actual, json.dumps(dict(json.loads(rules), allow_missing_order=False)))
            with activity_file(d, None, DISK.brand, "model", "serial", "missing") as (path, _):
                self.assertTrue(Path(path).name.startswith("ORDER_"))

    def test_reference_and_maker_defaults_do_not_weaken_restrictions(self):
        from dataclasses import replace
        import json
        for maker, entered in (("EMC", ""), (DISK.brand, "SUN")):
            intake = Intake(json.dumps(dict(json.loads(RULES), allow_missing_order=True)), allow_writes=True)
            for value in (replace(DISK, brand=maker), GOOD):
                intake.answer(value)
            with self.assertRaises(ValueError):
                intake.answer("QO000\n")
            intake.answer("QO000001")
            intake.answer(entered)
            self.assertEqual(intake.prompt, "transfer")
            self.assertEqual(intake.number, "QO000001")

    def test_all_16_views_and_closed_pipes_keep_private_evidence(self):
        from disktest.operator_io import Output, export
        live = scope()
        for display in LEVELS:
            for level in LEVELS:
                with self.subTest(display=display, level=level), TemporaryDirectory() as d:
                    screen, activity = StringIO(), StringIO()
                    views = Output(display, screen, level, activity)
                    with new_journal(d) as journal, guard(d, lambda: live) as held:
                        ui = Intake(RULES, allow_writes=True, journal=journal, binding=held,
                                    session_id="views", output=views)
                        for answer in (DISK, GOOD, ORDER.number, "HPE", level):
                            ui.answer(answer)
                        self.assertIsNone(ui.session)
                        pre = replay(d, ui.preview_witness)
                        self.assertTrue(pre.verified)
                        self.assertEqual(pre.synced[0].order, ORDER.number)
                        self.assertIsNone(pre.history.last)
                        ui.answer("approve")
                        b = Bench(DISK)
                        b.plan, b.allow, b.session, b.order = ui.preview, True, ui.session, ORDER
                        b.expect("baseline write flush compare zero flush verify post review")
                        s = ui.session
                        views.finish()
                        self.assertEqual(s.decision().grade, "PASS")
                        history = replay(d, s.journal_witness)
                        for selected, stream in ((display, screen), (level, activity)):
                            data = stream.getvalue()
                            if selected == "none":
                                self.assertEqual(data, "")
                                continue
                            self.assertNotIn("\x1b", data)
                            self.assertEqual(data.count("QO000007"), 1)
                            self.assertTrue(data.index("Long step") < data.index("Approved"))
                            self.assertIn("Result                PASS", data)
                            self.assertNotIn("Evidence frame", data)
                            self.assertEqual("Approval SHA-256" in data, selected == "verbose")
                        output = StringIO()
                        export(history, output)
                        self.assertIn("QO000007", output.getvalue())
                        self.assertIn("Result  PASS", output.getvalue())
                        self.assertIn("zero", output.getvalue())
                        with self.assertRaises(ValueError):
                            export(replay(d), StringIO())
        with TemporaryDirectory() as d, new_journal(d) as store, guard(d, lambda: live) as held:
            views = Output("normal", Broken(), "verbose", Broken())
            ui = Intake(RULES, allow_writes=True, journal=store, session_id="broken", binding=held, output=views)
            for value in (DISK, GOOD, ORDER.number, ORDER.brand, "verbose", "approve"):
                ui.answer(value)
            b = Bench(DISK)
            b.session, b.order, b.allow, b.plan = ui.session, ORDER, True, ui.preview
            b.expect("baseline write flush compare zero flush verify post review")
            self.assertEqual(set(views.lost), {"screen", "recording"})
            self.assertEqual(replay(d, b.session.journal_witness).history.review.decision.grade, "PASS")

    def test_edit_paste_and_preview_revision(self):
        from disktest.model import reference
        for typed in ("000007", "QO000007", "qo000007"):
            self.assertEqual(reference(typed, "qo"), ORDER.number)
        for invalid in ("", "QO", "0000000", "QO０１２３４５", "000008\napprove", "../000007"):
            with self.assertRaises(ValueError):
                reference(invalid, "qo")
        live = scope()
        with TemporaryDirectory() as d, new_journal(d) as store, guard(d, lambda: live) as held:
            ui = Intake(RULES, allow_writes=True, journal=store, session_id="edit", binding=held)
            for answer in (DISK, GOOD, "qo000007", ORDER.brand, "none"):
                ui.answer(answer)
            original = ui.preview
            revised = ui.edit(long_step="verify")
            self.assertEqual(revised.surface, "pattern")
            self.assertEqual(revised.procedure.principal_bytes, 32768)
            self.assertNotEqual(original.scope_digest, revised.scope_digest)
            self.assertIsNone(ui.session)
            with self.assertRaises(PermissionError):
                ui.start(original)
            ui.start(revised)
            self.assertEqual(ui.session.choose(0).method, "baseline")
            self.assertEqual([r.approval for r in replay(d, ui.session.journal_witness).synced],
                             [original.scope_digest, revised.scope_digest, revised.scope_digest])
            with self.assertRaises(PermissionError):
                ui.edit(long_step="write")

    def test_same_session_stem_survives_eight_reversed_closeouts(self):
        from disktest.operator_io import activity_file
        with TemporaryDirectory() as home:
            names = {}
            for report in (False, True):
                order = tuple(range(8))
                for i in reversed(order) if report else order:
                    session = "%032x" % (i+1)
                    with activity_file(home, None, "HPE", "M", "S", session, report=report) as (path, _):
                        stem = path.name.rsplit(".", 2)[0]
                        if report:
                            self.assertEqual(names[i], stem)
                        else:
                            names[i] = stem
            self.assertEqual(len(set(names.values())), 8)

    def test_filename_collisions_and_preexisting_links(self):
        from disktest.operator_io import activity_file
        with TemporaryDirectory() as d:
            root = Path(d)
            untouched = root / "unchanged"
            untouched.write_text("original")
            base = root / "QO000007_HPE_Model_Serial-abcde12345.log.txt"
            base.symlink_to(untouched)
            for brand in ("HPE", "HPE", "a/../b\x1b[2J", "long"*105):
                with activity_file(root, ORDER.number, brand, "Model", "Serial", "abcde12345") as (path, stream):
                    self.assertEqual(path.parent, root)
                    self.assertNotEqual(path, base)
                    self.assertLessEqual(len(path.name.encode()), 240)
                    self.assertNotIn("\x1b", path.name)
                    stream.write(brand)
                    self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(untouched.read_text(), "original")
            self.assertEqual(len(list(root.glob("*.log.txt"))), 5)
