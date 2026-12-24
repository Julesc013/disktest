"""A04/A11/A14/A16/A28. A short regular-file submission needs a fresh observation."""
from dataclasses import replace
import os
from unittest import TestCase
from unittest.mock import patch

from disktest import ext4
from disktest.controls import Effect, EffectReceipt
from disktest.disposable import UncertainWrite
from disktest.evidence import replay
from .test_ext4_order import ORDER, tool, trial
from .test_scratch_file import step


class ScratchShort(TestCase):
    def test_only_a_confirmed_prefix_under_continuing_custody_can_issue_the_suffix(self):
        for unit in (512, 4096):
            for index in range(7):
                for change in ("none", "namespace", "intent", "bytes"):
                    with self.subTest(unit=unit, index=index, change=change), trial(unit) as row:
                        self.exercise(row, index, change)

    def exercise(self, row, index, change):
        s, layout, worker, image, changes, live, root = row
        method = "label" if index < 3 else "clear" if index < 6 else "write"
        calls = []
        native, check = os.pwrite, s.check_pending_intent
        def submit(fd, data, offset):
            if fd != image._file_fd:
                return native(fd, data, offset)
            calls.append((offset, len(data)))
            if len(calls) != index+1:
                return native(fd, data, offset)
            end = len(data)//2
            count = native(fd, data[:end], offset)
            self.assertEqual(count, end)
            if change == "namespace":
                live[0] = replace(live[0], namespace="different")
            if change == "bytes":
                native(fd, bytes([data[0] ^ 1]), offset)
            return count
        def intent(ticket):
            if change == "intent" and len(calls) == index+1:
                raise PermissionError("intent unavailable after prefix")
            check(ticket)
        with patch.object(ext4, "_invoke", tool), patch.object(os, "pwrite", submit), \
                patch.object(s, "check_pending_intent", intent):
            for operation in ORDER:
                ticket = step(s, layout, worker, operation)
                if operation == method:
                    break
        start, count = calls[index]
        state = replay(root, s.journal_witness)
        self.assertTrue(state.verified)
        if change == "none":
            self.assertEqual(calls[index+1], (start+count//2, count//2))
            self.assertEqual(len(calls), 4 if index < 3 else 7 if index < 6 else 8)
            self.assertIn(method, s.proofs)
            self.assertFalse(state.history.unresolved)
        else:
            self.assertEqual(len(calls), index+1)
            self.assertTrue(state.history.unresolved)
            self.assertIsNone(s.decision().grade)
            with self.assertRaises(UncertainWrite) as error:
                image.barrier()
            self.assertEqual(error.exception.span, (start, start+count))
            for effect in (Effect.ABSENT, Effect.COMPLETE):
                with self.assertRaises(PermissionError):
                    s.resolve_effect(EffectReceipt(ticket, s.plan.target, True, effect, "unproved"))

    def test_repeated_returns_require_all_prior_fragments_and_the_untouched_suffix(self):
        for unit in (512, 4096):
            for index in range(7):
                for change in ("none", "earlier", "latest", "unwritten"):
                    with self.subTest(unit=unit, index=index, change=change), trial(unit) as row:
                        self.repeated(row, index, change)

    def repeated(self, row, index, change):
        s, layout, worker, image, changes, live, root = row
        method = "label" if index < 3 else "clear" if index < 6 else "write"
        calls, native = [], os.pwrite
        edits = []
        def submit(fd, data, offset):
            if fd != image._file_fd:
                return native(fd, data, offset)
            part = len(calls)-index
            calls.append((offset, len(data)))
            if part not in (0, 1):
                return native(fd, data, offset)
            count = native(fd, data[:3 if not part else 13], offset)
            if part and change != "none":
                position = calls[index][0] + {"earlier": 0, "latest": 15, "unwritten": 16}[change]
                marker = os.pread(fd, 1, position)[0] ^ 1
                if change == "unwritten" and marker == data[count]:
                    marker ^= 2
                edits.append((position, bytes([marker])))
                self.assertEqual(native(fd, edits[0][1], position), 1)
            return count
        with patch.object(ext4, "_invoke", tool), patch.object(os, "pwrite", submit):
            for op in ORDER:
                step(s, layout, worker, op)
                if op == method:
                    break
        state = replay(root, s.journal_witness)
        self.assertTrue(state.verified)
        start, length = calls[index]
        self.assertEqual(calls[index+1], (start+3, length-3))
        if change == "none":
            self.assertEqual(calls[index+2], (start+16, length-16))
            self.assertIn(method, s.proofs)
            self.assertFalse(state.history.unresolved)
        else:
            self.assertEqual(len(calls), index+2)
            self.assertEqual(image.read(edits[0][0], 1), edits[0][1])
            self.assertTrue(state.history.unresolved)
            self.assertIsNone(s.decision().grade)
            with self.assertRaises(UncertainWrite) as error:
                image.barrier()
            self.assertEqual(error.exception.span, (start, start+length))
