"""A04/A11/A14/A16/A28. Reconcile private layout effects before replay can credit them."""
from dataclasses import replace
from tempfile import TemporaryDirectory
from unittest import TestCase

from disktest.controls import Effect, EffectReceipt
from disktest.evidence import new_journal, replay
from disktest.model import Report
from disktest.records import Intent, Resolution, Review, ScratchScope, Settlement
from .test_scratch_file import ready, step


def finish(delayed=None):
    with ready() as (s, layout, worker, file, changes, live, root):
        for method in "baseline label activity health read clear write flush compare wear verify post".split():
            if method == delayed:
                ticket = s.launch(s.choose(0), s.plan.target, 0)
                assert layout.execute(ticket).result == "ok"
                s.settle(ticket, Report(s.plan.target, "unknown"), 0)
                assert s.resolve_effect(EffectReceipt(ticket, s.plan.target, True, Effect.COMPLETE, "both"))
            else:
                step(s, layout, worker, method)
        assert s.decision().grade == "PASS"
        return replay(root, s.journal_witness).synced


def project(records):
    with TemporaryDirectory() as root, new_journal(root) as store:
        for row in records:
            witness = getattr(store, type(row).__name__.lower())(row)
        return replay(root, witness)


def intent_of(row):
    return row if type(row) is Intent else getattr(row, "intent", None)


def change(row, stage, **updates):
    intent = intent_of(row)
    if not intent or stage and intent.method != stage:
        return row
    new = replace(intent, **updates)
    if type(row) is Intent:
        return new
    return replace(row, intent=new, span=new.span if row.effect == "complete" else row.span)


class ScratchHistory(TestCase):
    def test_a_complete_pair_needs_both_synced_charges_even_after_a_delayed_view(self):
        for delay in (None, "label", "clear"):
            rows = finish(delay)
            copy = project(rows)
            self.assertTrue(copy.verified)
            self.assertEqual(copy.synced, rows)
            self.assertEqual(copy.history.metadata_bytes, 68608)
            self.assertEqual(copy.history.review.decision.grade, "PASS")
            self.assertEqual(sum(type(r) is Resolution for r in rows), int(bool(delay)))
            for stage in ("label", "clear"):
                for count in (0, 16896, 34303, 34304.0):
                    with self.subTest(delay=delay, stage=stage, count=count), self.assertRaises(ValueError):
                        project(replace(r, metadata_bytes=count) if type(r) is Settlement
                                and r.intent.method == stage else r for r in rows)

    def test_review_cannot_replace_the_corresponding_pair_or_repeat_an_operation(self):
        rows = finish()
        for stage, other in (("label", "clear"), ("clear", "label")):
            def selected(r):
                return intent_of(r) and intent_of(r).method == stage

            for case, items in (
                ("omitted", (r for r in rows if not selected(r))),
                ("absent", (replace(r, effect="absent", metadata_bytes=0, span=None)
                            if type(r) is Settlement and selected(r) else r for r in rows)),
                ("other", (change(r, stage, method=other) for r in rows)),
                ("ticket", (replace(r, ticket=r.ticket+1) if type(r) is Review and r.method == stage
                            else r for r in rows)),
            ):
                with self.subTest(stage=stage, case=case), self.assertRaises(ValueError):
                    project(items)
        with self.assertRaises(ValueError):
            project(r for r in rows if not (intent_of(r) and intent_of(r).method in ("label", "clear")
                    or type(r) is Review and r.method in ("label", "clear")))

    def test_bind_intent_to_the_approved_target_unit_and_entire_image(self):
        rows = finish()
        header = rows[0]
        tail = rows[1:]
        other = ScratchScope.for_image(header.scratch.child, 4096, 65536)
        for fields in (dict(identity="OTHER"), dict(logical=4096, blocks=16), dict(blocks=129),
                       dict(scratch=other), dict(required=tuple(m for m in header.required if m != "clear"))):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                project((replace(header, **fields), *tail))
        for updates in (dict(target="a"*64), dict(span=(512, 65536)), dict(logical=4096)):
            with self.subTest(updates=updates), self.assertRaises(ValueError):
                project(change(r, None, **updates) for r in rows)
        plain = replace(header, scratch=None, required=tuple(m for m in header.required
                                                           if m not in ("label", "clear")))
        with self.assertRaises(ValueError):
            project((plain, *(replace(r, metadata_bytes=0) if type(r) is Settlement else r for r in tail)))
