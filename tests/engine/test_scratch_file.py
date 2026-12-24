"""A02/A04/A11/A14/A16/A20. Materialised scratch transitions in private files."""
from contextlib import contextmanager
from dataclasses import replace
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from .bench import GOOD, RULES, ORDER, Report
from .test_guarded_dispatch import scope
from disktest.binding import guard
from disktest.disposable import disposable_file
from disktest.evidence import new_journal, replay
from disktest.file_provider import FileWorker
from disktest.intake import Intake
from disktest.layout import inspect
from disktest.model import LayoutObservation, LayoutState
from disktest.topology import Block, Edge, Use


@contextmanager
def ready(unit=512, *, fault="", ext4=False, child_bytes=None):
    from disktest.scratch import ScratchFile, Reservation
    view = scope()
    count = max(1, 16384//unit)
    blocks = 128 if child_bytes is None else 3+2*count+child_bytes//unit
    disk = replace(view.target, media="ssd", blocks=blocks, logical=unit)
    graph = replace(view.graph, edges=(), blocks=tuple(n for n in view.graph.blocks if n.physical))
    child = Block((8, 1), 11, "synthetic-part", False)
    claim = Reservation(child, (2+count, blocks-1-count))
    if ext4 is not False:
        claim = replace(claim, ext4=ext4)
    with TemporaryDirectory() as root, disposable_file(disk.blocks*unit) as file, new_journal(root) as store:
        if fault == "dirty":
            file.write((2+count)*unit+123, b"x")
        blank = replace(view, target=disk, graph=graph, handle=file)
        live = [blank]
        changes = []
        def observe_change(create):
            changes.append(create)
            if not create:
                if fault != "late-removal":
                    live[0] = blank
                return
            node = replace(child, instance=12) if fault == "replacement" else child
            use = (Use(node.device, "mount"),) if fault == "mounted" else ()
            model = replace(graph, blocks=graph.blocks+(node,), uses=use,
                            edges=(Edge(node.device, view.device, "partition"),))
            mapped = replace(claim, span=(1, 3)) if fault == "geometry" else claim
            if fault != "missing":
                live[0] = replace(blank, graph=model, mapping=mapped)
        with guard(root, lambda: live[0], reserve=claim) as held:
            ui = Intake(RULES, allow_writes=True, scratch=True, journal=store,
                        session_id="1a"*16, binding=held)
            ui.answer(disk)
            ui.answer(GOOD, layout=LayoutObservation(disk, LayoutState.BLANK))
            for answer in (ORDER.number, ORDER.brand, "none", "approve"):
                ui.answer(answer)
            s = ui.session
            yield s, ScratchFile(s, file, observe_change), FileWorker(s, file), file, changes, live, root


def step(s, scratch, worker, name):
    action = s.choose(0)
    if action.method != name:
        raise AssertionError((action, name))
    t = s.launch(action, s.plan.target, 0)
    if name in ("label", "clear"):
        reply = scratch.execute(t)
    elif name in ("baseline", "health", "wear", "post", "activity"):
        reply = Report(s.plan.target, "ok", GOOD if name != "activity" else None)
    else:
        reply = worker.execute(t)
    s.settle(t, reply, 0)
    return t


class ScratchFileTrial(TestCase):
    def test_paired_layout_creation_and_removal_preserve_intervening_bytes(self):
        for unit in (512, 1024, 2048, 4096, 8192, 16384, 32768, 65536):
            with self.subTest(unit=unit), ready(unit) as (s, scratch, worker, file, changes, live, root):
                sentinel = bytes([0x5a])*unit
                file.write(50*unit, sentinel)
                for op in ("baseline", "label"):
                    t = step(s, scratch, worker, op)
                self.assertFalse(s.lost)
                self.assertEqual(inspect(file, unit).kind, "gpt")
                self.assertEqual(s.binding.scope[0].dependants, ((8, 1),))
                with self.assertRaises((ValueError, PermissionError)):
                    scratch.execute(t)
                for op in "activity health read clear write flush compare wear verify post".split():
                    step(s, scratch, worker, op)
                self.assertEqual(s.choose(0).method, "review")
                self.assertEqual(s.decision().grade, "PASS")
                self.assertEqual(s.binding.scope[0].dependants, ())
                self.assertEqual(changes, [True, False])
                self.assertEqual(file.read(unit, 49*unit), bytes(49*unit))
                self.assertEqual(file.read(50*unit, unit), sentinel)
                self.assertEqual(file.read(51*unit, 77*unit), bytes(77*unit))
                synced = replay(root, s.journal_witness)
                self.assertEqual(synced.history.review.decision, s.decision())
                self.assertEqual(synced.history.metadata_bytes, 2*(3*unit+2*max(unit, 16384)))

    def test_foreign_child_missing_view_mount_or_mapping_never_grants_creation(self):
        for kind in ("replacement", "missing", "mounted", "geometry"):
            with self.subTest(kind=kind), ready(fault=kind) as (s, scratch, worker, file, changes, live, root):
                step(s, scratch, worker, "baseline")
                step(s, scratch, worker, "label")
                self.assertNotIn("label", s.proofs)
                self.assertIsNone(s.decision().grade)
                self.assertTrue(replay(root, s.journal_witness).history.unresolved)
                self.assertEqual(s.attempts["read"], 0)
                self.assertEqual(changes, [True])

    def test_clear_never_rewrites_foreign_bytes_or_repeats_a_notification(self):
        for kind in ("altered", "late-removal"):
            with self.subTest(kind=kind), ready(fault=kind) as (s, scratch, worker, file, changes, live, root):
                for op in "baseline label activity health read".split():
                    step(s, scratch, worker, op)
                if kind == "altered":
                    file.write(127*512+91, b"X")
                    with patch.object(file, "write", side_effect=AssertionError("foreign overwrite")):
                        step(s, scratch, worker, "clear")
                    self.assertEqual(changes, [True])
                else:
                    step(s, scratch, worker, "clear")
                    self.assertEqual(changes, [True, False])
                self.assertNotIn("clear", s.proofs)
                self.assertIsNone(s.decision().grade)
                self.assertTrue(replay(root, s.journal_witness).history.unresolved)
                self.assertNotEqual(s.choose(10).method, "clear")

    def test_cut_between_copies_keeps_the_known_write_and_refuses_absence(self):
        from disktest.controls import Effect, EffectReceipt
        from disktest.records import Resolution
        for stage in ("label", "clear"):
            with self.subTest(stage=stage), ready() as (s, scratch, worker, file, changes, live, root):
                step(s, scratch, worker, "baseline")
                if stage == "clear":
                    for op in "label activity health read".split():
                        step(s, scratch, worker, op)
                before = s.journal.history.metadata_bytes
                call = file.write
                def interrupt(off, data):
                    if off == 0:
                        raise OSError("front write not started")
                    return call(off, data)
                with patch.object(file, "write", side_effect=interrupt):
                    t = step(s, scratch, worker, stage)
                self.assertIs(s.effect_ticket, t)
                confirmed = replay(root, s.journal_witness).history
                self.assertTrue(confirmed.unresolved)
                self.assertEqual(confirmed.metadata_bytes, before + 16384 + 512)
                with self.assertRaises(PermissionError):
                    s.resolve_effect(EffectReceipt(t, s.plan.target, True, Effect.ABSENT, "contradicted"))
                with self.assertRaises(ValueError):
                    s.journal.resolution(Resolution(confirmed.last, "absent", None, "contradicted"))
                self.assertEqual(changes, [] if stage == "label" else [True])
                self.assertEqual(s.choose(100).method, "reconcile")

    def test_a_lagging_view_can_be_reobserved_without_repeating_any_metadata_write(self):
        from disktest.controls import Effect, EffectReceipt
        with ready(fault="late-removal") as (s, scratch, worker, file, changes, live, root):
            blank = live[0]
            for op in "baseline label activity health read clear".split():
                t = step(s, scratch, worker, op)
            self.assertIs(s.effect_ticket, t)
            done = EffectReceipt(t, s.plan.target, True, Effect.COMPLETE, "independent-copies")
            with patch.object(file, "write", side_effect=AssertionError("repeat")):
                with self.assertRaises(PermissionError):
                    s.resolve_effect(done)
                live[0] = blank
                self.assertTrue(s.resolve_effect(done))
            self.assertEqual(changes, [True, False])
            for op in "write flush compare wear verify post".split():
                step(s, scratch, worker, op)
            self.assertEqual(s.decision().grade, "PASS")
            self.assertEqual(s.attempts["clear"], 1)
            self.assertEqual(replay(root, s.journal_witness).history.metadata_bytes, 2*(32768+3*512))

    def test_change_between_notification_and_receipt_never_certifies_the_old_pair(self):
        with ready() as (s, scratch, worker, file, changes, live, root):
            step(s, scratch, worker, "baseline")
            t = s.launch(s.choose(0), s.plan.target, 0)
            response = scratch.execute(t)
            moved = file.path.with_name("moved")
            file.path.rename(moved)
            try:
                s.settle(t, response, 0)
                self.assertTrue(s.lost)
                self.assertIs(s.effect_ticket, t)
                self.assertTrue(replay(root, s.journal_witness).history.unresolved)
            finally:
                moved.rename(file.path)

    def test_preview_records_exact_both_end_ranges_and_approved_envelope(self):
        from io import StringIO
        from disktest.operator_io import export_prefix
        for unit in (512, 4096):
            with ready(unit) as (s, scratch, worker, file, changes, live, root):
                preview = replay(root, s.journal_witness).history.preview
                end = 128*unit
                self.assertEqual(preview.scratch.regions, ((0, 16384+2*unit), (end-16384-unit, end)))
                self.assertEqual(preview.scratch.child, (8, 1))
                self.assertEqual(preview.scratch.limit, 2*(32768+3*unit))
                stream = StringIO()
                export_prefix(root, s.journal_witness, stream)
                for marker in ("Scratch metadata", str(preview.scratch.limit), "8:1", str(end-16384-unit)):
                    self.assertIn(marker, stream.getvalue())
                self.assertEqual(changes, [])

    def test_reservation_is_mandatory_and_the_inspected_bytes_must_still_be_blank(self):
        from disktest.scratch import Reservation
        for case in ("missing", "changed", "wrong-geometry", "already-occupied"):
            with self.subTest(case=case), TemporaryDirectory() as root, disposable_file(128*512) as file:
                source = scope()
                disk = replace(source.target, media="ssd", blocks=128)
                graph = replace(source.graph, blocks=tuple(n for n in source.graph.blocks if n.physical), edges=())
                blank = replace(source, graph=graph, target=disk, handle=file)
                number = (8, 16) if case == "already-occupied" else (8, 1)
                claim = Reservation(Block(number, 11, "scratch", False), (34, 95))
                if case == "wrong-geometry":
                    claim = replace(claim, span=(35, 95))
                if case == "missing":
                    claim = None
                with self.assertRaises(PermissionError):
                    with new_journal(root) as store, guard(root, lambda: blank, reserve=claim) as held:
                        ui = Intake(RULES, allow_writes=True, scratch=True, journal=store,
                                    session_id="a0"*16, binding=held)
                        ui.answer(disk)
                        ui.answer(GOOD, layout=LayoutObservation(disk, LayoutState.BLANK))
                        for value in (ORDER.number, ORDER.brand, "none"):
                            ui.answer(value)
                        if case == "changed":
                            file.write(127*512, b"EFI PART")
                        ui.answer("approve")
                self.assertEqual(file.read(0, 512), bytes(512))

    def test_equivalent_reopen_preserves_cost_and_a_new_trial_cannot_refill_it(self):
        from disktest.controls import Command, ControlRequest
        from disktest.policy import plan
        with ready() as (s, scratch, worker, file, changes, live, root):
            for op in "baseline label activity health read clear write flush compare wear verify post".split():
                step(s, scratch, worker, op)
            self.assertEqual(s.decision().grade, "PASS")
            charged = s.journal.history.metadata_bytes
            self.assertTrue(s.control(ControlRequest(s.control_revision, None, Command.REOPEN)))
            changed = replace(s.plan.order, long_step="read")
            another = plan(s.plan.target, changed, RULES,
                           layout=LayoutObservation(s.plan.target, LayoutState.BLANK))
            with self.assertRaises(PermissionError):
                s.preview_reopen(another)
            s.approve_reopen(s.preview_reopen())
            step(s, scratch, worker, "post")
            self.assertEqual(s.decision().grade, "PASS")
            self.assertEqual(s.journal.history.metadata_bytes, charged)
            self.assertEqual(changes, [True, False])
