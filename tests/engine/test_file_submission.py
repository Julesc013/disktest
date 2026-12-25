"""A04/A11/A14/A16/A24/A28. The initial snapshot can block too."""
from dataclasses import replace
import os
from unittest import TestCase
from unittest.mock import patch

from disktest import ext4
from disktest.controls import Command
from disktest.evidence import replay
from disktest.execution import control
from disktest.records import Settlement
from .test_ext4_order import ORDER, tool, trial
from .test_scratch_file import ready, step


class Snapshot(TestCase):
    def test_only_a_live_first_request_can_withdraw_before_the_system_call(self):
        for unit in (512, 4096):
            for stage in ("label", "write", "clear"):
                for fault in ("none", "end", "interrupt", "short", "error", "after"):
                    with self.subTest(unit=unit, stage=stage, fault=fault), ready(unit) as row:
                        self.first(row, stage, fault)

    def first(self, row, stage, fault):
        s, layout, worker, image, changes, live, root = row
        for op in ORDER[:ORDER.index(stage)]:
            step(s, layout, worker, op)
        stop, calls, observed = [], [], []
        pread, pwrite, write = os.pread, os.pwrite, image.write
        def snapshot(fd, length, offset):
            data = pread(fd, length, offset)
            if fd == image._file_fd and not observed:
                observed.append((offset, length))
                if fault == "end":
                    self.assertTrue(control(s, Command.END))
                if fault == "interrupt":
                    stop.append(True)
                if fault == "short":
                    return data[:-1]
                if fault == "error":
                    raise OSError("unavailable initial image")
            return data
        def issue(fd, data, offset):
            count = pwrite(fd, data, offset)
            if fd == image._file_fd:
                calls.append((offset, count))
                if fault == "after":
                    raise OSError("the system call already ran")
            return count
        def transfer(offset, data):
            with patch.object(os, "pread", snapshot), patch.object(os, "pwrite", issue):
                return write(offset, data)
        ticket = s.launch(s.choose(0), s.plan.target, 0, cancelled=lambda: bool(stop))
        with patch.object(image, "write", transfer):
            reply = (worker if stage == "write" else layout).execute(ticket)
        s.settle(ticket, reply, 0)
        self.assertEqual(len(observed), 1)
        history = replay(root, s.journal_witness)
        self.assertTrue(history.verified)
        last = [r for r in history.synced if type(r) is Settlement][-1]
        if fault == "after":
            self.assertEqual(calls, observed)
            self.assertTrue(history.history.unresolved)
            self.assertIsNone(s.decision().grade)
            return
        if fault in ("none", "end", "interrupt") and (fault == "none" or stage == "clear"):
            self.assertEqual(len(calls), 1 if stage == "write" else 2)
            self.assertEqual(last.effect, "complete")
            return
        self.assertEqual(calls, [])
        self.assertEqual(last.effect, "absent")
        self.assertFalse(s.possible or s.lost or history.history.unresolved or last.pending_metadata)
        self.assertEqual(history.history.sample_bytes, 0)
        image.barrier()
        if fault in ("short", "error"):
            # A later ticket can finish the operation without a duplicate write.
            now = 100
            action = s.choose(now)
            self.assertEqual(action.method, stage)
            retry = s.launch(action, s.plan.target, now)
            self.assertGreater(retry.sequence, ticket.sequence)
            s.settle(retry, (worker if stage == "write" else layout).execute(retry), now)
            self.assertIn(stage, s.proofs)

    def test_binding_change_inside_initial_or_continuation_read_blocks_that_call(self):
        for unit in (512, 4096):
            for index in range(7):
                for suffix in (False, True):
                    with self.subTest(unit=unit, index=index, suffix=suffix), trial(unit) as row:
                        self.change(row, index, suffix)

    def change(self, row, index, suffix):
        s, layout, worker, image, changes, live, root = row
        pread, pwrite, write = os.pread, os.pwrite, image.write
        starts, calls, reads = [], [], []
        def snapshot(fd, length, offset):
            data = pread(fd, length, offset)
            if fd == image._file_fd and len(starts) == index+1:
                reads.append((offset, length))
                # The primary now reobserves the backup and any child
                # before its first write. Anchor the continuation to the
                # actual three submitted bytes, independent of read count.
                if len(calls) == index+suffix:
                    live[0] = replace(live[0], namespace="different")
            return data
        def issue(fd, data, offset):
            if fd == image._file_fd:
                calls.append(offset)
                if suffix and len(calls) == index+1:
                    data = data[:3]
            return pwrite(fd, data, offset)
        def transfer(offset, data):
            starts.append(offset)
            with patch.object(os, "pread", snapshot), patch.object(os, "pwrite", issue):
                return write(offset, data)
        stage = "label" if index < 3 else "clear" if index < 6 else "write"
        with patch.object(ext4, "_invoke", tool), patch.object(image, "write", transfer):
            for op in ORDER:
                step(s, layout, worker, op)
                if op == stage:
                    break
        self.assertEqual(live[0].namespace, "different")
        self.assertGreaterEqual(len(reads), 1 + suffix)
        self.assertEqual(calls, starts[:index+suffix])
        self.assertIsNone(s.decision().grade)
        self.assertNotIn(stage, s.proofs)
        self.assertTrue(s.lost or s.possible)
        self.assertTrue(replay(root, s.journal_witness).verified)

    def test_a_return_value_cannot_withdraw_an_issued_request_or_certify_no_call(self):
        from disktest.disposable import SyncedWrite, UNISSUED
        for stage in ("label", "clear", "write"):
            for kind in ("real", "false-withdrawal", "no-call"):
                with self.subTest(stage=stage, kind=kind), ready() as row:
                    s, layout, worker, image, changes, live, root = row
                    for op in ORDER[:ORDER.index(stage)]:
                        step(s, layout, worker, op)
                    write, issued = image.write, []
                    def replace_reply(offset, data):
                        if kind == "no-call":
                            return SyncedWrite((offset, offset+len(data)))
                        receipt = write(offset, data)
                        issued.append(receipt.span)
                        return UNISSUED if kind == "false-withdrawal" else receipt
                    with patch.object(image, "write", replace_reply):
                        ticket = step(s, layout, worker, stage)
                    state = replay(root, s.journal_witness)
                    self.assertTrue(state.verified)
                    last = [r for r in state.synced if type(r) is Settlement][-1]
                    if kind == "real":
                        self.assertEqual(last.effect, "complete")
                        self.assertIn(stage, s.proofs)
                        continue
                    self.assertEqual(len(issued), int(kind == "false-withdrawal"))
                    self.assertEqual(last.effect, "unknown")
                    self.assertIs(s.effect_ticket, ticket)
                    self.assertTrue(state.history.unresolved)
                    self.assertIsNone(s.decision().grade)
                    if stage == "write":
                        self.assertEqual(state.history.sample_bytes, 512)
                    else:
                        self.assertIsNotNone(last.pending_metadata)

    def test_first_cleanup_snapshot_preserves_verified_child_until_the_erase_is_issued(self):
        from .test_ext4_order import SIZE
        for unit in (512, 4096):
            for fault in ("none", "short", "error", "after"):
                with self.subTest(unit=unit, fault=fault), trial(unit) as row, patch.object(ext4, "_invoke", tool):
                    self.cleanup(row, fault, SIZE)

    def cleanup(self, row, fault, size):
        s, layout, worker, image, changes, live, root = row
        for op in ORDER[:ORDER.index("clear")]:
            step(s, layout, worker, op)
        before = replay(root, s.journal_witness).history
        first, end = before.created_child.span
        original = image.read(first, size)
        calls = []
        write, pread, pwrite = image.write, os.pread, os.pwrite
        def snapshot(fd, length, offset):
            data = pread(fd, length, offset)
            if fd == image._file_fd and (offset, length) == (first, size):
                if fault == "short":
                    return data[:-1]
                if fault == "error":
                    raise OSError("child observation lost")
            return data
        def transfer(offset, data):
            with patch.object(os, "pread", snapshot):
                return write(offset, data)
        def issue(fd, data, offset):
            count = pwrite(fd, data, offset)
            if fd == image._file_fd:
                calls.append((offset, count))
                if fault == "after":
                    raise OSError("child acknowledgement lost")
            return count
        with patch.object(image, "write", transfer), patch.object(os, "pwrite", issue):
            ticket = step(s, layout, worker, "clear")
        state = replay(root, s.journal_witness)
        self.assertTrue(state.verified)
        self.assertEqual(end-first, size)
        last = [r for r in state.synced if type(r) is Settlement][-1]
        if fault == "after":
            self.assertEqual(calls, [(first, size)])
            self.assertEqual(last.effect, "unknown")
            self.assertIs(s.effect_ticket, ticket)
            self.assertEqual(changes, [True])
            return
        if fault != "none":
            self.assertEqual(calls, [])
            self.assertEqual((last.effect, last.child), ("absent", None))
            self.assertIsNone(s.binding.child_receipt(ticket))
            self.assertEqual(state.history.created_child, before.created_child)
            self.assertEqual(state.history.child_bytes, size)
            self.assertEqual(state.history.metadata_bytes, before.metadata_bytes)
            self.assertEqual(image.read(first, size), original)
            self.assertEqual(changes, [True])
            action = s.choose(100)
            self.assertEqual(action.method, "clear")
            retry = s.launch(action, s.plan.target, 100)
            self.assertGreater(retry.sequence, ticket.sequence)
            with patch.object(os, "pwrite", issue):
                s.settle(retry, layout.execute(retry), 100)
        self.assertEqual(calls, [(first, size)] + [(off, len(data)) for off, data in layout.windows])
        self.assertEqual(changes, [True, False])
        self.assertEqual(image.read(0, image.capacity), bytes(image.capacity))
        self.assertIn("clear", s.proofs)
        self.assertEqual(replay(root, s.journal_witness).history.child_bytes, 2*size)

    def test_changed_content_seen_by_the_writer_cannot_be_erased_by_a_full_write(self):
        for unit in (512, 4096):
            for index in range(7):
                for changed in (False, True):
                    with self.subTest(unit=unit, index=index, changed=changed), trial(unit) as row:
                        self.snapshot_bytes(row, index, changed)

    def snapshot_bytes(self, row, index, changed):
        s, layout, worker, image, changes, live, root = row
        write, pread, pwrite = image.write, os.pread, os.pwrite
        starts, sent, seen = [], [], []
        def observe(fd, length, offset):
            if fd == image._file_fd and len(starts) == index+1 and not seen:
                location = offset + length//2
                value = pread(fd, 1, location)
                if changed:
                    value = bytes([value[0] ^ 1])
                    self.assertEqual(pwrite(fd, value, location), 1)
                seen.append((location, value))
            return pread(fd, length, offset)
        def submit(fd, data, offset):
            if fd == image._file_fd:
                sent.append(offset)
            return pwrite(fd, data, offset)
        def transfer(offset, data):
            starts.append(offset)
            with patch.object(os, "pread", observe), patch.object(os, "pwrite", submit):
                return write(offset, data)
        with patch.object(ext4, "_invoke", tool), patch.object(image, "write", transfer):
            for op in ORDER:
                step(s, layout, worker, op)
                if s.possible or s.lost:
                    break
        location, value = seen[0]
        state = replay(root, s.journal_witness)
        self.assertTrue(state.verified)
        if changed:
            self.assertEqual(sent, starts[:index])
            self.assertEqual(image.read(location, 1), value)
            self.assertIsNone(s.decision().grade)
            self.assertTrue(state.history.unresolved)
        else:
            self.assertEqual(len(sent), 7)
            self.assertEqual(s.decision().grade, "PASS")
