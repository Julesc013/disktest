"""W14-01/06 · A05/A06/A24–A28. Literal operator text never supplies a path or a grant."""
from dataclasses import replace
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from disktest.binding import guard
from disktest.evidence import new_journal, replay
from disktest.intake import Intake
from disktest.operator_io import activity_file
from disktest.preferences import load, save
from .bench import GOOD, RULES
from .test_guarded_dispatch import DISK, scope
from .measure_terminals import SCRIPT, Terminal


class OperatorFields(TestCase):
    def test_custom_reference_replays_exactly_but_cannot_choose_a_filename(self):
        for reference in ("../Bin A:42/零", "case-A #007", "000012", "ü"*120):
            live = scope()
            with self.subTest(ref=reference), TemporaryDirectory() as root, \
                    new_journal(root) as journal, guard(root, lambda: live) as binding:
                ui = Intake(RULES, allow_writes=True, journal=journal,
                            session_id="literal", binding=binding)
                for value in (DISK, GOOD, reference, "Seagate", "none"):
                    ui.answer(value)
                self.assertEqual(replay(root, ui.preview_witness).synced[0].order, reference)
                with activity_file(root, reference, "brand", "model", "serial", "literal") as (name, _):
                    self.assertEqual(Path(name).parent, Path(root))
                    self.assertTrue(Path(name).name.endswith("-literal.log.txt"))
                    self.assertNotIn("..", Path(name).name)

    def test_blank_order_brand_never_hides_an_array_or_replaces_observed_identity(self):
        for maker, blocked in (("Seagate", False), ("EMC", True), ("SUN", True)):
            ui = Intake(RULES, allow_writes=True)
            for value in (replace(DISK, brand=maker), GOOD, "Case 1", None):
                ui.answer(value)
            self.assertEqual(ui.preview.order.brand, "")
            self.assertFalse(ui.preview.order.observed_brand)
            self.assertEqual(ui.target.brand, maker)
            self.assertEqual(bool(ui.preview.transfer), blocked)

    def test_schema_two_upgrades_on_save_and_controls_cannot_be_persisted(self):
        with TemporaryDirectory() as root:
            p = Path(root)/"preferences.json"
            old = dict(schema=2,version=3,display="normal",recording="verbose",prefix="Q",long_step="read",
                       log_directory=None,debug_directory=None,state_directory=None,report_directory=None)
            p.write_text(json.dumps(old))
            p.chmod(0o600)
            loaded = load(root)
            self.assertEqual(loaded.brand_prefill, "inventory")
            self.assertEqual(old,json.loads(p.read_text()))
            updated = save(root,loaded,prefix="bin/Ä  ",brand_empty="blank")
            self.assertEqual((load(root), updated.recording), (updated,"verbose"))
            self.assertEqual(json.loads(p.read_text())["prefix"], "bin/Ä  ")
            for changes in ({"prefix": "\nstart"}, {"prefix": "\x1b[2J"}, {"prefix": 3},
                            {"brand_empty":"yes"}, {"brand_prefill":"approve"}):
                with self.assertRaises(ValueError):
                    save(root, updated, **changes)
                self.assertEqual(load(root), updated)

    def terminal(self, *args, flags=()):
        home = TemporaryDirectory()
        self.addCleanup(home.cleanup)
        env = dict(HOME=home.name, XDG_CONFIG_HOME=home.name+"/cfg", TERM="xterm",
                   XDG_STATE_HOME=home.name+"/state", NO_COLOR="", LC_ALL="C.UTF-8")
        with patch.dict(os.environ,env):
            subprocess.run([sys.executable,"-IBS",str(SCRIPT),"--settings",*args],check=True,
                           capture_output=True)
            self.home = Path(home.name)
            term = Terminal(home.name,0,args=flags)
        self.addCleanup(term.close)
        term.resize(80)
        term.expect(b"Select drive")
        term.send(b"\n")
        term.expect(b"Quality Order")
        return term

    def test_moving_the_cursor_is_not_entering_a_reference_or_supplying_a_brand(self):
        t = self.terminal("--order-empty", "required")
        for keys in (b"\x1b[C", b"\x01\x05", b"\x1b[3~", b"9\x7f"):
            t.send(keys+b"\n")
            self.assertNotIn(b"Brand on order", t.expect(b"Reference required"))
        t.send(b"42\n")
        t.expect(b"Brand on order")
        t.send(b"\x1b[D\n")
        self.assertIn(b"HPE (observed)", t.expect(b"Start or change"))
        t.send(b"exit\n")
        t.expect(b"Rehearsal closed")

    def test_brackets_are_literal_in_text_fields_and_paste(self):
        for reply in (b"[A]42", b"\x1b[200~[A]42\x1b[201~"):
            t = self.terminal("--prefix", "")
            t.send(reply+b"\n")
            self.assertNotIn(b"printable", t.expect(b"Brand on order"))
            t.send(b"[Co] Ltd\n")
            preview = t.expect(b"Start or change")
            self.assertIn(b"[A]42", preview)
            self.assertIn(b"[Co] Ltd", preview)
            t.send(b"exit\n")
            t.expect(b"Rehearsal closed")

    def test_explicit_typing_is_distinct_from_accepting_the_same_brand(self):
        t = self.terminal()
        t.send(b"004201\n")
        t.expect(b"Brand on order")
        t.send(b"HPE\n")
        preview = t.expect(b"Start or change")
        self.assertIn(b"QO004201  HPE", preview)
        self.assertNotIn(b"HPE (observed)", preview)
        t.send(b"exit\n")
        t.expect(b"Rehearsal closed")

    def test_unicode_prefix_and_editable_inventory_brand(self):
        t = self.terminal("--prefix","Job/零-")
        t.expect("\x1b[97mJob/零-".encode())
        t.send("é-002\x1b[D1\n".encode())
        t.expect(b"Brand on order")
        t.expect(b"\x1b[97mHPE")
        t.send(b"\x7f\x7f\x7fVendor X\n")
        preview = t.expect(b"Start or change")
        self.assertIn("Job/零-é-0012".encode(),preview)
        self.assertIn(b"Vendor X", preview)
        self.assertNotIn(b"Approved", preview)
        t.send(b"exit\n")
        t.expect(b"Rehearsal closed")

    def test_complete_reference_can_be_a_default_without_turning_every_prefix_into_a_job(self):
        for keys, expected in ((b"\n", b"Lot [A]/001"), (b"\x15\n", b"Lot [A]/001"),
                               (b"\x15009\n", b"009")):
            with self.subTest(keys=keys):
                t = self.terminal("--prefix","Lot [A]/001", "--order-empty","prefill")
                t.send(keys)
                t.expect(b"Brand on order")
                t.send(b"\n")
                preview = t.expect(b"Start or change")
                self.assertIn(expected + b"  HPE (observed)", preview)
                self.assertNotIn(b"Approved", preview)
                t.send(b"exit\n")
                t.expect(b"Rehearsal closed")

    def test_brand_empty_policies_and_explicit_required_reference(self):
        for mode, expected in (("inventory", b"HPE (observed)"), ("blank",b"No brand"),
                               ("required",b"Manual")):
            with self.subTest(mode=mode):
                t = self.terminal("--prefix","job:", "--order-empty","required",
                                  "--brand-prefill","blank", "--brand-empty",mode)
                t.send(b"\n")
                t.expect(b"Reference required")
                t.send(b"007\n")
                t.expect(b"Brand on order")
                t.send(b"\n")
                if mode == "required":
                    t.expect(b"Brand required")
                    t.send(b"Manual\n")
                preview = t.expect(b"Start or change")
                self.assertIn(b"job:007",preview)
                self.assertIn(expected,preview)
                t.send(b"exit\n")
                t.expect(b"Rehearsal closed")

    def test_omitted_brand_and_custom_reference_reach_the_saved_report(self):
        t = self.terminal("--prefix","../Shelf/", "--brand-prefill","blank", "--brand-empty","blank",
                          flags=("--record", "normal", "--save-report"))
        t.send(b"42\n")
        t.expect(b"Brand on order")
        t.send(b"\n")
        t.expect(b"Start or change")
        t.send(b"yes\n")
        t.expect(b"Review action")
        t.send(b"exit\n")
        t.expect(b"Rehearsal closed")
        t.wait_for_exit()
        log, = self.home.glob("*.log.txt")
        report, = self.home.glob("*.report.txt")
        self.assertIn("../Shelf/42", log.read_text())
        self.assertIn("PASS", report.read_text())
        self.assertNotIn("..", report.name)
