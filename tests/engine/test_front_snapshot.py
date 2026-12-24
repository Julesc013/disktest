"""A04/A11/A14/A16/A28. A live read interruption is distinct from a lost write."""
from dataclasses import replace
import errno
from io import BytesIO, StringIO
import os
from unittest import TestCase
from unittest.mock import patch

from disktest import ext4
from disktest.controls import Command, ControlRequest, Effect, EffectReceipt
from disktest.evidence import replay
from disktest.records import Settlement
from disktest.report import export_prefix, verify_saved_report
from .test_ext4_order import ORDER, tool, trial
from .test_scratch_exclusion import peer
from .test_scratch_file import ready, step
from .test_scratch_history import project
from .test_scratch_receipts import reach


class FrontSnapshot(TestCase):
    def test_live_primary_snapshot_after_a_synced_backup(self):
        for unit in (512, 4096):
            for stage in ("label", "clear"):
                for fault in ("none", "short", "interrupt", "busy", "pieces", "end", "lost-return",
                              "empty", "error", "bad-prefix", "bad-backup", "wrong", "stall", "invalid",
                              "namespace", "intent", "peer"):
                    with self.subTest(unit=unit, stage=stage, fault=fault), ready(unit) as row:
                        self.exercise(row, stage, fault)

    def test_filesystem_copy_and_erasure_are_never_repeated(self):
        for unit in (512, 4096):
            for stage in ("label", "clear"):
                for fault in ("short", "bad-child", "late-child", "lost-return"):
                    with self.subTest(unit=unit, stage=stage, fault=fault), trial(unit) as row, \
                            patch.object(ext4, "_invoke", tool):
                        self.exercise(row, stage, fault)

    def exercise(self, row, stage, fault):
        s, layout, worker, image, changes, live, folder = row
        reach(row, stage)
        scope = s.journal.history.preview.scratch
        before = s.journal.history.metadata_bytes
        write, submit, read, vector = image.write, os.pwrite, os.pread, os.preadv
        check = s.check_pending_intent
        (back, backup), (front, primary) = layout.windows
        size, child = len(primary), scope.extent[0]
        observed, requests, alternate, copies = [], [], [], []

        def alter(fd, pos):
            marker = bytes([read(fd, 1, pos)[0] ^ 1])
            self.assertEqual(submit(fd, marker, pos), 1)

        def snapshot(fd, count, offset):
            raw = read(fd, count, offset)
            if fd != image._file_fd or observed:
                return raw
            observed.append((offset, count))
            if fault in ("bad-backup", "bad-child"):
                alter(fd, child if fault == "bad-child" else back)
                return raw
            if fault == "end":
                self.assertTrue(s.control(ControlRequest(s.control_revision, s.active.sequence, Command.END)))
            if fault in ("interrupt", "busy", "error"):
                raise OSError({"interrupt": errno.EINTR, "busy": errno.EAGAIN, "error": errno.EIO}[fault], fault)
            if fault == "empty":
                return b""
            if fault == "bad-prefix":
                return bytes([raw[0] ^ 1])
            return raw if fault == "none" else raw[:3]

        def reread(fd, buffers, offset):
            self.assertEqual(fd, image._file_fd)
            self.assertEqual(len(buffers), 1)
            alternate.append((offset, len(buffers[0])))
            if fault == "stall":
                return 0
            if fault == "invalid":
                return True
            if fault == "pieces" and not offset:
                return vector(fd, [buffers[0][:7]], offset)
            count = vector(fd, buffers, offset)
            if fault == "wrong":
                buffers[0][-1] ^= 1
            if fault == "late-child":
                alter(fd, child)
            if fault == "namespace":
                live[0] = replace(live[0], namespace="changed")
            if fault == "peer":
                self.assertEqual(peer(image.path), "blocked")
            return count

        def intent(ticket):
            if fault == "intent" and alternate:
                raise PermissionError("intent unavailable on return")
            check(ticket)

        def issue(fd, data, offset):
            if fd == image._file_fd:
                (copies if offset == child else requests).append((offset, len(data)))
            return submit(fd, data, offset)

        def transfer(offset, data):
            if offset or len(data) != size:
                return write(offset, data)
            with patch.object(os, "pread", snapshot), patch.object(os, "preadv", reread):
                result = write(offset, data)
                if fault == "lost-return":
                    raise OSError("issued, receipt lost")
                return result

        with patch.object(image, "write", transfer), patch.object(os, "pwrite", issue), \
                patch.object(s, "check_pending_intent", intent):
            ticket = step(s, layout, worker, stage)
        self.assertEqual(observed, [(front, size)])
        recovered = fault in ("short", "interrupt", "busy", "pieces", "end", "lost-return")
        success = fault == "none" or (recovered and fault != "lost-return")
        self.assertEqual(requests, [(back, len(backup))] + ([(front, size)] if success or recovered else []))
        self.assertEqual(copies, [(child, scope.extent[1]-child)] if scope.ext4 and
                         (stage == "clear" or success) else [])
        if fault in ("none", "empty", "error", "bad-prefix", "bad-backup", "bad-child"):
            self.assertEqual(alternate, [])
        else:
            self.assertEqual(alternate, [(front, size)] + ([(7, size-7)] if fault == "pieces" else []))
        state = replay(folder, s.journal_witness)
        self.assertTrue(state.verified)
        self.assertEqual(state.history.metadata_bytes, before+len(backup)+(size if success else 0))
        row = [r for r in state.synced if type(r) is Settlement][-1]
        prefix = 0 if fault in ("interrupt", "busy") else 3 if recovered else None
        self.assertEqual(getattr(row, "front_read_prefix", None), prefix)
        if not success:
            self.assertIsNone(s.decision().grade)
            self.assertTrue(state.history.unresolved)
            self.assertEqual(state.history.pending_metadata, (0, size))
            for effect in (Effect.ABSENT, Effect.COMPLETE):
                with self.assertRaises(PermissionError):
                    s.resolve_effect(EffectReceipt(ticket, s.plan.target, True, effect, "unconfirmed"))
            return
        self.assertIn(stage, s.proofs)
        self.assertIsNone(state.history.pending_metadata)
        if fault == "end":
            self.assertIsNotNone(s.stop)
            return
        for name in ORDER[ORDER.index(stage)+1:]:
            step(s, layout, worker, name)
        self.assertEqual(changes, [True, False])
        self.assertEqual(s.decision().grade, "PASS")
        self.assertTrue(s.control(ControlRequest(s.control_revision, None, Command.EXIT)))
        final = replay(folder, s.journal_witness)
        self.assertTrue(final.verified)
        self.assertEqual(final.history.metadata_bytes, scope.limit)
        self.assertEqual(final.history.child_bytes, scope.child_limit)
        out = StringIO()
        export_prefix(folder, s.journal_witness, out)
        self.assertEqual(out.getvalue().count("Primary pre-write read recovered"), int(recovered))
        self.assertEqual(verify_saved_report(folder, BytesIO(out.getvalue().encode())), "offline")
        if fault == "short" and not scope.ext4:
            self.assertEqual(project(final.synced).synced, final.synced)
            sample = next(r for r in final.synced if type(r) is Settlement and r.intent.method == "write")
            for target, value in ((sample, 0), (row, -1), (row, size), (row, True), (row, 1.0)):
                with self.assertRaises(ValueError):
                    project([replace(r, front_read_prefix=value) if r == target else r for r in final.synced])
