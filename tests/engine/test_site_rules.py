"""W14-01 · A05/A10. Site defaults never grant an operation."""
from dataclasses import replace
import json
from tempfile import TemporaryDirectory
from unittest import TestCase

from disktest.binding import guard
from disktest.echo import plan_rows
from disktest.evidence import new_journal, replay
from disktest.intake import Intake
from disktest.model import LayoutObservation, LayoutState
from disktest.policy import plan
from disktest.report import workload
from disktest.workshop import _rules
from .bench import GOOD, HDD, ORDER
from .test_guarded_dispatch import DISK, scope


PREFER = dict(id="hp-read", enabled=True, when={"order.brand":["hp","HPE"], "drive.media":["hdd"]},
              defaults={"long_step":"read"})
PROTECT = dict(id="preserve", enabled=True, when={"drive.maker":["HPE"]}, forbid=["media_change"])


def source(*rules, target=HDD):
    return json.dumps(dict(json.loads(_rules(target)[0]), rules=rules))


def resolve(*rules, target=HDD, order=ORDER, state=LayoutState.BLANK):
    return plan(target, order, source(*rules, target=target), layout=LayoutObservation(target, state))


class SiteRules(TestCase):
    def test_optional_default_applies_only_to_auto_and_preserves_the_sample(self):
        for name, expected in ((" HP ","read"), ("hpE","read"), ("HPE-2","zero"), ("","zero")):
            selected = resolve(PREFER, order=replace(ORDER,brand=name))
            self.assertEqual(selected.surface, expected)
            self.assertFalse(selected.transfer)
            self.assertIn("write", selected.procedure.required)
            self.assertEqual(selected.rule_ids, ("hp-read",) if expected == "read" else ())
            selected.validate()
        self.assertEqual(resolve(PREFER, order=replace(ORDER,long_step="verify")).surface, "pattern")
        self.assertEqual(resolve(dict(PREFER,enabled=False)).surface, "zero")
        self.assertTrue(resolve(PREFER, state=LayoutState.LABELLED).transfer)
        self.assertTrue(resolve(PREFER, target=replace(HDD,brand="EMC")).transfer)

    def test_no_condition_can_remove_a_write_prohibition_or_raise_an_allowance(self):
        for mode in ("auto","read","verify","write"):
            for brand in ("", "HPE", "Another"):
                selected = resolve(PREFER, PROTECT, order=replace(ORDER,brand=brand,long_step=mode))
                self.assertIn("preserve", selected.transfer)
        limited = dict(PROTECT,forbid=["principal_write"])
        self.assertIsNone(resolve(limited, PREFER).transfer)
        self.assertIn("preserve",resolve(limited, order=replace(ORDER,long_step="verify")).transfer)
        ssd = replace(HDD,media="ssd")
        insist = dict(PREFER,when={"drive.media":["ssd"]},defaults={"long_step":"write"})
        self.assertIn("exceeds",resolve(insist,target=ssd).transfer)

    def test_typed_units_and_unknown_facts_defer_only_affected_effects(self):
        check = dict(PROTECT,when={"drive.physical_bytes":[4096], "drive.logical_bytes":[512],
                                    "drive.pi":[0], "drive.layout":["blank"]},forbid=["principal_write"])
        self.assertIn("unknown", resolve(check).transfer)
        self.assertFalse(resolve(check,order=replace(ORDER,long_step="read")).transfer)
        self.assertFalse(resolve(check,target=replace(HDD,physical=512)).transfer)
        self.assertIn("preserve",resolve(check,target=replace(HDD,physical=4096)).transfer)
        self.assertFalse(resolve(dict(check,when={"drive.model":["A"],"drive.media":["ssd"]})).transfer)
        self.assertEqual(resolve(dict(PREFER,when={"drive.model":["A"]})).surface,"zero")

    def test_conflicts_do_not_depend_on_rule_order_and_explicit_work_is_preserved(self):
        other = dict(PREFER,id="else",defaults={"long_step":"verify"})
        for rows in ((PREFER,other),(other,PREFER)):
            self.assertIn("explicit",resolve(*rows).transfer)
            proposed = resolve(*rows,order=replace(ORDER,long_step="write"))
            self.assertFalse(proposed.transfer)
            self.assertEqual(proposed.rule_ids,("else","hp-read"))

    def test_unknown_fields_bad_types_and_duplicate_values_fail_even_when_disabled(self):
        for invalid in (dict(enabled=1),dict(id="bad name"),dict(when={}),dict(when={"drive.logical_bytes":[True]}),
                        dict(when={"other":["HPE"]}),dict(when={"order.brand":["HP","hp"]}),
                        dict(when={"drive.pi":[4]}),dict(when={"drive.media":["tape"]}),
                        dict(defaults={"long_step":"auto"}),dict(defaults={"approve":True}),
                        dict(forbid=["unknown"]),dict(forbid=[]),dict(skip=["verify"])):
            item = dict(PREFER,enabled=False)
            item.update(invalid)
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                resolve(item)
        with self.assertRaises(ValueError):
            resolve(PREFER, PREFER)

    def test_labelled_drive_never_guesses_the_order_brand_during_selection(self):
        from unittest.mock import patch
        from disktest import workshop
        from .test_received_partitions import incoming, mbr
        for field, brand, blocked in (("order.brand","Other",False), ("order.brand","HPE",True),
                                      ("drive.maker","Other",True), ("order.brand",None,True)):
            rule = dict(PROTECT, when={field: ["HPE"]}, forbid=["principal_write"])
            template = dict(json.loads(workshop._TEMPLATE),rules=[rule])
            with self.subTest(field=field, brand=brand), patch.object(
                    workshop, "_TEMPLATE", json.dumps(template).encode()), incoming(mbr(4096)) as (order,image,calls):
                self.assertEqual(order.drive.target.brand, "HPE")
                self.assertIn("verify",order.workloads)
                self.assertNotIn("read",order.workloads)
                ui = order.intake(long_step="verify")
                ui.answer("REF")
                ui.answer(brand)
                self.assertEqual(bool(ui.preview.transfer),blocked)
                self.assertEqual("verify" in ui.available_workloads(order.workloads),not blocked)
                self.assertEqual(image.read_bytes(),mbr(4096))
                self.assertFalse(calls)

    def test_approval_and_saved_preview_bind_the_same_rule_selection(self):
        live = scope()
        with TemporaryDirectory() as root, new_journal(root) as journal, guard(root,lambda:live) as binding:
            ui = Intake(source(PREFER,target=DISK),allow_writes=True,journal=journal,
                        session_id="site", binding=binding)
            ui.answer(DISK)
            ui.answer(GOOD, layout=LayoutObservation(DISK,LayoutState.BLANK))
            for reply in ("job","HP","none"):
                ui.answer(reply)
            original = ui.preview
            saved = replay(root,ui.preview_witness).synced[0]
            self.assertEqual(saved.rule_ids,("hp-read",))
            self.assertTrue(any("hp-read" in line.text for line in plan_rows(saved)))
            self.assertTrue(any("hp-read" in line for line in workload(saved)))
            with self.assertRaises(PermissionError):
                replace(original,rule_ids=()).validate()
            ui.edit(long_step="verify")
            with self.assertRaises(PermissionError):
                ui.start(original)
