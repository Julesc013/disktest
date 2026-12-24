"""A04/A11/A14–A16/A28. Ordered filesystem exercise on a private regular file."""
from dataclasses import replace
from io import BytesIO, StringIO
import os
from struct import pack_into
from unittest import TestCase, skipUnless
from unittest.mock import patch

from disktest import ext4
from disktest.controls import Command, ControlRequest, Effect, EffectReceipt
from disktest.evidence import replay
from disktest.records import Settlement
from disktest.report import export_prefix, verify_saved_report
from .test_ext4_file import TOOLS, header
from .test_scratch_file import ready, step
from .test_scratch_history import project

SIZE = 12 << 20
ORDER = "baseline label activity health read clear write flush compare wear verify post".split()


def trial(unit=512, **kwargs):
    return ready(unit, ext4=True, child_bytes=SIZE, **kwargs)


def tool(name, fd, identity):
    assert os.fstat(fd).st_size == SIZE
    if name == TOOLS[0]:
        raw = bytearray(header(identity))
        pack_into("<I", raw, 4, SIZE // 4096)
        os.pwrite(fd, raw, 1024)
        os.pwrite(fd, b"first", 0)
        os.pwrite(fd, b"last", SIZE-4)
    else:
        assert name == TOOLS[1] and os.pread(fd, 5, 0) == b"first" and os.pread(fd, 4, SIZE-4) == b"last"
    return 0


class OrderedExt4(TestCase):
    def finish(self, unit):
        with trial(unit) as (s, layout, worker, file, changes, live, root):
            first = 16384+2*unit
            scope = s.journal.history.preview.scratch
            self.assertTrue(scope.ext4)
            self.assertEqual(scope.extent, (first, first+SIZE))
            self.assertEqual(scope.child_limit, 2*SIZE)
            with patch.object(file, "write", wraps=file.write) as writes:
                for method in ORDER:
                    step(s, layout, worker, method)
                    if method == "label":
                        self.assertEqual(file.read(first+1080, 2), b"\x53\xef")
                        self.assertEqual(s.journal.history.child_bytes, SIZE)
                    if method == "clear":
                        self.assertEqual(file.read(0, file.capacity), bytes(file.capacity))
                        self.assertEqual(s.journal.history.child_bytes, 2*SIZE)
                back = file.capacity-first-SIZE
                pair = [(first+SIZE, back), (0, first)]
                self.assertEqual([(a[0], len(a[1])) for a, _ in writes.call_args_list],
                                 pair + [(first, SIZE)]*2 + pair + [(0, unit)])
            self.assertEqual(changes, [True, False])
            self.assertEqual(s.decision().grade, "PASS")
            self.assertTrue(s.control(ControlRequest(s.control_revision, None, Command.EXIT)))
            history = replay(root, s.journal_witness)
            self.assertTrue(history.verified)
            self.assertEqual(history.history.metadata_bytes, scope.limit)
            self.assertEqual(history.history.child_bytes, 25165824)
            self.assertEqual(history.history.sample_bytes, unit)
            self.assertEqual(history.history.principal_bytes, 0)
            output = StringIO()
            export_prefix(root, s.journal_witness, output)
            text = output.getvalue()
            self.assertIn("Temporary ext4  bytes [%d, %d)" % scope.extent, text)
            self.assertIn("Observed filesystem writes  25165824 bytes", text)
            self.assertIn("Result  PASS", text)
            self.assertEqual(verify_saved_report(root, BytesIO(text.encode())), "offline")
            return history.synced

    def test_fresh_independent_reader_and_cleanup_under_one_witness(self):
        for unit in (512, 4096):
            with self.subTest(unit=unit), patch.object(ext4, "_invoke", side_effect=tool) as invoke:
                rows = self.finish(unit)
                self.assertEqual([args[0] for args, _ in invoke.call_args_list], list(TOOLS))
                effects = [r.child for r in rows if type(r) is Settlement and r.child]
                self.assertEqual(len(effects), 2)
                self.assertEqual(effects[0], effects[1])
                self.assertTrue(effects[0].synced and effects[0].checked)
                self.assertEqual(project(rows).synced, rows)

    @skipUnless(all(os.access(name, os.X_OK) for name in TOOLS), "native e2fsprogs unavailable")
    def test_native_ext4_order_at_both_units(self):
        for unit in (512, 4096):
            with self.subTest(unit=unit):
                self.finish(unit)

    def test_only_the_reviewed_blank_extent_may_receive_an_image(self):
        with patch.object(ext4, "_invoke", side_effect=AssertionError("unapproved")):
            for options in (dict(unit=1024), dict(fault="dirty"), dict(child_bytes=SIZE-512),
                            dict(child_bytes=SIZE+512), dict(ext4=1)):
                args = dict(ext4=True, child_bytes=SIZE)
                args.update(options)
                with self.subTest(options=options), self.assertRaises((PermissionError, ValueError)):
                    with ready(**args):
                        self.fail("ineligible scope reached approval")
            with ready(child_bytes=SIZE) as row:
                for method in ORDER:
                    step(*row[:3], method)
                self.assertEqual(row[0].decision().grade, "PASS")
                self.assertEqual(row[0].journal.history.child_bytes, 0)

    def test_a_failed_staging_tool_never_changes_the_parent(self):
        with trial() as (s, layout, worker, file, changes, live, root):
            step(s, layout, worker, "baseline")
            with patch.object(ext4, "_invoke", return_value=1), patch.object(file, "write") as write:
                step(s, layout, worker, "label")
                write.assert_not_called()
            last = next(row for row in reversed(replay(root, s.journal_witness).synced) if type(row) is Settlement)
            self.assertEqual(last.effect, "absent")
            self.assertFalse(changes)
            self.assertNotIn("label", s.proofs)
            self.assertIsNone(s.decision().grade)

    def test_a_missing_child_write_receipt_permits_neither_absence_nor_completion(self):
        for stage in ("label", "clear"):
            with self.subTest(stage=stage), trial() as row, patch.object(ext4, "_invoke", tool):
                s, layout, worker, file, changes, live, root = row
                for method in ORDER[:ORDER.index(stage)]:
                    step(s, layout, worker, method)
                original = file.write
                def lose(offset, data):
                    result = original(offset, data)
                    return None if len(data) == SIZE else result
                with patch.object(file, "write", side_effect=lose):
                    t = step(s, layout, worker, stage)
                self.assertIs(t, s.effect_ticket)
                history = replay(root, s.journal_witness)
                self.assertTrue(history.history.unresolved)
                self.assertFalse(history.synced[-1].child.synced)
                self.assertEqual(history.history.child_bytes, SIZE if stage == "clear" else 0)
                self.assertEqual(changes, [True])
                for effect in (Effect.ABSENT, Effect.COMPLETE):
                    with self.assertRaises(PermissionError):
                        s.resolve_effect(EffectReceipt(t, s.plan.target, True, effect, "unproved"))
                self.assertIsNone(s.decision().grade)

    def test_checker_outage_can_be_settled_by_a_fresh_copy_without_parent_rewrite(self):
        for failure in ("temporary", "changed", "reported-error", "copy-changed"):
            with self.subTest(failure=failure), trial() as row:
                s, layout, worker, file, changes, live, root = row
                calls = []
                def unavailable(name, fd, identity):
                    calls.append(name)
                    if name == TOOLS[0]:
                        return tool(name, fd, identity)
                    if failure == "reported-error":
                        return 4
                    if failure == "copy-changed":
                        with open("/proc/self/fd/%d" % fd, "r+b") as alternate:
                            alternate.write(b"x")
                    raise OSError("cannot start checker")
                step(s, layout, worker, "baseline")
                with patch.object(ext4, "_invoke", unavailable):
                    ticket = step(s, layout, worker, "label")
                prefix = replay(root, s.journal_witness)
                self.assertTrue(prefix.history.unresolved)
                self.assertEqual(prefix.history.child_bytes, SIZE)
                self.assertFalse(prefix.synced[-1].child.checked)
                self.assertEqual(calls, list(TOOLS))
                if failure == "changed":
                    file.write(17408 + 8192, b"x")
                receipt = EffectReceipt(ticket, s.plan.target, True, Effect.COMPLETE, "repeat-check")
                with patch.object(file, "write", side_effect=AssertionError("repeat parent effect")), \
                        patch.object(ext4, "_invoke", side_effect=tool) as checker:
                    if failure != "temporary":
                        with self.assertRaises((ValueError, OSError)):
                            s.resolve_effect(receipt)
                        checker.assert_not_called()
                        observed = replay(root, s.journal_witness)
                        if failure == "changed":
                            self.assertTrue(observed.history.conflict)
                        else:
                            self.assertEqual(observed, prefix)
                        continue
                    self.assertTrue(s.resolve_effect(receipt))
                    self.assertTrue(s.resolve_effect(receipt))
                    self.assertEqual([a[0] for a, _ in checker.call_args_list], [TOOLS[1]])
                self.assertEqual(changes, [True])
                for method in ORDER[2:]:
                    step(s, layout, worker, method)
                history = replay(root, s.journal_witness)
                self.assertEqual(history.synced[:len(prefix.synced)], prefix.synced)
                self.assertEqual(history.history.child_bytes, 2*SIZE)
                self.assertEqual(history.history.review.decision.grade, "PASS")
                from disktest.records import Resolution
                proof, = (r for r in history.synced if type(r) is Resolution)
                self.assertTrue(proof.checked_child)
                with self.assertRaises(ValueError):
                    project(replace(r, checked_child=False) if r is proof else r for r in history.synced)

    def test_changed_child_is_never_cleared_or_hidden_by_a_sample(self):
        for stage in ("clear", "write", "verify"):
            with self.subTest(stage=stage), trial() as row, patch.object(ext4, "_invoke", tool):
                s, layout, worker, file, changes, live, root = row
                for method in ORDER[:ORDER.index(stage)]:
                    step(s, layout, worker, method)
                file.write(17408+SIZE-1, b"!")
                with patch.object(file, "write", side_effect=AssertionError("unexpected effect")):
                    step(s, layout, worker, stage)
                self.assertNotIn(stage, s.proofs)
                self.assertIsNone(s.decision().grade)
                self.assertEqual(changes, [True] if stage == "clear" else [True, False])

    def test_unverified_receipts_and_cross_image_removal_cannot_reach_pass(self):
        with patch.object(ext4, "_invoke", tool):
            rows = self.finish(512)
        for stage in ("label", "clear"):
            row, = (r for r in rows if type(r) is Settlement and r.intent.method == stage)
            for update in (None, dict(checked=False), dict(synced=False), dict(span=(0, SIZE)),
                           dict(uuid="0"*32), dict(digest="a"*64), dict(checked=1)):
                child = replace(row.child, **update) if update else None
                with self.subTest(stage=stage, update=update), self.assertRaises(ValueError):
                    project(replace(r, child=child) if r is row else r for r in rows)

    def test_tool_success_requires_an_integer_status(self):
        for command in TOOLS:
            for invalid in (None, 0.0, False):
                with self.subTest(command=command, invalid=invalid), trial() as row:
                    def wrong_status(name, fd, identity):
                        result = tool(name, fd, identity)
                        return invalid if name == command else result
                    with patch.object(ext4, "_invoke", wrong_status):
                        step(*row[:3], "baseline")
                        step(*row[:3], "label")
                    s = row[0]
                    self.assertNotIn("label", s.proofs)
                    self.assertEqual(s.journal.history.child_bytes, 0 if command == TOOLS[0] else SIZE)
                    self.assertEqual(row[4], [] if command == TOOLS[0] else [True])

    def test_staging_cannot_mask_a_changed_front_before_the_first_backup_update(self):
        with trial() as row:
            s, layout, worker, file, changes, live, root = row
            write = file.write
            def change(name, fd, identity):
                result = tool(name, fd, identity)
                write(0, b"!")
                return result
            with patch.object(ext4, "_invoke", change), patch.object(file, "write", wraps=write) as writes:
                step(s, layout, worker, "baseline")
                step(s, layout, worker, "label")
                writes.assert_not_called()
            self.assertEqual(s.journal.history.metadata_bytes, 0)
            self.assertEqual(changes, [])

    def test_receipt_with_untouched_child_never_counts_as_a_synced_copy(self):
        from disktest.disposable import SyncedWrite
        for stage in ("label", "clear"):
            with self.subTest(stage=stage), trial() as row, patch.object(ext4, "_invoke", tool):
                s, layout, worker, file, changes, live, root = row
                for method in ORDER[:ORDER.index(stage)]:
                    step(s, layout, worker, method)
                before = s.journal.history.child_bytes
                write = file.write
                def skip(offset, data):
                    return SyncedWrite((offset, offset+SIZE)) if len(data) == SIZE else write(offset, data)
                with patch.object(file, "write", skip):
                    step(s, layout, worker, stage)
                history = replay(root, s.journal_witness).history
                self.assertEqual(history.child_bytes, before)
                self.assertTrue(history.unresolved)
                self.assertFalse(history.last_child.synced)
                self.assertEqual(changes, [True])

    def test_a_read_order_does_not_permit_new_effects_on_the_cleared_child(self):
        from .test_scratch_history import change
        with patch.object(ext4, "_invoke", tool):
            rows = self.finish(512)
        first, end = rows[0].scratch.extent
        capacity = rows[0].blocks*512
        for method, span in (("write", (first, first+512)), ("write", (end-512, end)),
                             ("write", (capacity-512, capacity)), ("write", (0, 1024)),
                             ("zero", (0, 512)), ("pattern", (0, 512)), ("discard", (0, capacity))):
            with self.subTest(method=method, span=span), self.assertRaises(ValueError):
                project(change(r, "write", method=method, span=span) for r in rows)
        self.assertEqual(project(rows).history.review.decision.grade, "PASS")

    def test_no_parent_write_during_creation_is_not_evidence_of_continuous_ownership(self):
        for state in ("front", "backup", "child", "unchanged"):
            for status in (0, 1):
                if not status and state == "unchanged":
                    continue
                with self.subTest(state=state, status=status), trial() as row:
                    s, layout, worker, file, changes, live, root = row
                    first, end = s.journal.history.preview.scratch.extent
                    at = {"front":0, "backup":end, "child":first}.get(state)
                    write = file.write
                    def interrupt(name, fd, identity):
                        tool(name, fd, identity)
                        if at is not None:
                            write(at, b"!")
                        return status
                    step(s, layout, worker, "baseline")
                    with patch.object(ext4, "_invoke", interrupt), patch.object(file, "write") as issued:
                        ticket = step(s, layout, worker, "label")
                        issued.assert_not_called()
                    self.assertEqual(changes, [])
                    state_record = replay(root, s.journal_witness).history
                    self.assertEqual((state_record.metadata_bytes, state_record.child_bytes), (0, 0))
                    if at is None:
                        self.assertFalse(state_record.conflict or state_record.unresolved)
                        continue
                    with self.assertRaises(PermissionError):
                        s.resolve_effect(EffectReceipt(ticket, s.plan.target, True, Effect.ABSENT, "unissued"))
                    write(at, b"\0")
                    self.assertTrue(state_record.conflict and state_record.unresolved)
                    self.assertEqual(s.choose(100).method, "reconcile")
                    self.assertIsNone(s.decision().grade)

    def test_foreign_image_at_cleanup_never_becomes_retryable_by_restoration(self):
        with trial() as row, patch.object(ext4, "_invoke", tool):
            s, layout, worker, file, changes, live, root = row
            for method in ORDER[:ORDER.index("clear")]:
                step(s, layout, worker, method)
            file.write(17408, b"!")
            with patch.object(file, "write", side_effect=AssertionError("foreign cleanup")):
                ticket = step(s, layout, worker, "clear")
            file.write(17408, b"f")
            with self.assertRaises(PermissionError):
                s.resolve_effect(EffectReceipt(ticket, s.plan.target, True, Effect.ABSENT, "unissued"))
            self.assertTrue(replay(root, s.journal_witness).history.conflict)
