"""A04/A11/A14/A16/A28. Keep the last observation, including its side effects."""
from contextlib import redirect_stdout
from dataclasses import replace
from io import BytesIO, StringIO
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from disktest.evidence import replay
from disktest.report import verify_saved_report
from disktest.scratch import ScratchFile
from disktest.simulation.rehearse import exercise
from .test_intent_gate import damage
from .test_scratch_file import ready, step
from .test_scratch_receipts import reach


class LastObservation(TestCase):
    def test_masked_break_does_not_outlive_the_owner(self):
        # The disposition after lease cleanup can terminate the interpreter.
        # Exercise that boundary only in a separate short-lived process.
        code = """import sys, signal
from tests.engine.test_scratch_file import ready
from tests.engine.test_scratch_exclusion import peer
with ready() as (s, layout, worker, image, *_):
    old = signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGIO})
    if int(sys.argv[1]):
        assert peer(image.path) == 'blocked'
        assert not s.review_binding(0) and s.lost
assert signal.SIGIO in signal.pthread_sigmask(signal.SIG_BLOCK, ())
signal.pthread_sigmask(signal.SIG_SETMASK, old)
print("done")
"""
        for arrival in (0, 1):
            with self.subTest(arrival=arrival):
                result = subprocess.run([sys.executable, "-B", "-c", code, str(arrival)],
                                        stdout=subprocess.PIPE, timeout=20)
                self.assertEqual(result.returncode, 0)
                self.assertEqual(result.stdout, b"done\n")

    def test_changed_input_at_the_final_topology_observation_stops_the_primary(self):
        for unit in (512, 4096):
            for stage in ("label", "clear"):
                for short in (True, False):
                    with self.subTest(unit=unit, stage=stage, short=short):
                        count = self.issue(unit, stage, short, None, None)
                        self.assertGreater(count, 0)
                        for change in ("intent", "backup", "front", "namespace"):
                            with self.subTest(change=change):
                                self.issue(unit, stage, short, count, change)

    def issue(self, unit, stage, short, cut, change):
        with ready(unit) as row:
            s, layout, worker, image, _, live, root = row
            reach(row, stage)
            original = s.binding.observe
            write, submit, read = image.write, os.pwrite, os.pread
            backup = layout.windows[0][0]
            checks, writes, initial, hits = [], [], [], []
            def observe():
                view = original()
                if not writes:
                    checks.append(True)
                    if len(checks) == cut:
                        hits.append(change)
                        if change == "namespace":
                            return replace(view, namespace="different")
                        if change == "intent":
                            damage(root, "replace")
                        else:
                            pos = backup if change == "backup" else 0
                            changed = bytes([read(image._file_fd, 1, pos)[0] ^ 1])
                            self.assertEqual(submit(image._file_fd, changed, pos), 1)
                return view
            def first(fd, count, offset):
                data = read(fd, count, offset)
                if fd == image._file_fd and not initial:
                    initial.append(True)
                    if short:
                        return data[:3]
                return data
            def record(fd, data, offset):
                if fd == image._file_fd:
                    writes.append(offset)
                return submit(fd, data, offset)
            def transfer(offset, data):
                if offset:
                    return write(offset, data)
                with patch.object(s.binding, "observe", observe), patch.object(os, "pwrite", record), \
                        patch.object(os, "pread", first):
                    return write(offset, data)
            with patch.object(image, "write", transfer):
                try:
                    step(s, layout, worker, stage)
                except OSError:
                    if change != "intent" or not s.journal_failed:
                        raise
            self.assertEqual(hits, [] if not change else [change])
            self.assertEqual(writes, [0] if not change else [])
            self.assertEqual(stage in s.proofs, not change)
            if change == "intent":
                self.assertTrue(s.journal_failed)
            else:
                state = replay(root, s.journal_witness)
                self.assertTrue(state.verified)
                self.assertEqual(state.history.unresolved, bool(change))
            return len(checks)

    def test_recorded_first_readback_conflict_can_be_exported_only_as_incomplete(self):
        for stage in ("label", "clear"):
            for index in (0, 1):
                for fault in ("none", "wrong", "error"):
                    with self.subTest(stage=stage, index=index, fault=fault), TemporaryDirectory() as tmp, \
                            redirect_stdout(StringIO()):
                        self.workflow(stage, index, fault, Path(tmp)/"records")

    def workflow(self, stage, index, fault, root):
        original, out, seen = ScratchFile.submit, StringIO(), []
        def run(layout, ticket, now):
            if ticket.action.method != stage:
                return original(layout, ticket, now)
            storage = layout.storage
            write, read, synced = storage.write, storage.read, []
            target, expected = layout.windows[index]
            def record(offset, data):
                result = write(offset, data)
                synced.append(offset)
                return result
            def check(offset, size):
                data = read(offset, size)
                if not seen and len(synced) == index+1 and (offset, size) == (target, len(expected)):
                    seen.append(offset)
                    if fault == "wrong":
                        return bytes([data[0] ^ 1])+data[1:]
                    if fault == "error":
                        raise OSError("readback unavailable")
                return data
            with patch.object(storage, "write", record), patch.object(storage, "read", check):
                return original(layout, ticket, now)
        with patch.object(ScratchFile, "submit", run):
            code = exercise("read", out, fixture="hpe-ssd", keep=root)
        self.assertEqual(len(seen), 1)
        self.assertEqual(code, 0 if fault == "none" else 3)
        body = out.getvalue().encode()
        self.assertIn(b"Result  No grade" if code else b"Result  PASS", body)
        self.assertEqual(b"Conflicting settlement evidence" in body, bool(code))
        self.assertEqual(verify_saved_report(root, BytesIO(body), incomplete=bool(code)), "offline")
        with self.assertRaises(ValueError):
            verify_saved_report(root, BytesIO(body), incomplete=not code)
        if code:
            with self.assertRaises(ValueError):
                verify_saved_report(root, BytesIO(body.replace(b"No grade", b"PASS")), incomplete=True)
