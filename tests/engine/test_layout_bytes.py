"""A04/A11/A20, F25/F27/F28. Known paired structures in ordinary test files."""
import binascii
import struct
from unittest import TestCase
from unittest.mock import patch

from .test_file_workloads import exercise, report
from disktest.disposable import disposable_file
from disktest.evidence import replay
from disktest.model import LayoutState


def fixture(unit, *, last=127, entry_last=90, alternate=None):
    raw = bytearray((last+1)*unit)
    raw[450] = 238
    raw[454:462] = struct.pack("<II", 1, last)
    raw[510:512] = b"\x55\xaa"
    table = bytearray(16384)
    table[:48] = b"t"*16 + b"u"*16 + struct.pack("<QQ", 40, entry_last)
    length = len(table)//unit
    for own, other, start in ((1, last, 2), (last, 1, last-length)):
        entries = alternate if own == last and alternate is not None else table
        raw[start*unit:start*unit+16384] = entries
        header = bytearray(struct.pack("<8sIIIIQQQQ16sQIII", b"EFI PART", 65536, 92, 0, 0,
                                      own, other, 2+length, last-length-1, b"d"*16, start,
                                      128, 128, binascii.crc32(entries)))
        header[16:20] = struct.pack("<I", binascii.crc32(header))
        raw[own*unit:own*unit+92] = header
    return bytes(raw)


class LayoutBytes(TestCase):
    def test_intact_pair_validates_both_arrays_and_never_grants_blank(self):
        from disktest.layout import inspect
        for unit in (512, 4096):
            with self.subTest(unit=unit), disposable_file(128*unit) as storage:
                clean = fixture(unit)
                storage.write(0, clean)
                result = inspect(storage, unit)
                self.assertEqual((result.state, result.kind), (LayoutState.LABELLED, "gpt"))
                self.assertEqual(result.partitions, ((40, 91),))
                self.assertEqual(storage.path.read_bytes(), clean)
                for offset in (450, 510, unit, unit+16, 2*unit, 127*unit-16384, 127*unit+32):
                    damaged = bytearray(clean)
                    damaged[offset] ^= 1
                    storage.write(0, bytes(damaged))
                    self.assertEqual(inspect(storage, unit).state, LayoutState.UNKNOWN, offset)
                for damaged in (fixture(unit, entry_last=127), fixture(unit, alternate=bytes(16384))):
                    storage.write(0, damaged)
                    self.assertEqual(inspect(storage, unit).state, LayoutState.UNKNOWN)

    def test_blank_requires_complete_known_metadata_windows_and_no_orphan(self):
        from disktest.layout import inspect
        for unit in (512, 4096):
            with disposable_file(128*unit) as storage:
                self.assertEqual(inspect(storage, unit).state, LayoutState.BLANK)
                raw = fixture(unit)
                for pos in (0, unit, 127*unit, 127*unit-16384):
                    storage.write(0, bytes(len(raw)))
                    storage.write(pos, raw[pos:pos+unit])
                    self.assertIsNot(inspect(storage, unit).state, LayoutState.BLANK)
                with patch.object(storage, "read", return_value=bytes(1)):
                    self.assertEqual(inspect(storage, unit).state, LayoutState.UNKNOWN)
                for invalid in (True, 520, 0, 768):
                    with self.assertRaises(ValueError):
                        inspect(storage, invalid)

    def test_live_end_check_uses_the_leased_bytes_and_independent_child_view(self):
        for case in ("clean", "stale-child", "backup-only", "unknown-region"):
            with self.subTest(case=case), exercise("write", children=case == "stale-child") as data:
                s, worker, root, file = data
                self.close(s, worker, file, root, case)

    def close(self, s, worker, file, root, case):
        for name in ("baseline", "write", "flush", "compare", "zero", "flush"):
            t = s.launch(s.choose(0), s.plan.target, 0)
            self.assertEqual(t.action.method, name)
            s.settle(t, report(s, worker, t), 0)
        if case == "backup-only":
            file.write(8*512, b"EFI PART")
        elif case == "unknown-region":
            file.write(512, b"unknown")
        original = file.path.read_bytes()
        ticket = s.launch(s.choose(0), s.plan.target, 0)
        self.assertEqual(ticket.action.method, "verify")
        s.settle(ticket, worker.execute(ticket), 0)
        self.assertEqual(file.path.read_bytes(), original)
        self.assertEqual("verify" in s.proofs, case == "clean")
        self.assertEqual(replay(root, s.journal_witness).history.review.decision, s.decision())
        t = s.launch(s.choose(0), s.plan.target, 0)
        self.assertEqual(t.action.method, "post")
        s.settle(t, report(s, worker, t), 0)
        self.assertEqual(s.decision().grade, "PASS" if case == "clean" else None)

    def test_erased_expected_bytes_after_readback_block_closure(self):
        for mode in ("verify", "read", "write"):
            for unit in (512, 4096):
                for changed in (None, 0, 127 if mode == "read" else 8):
                    with self.subTest(mode=mode, unit=unit, block=changed), \
                            exercise(mode, unit, interior=mode == "read", tail=mode == "read") as (s, worker, root, file):
                        for _ in range(24):
                            action = s.choose(s.clock)
                            if action.method == "verify":
                                break
                            t = s.launch(action, s.plan.target, s.clock)
                            s.settle(t, report(s, worker, t), s.clock)
                        self.assertEqual(action.method, "verify")
                        if changed is not None:
                            self.assertEqual(any(file.read(changed*unit, unit)), mode != "write")
                            file.write(changed*unit, bytes(unit))
                            file.barrier()
                        before = file.path.read_bytes()
                        for name in ("verify", "post"):
                            t = s.launch(s.choose(s.clock), s.plan.target, s.clock)
                            self.assertEqual(t.action.method, name)
                            s.settle(t, report(s, worker, t), s.clock)
                        self.assertEqual(before, file.path.read_bytes())
                        self.assertEqual(replay(root, s.journal_witness).history.review.decision, s.decision())
                        valid = changed is None or mode == "write"
                        self.assertEqual("verify" in s.proofs, valid)
                        self.assertEqual(s.decision().grade, "PASS" if valid else None)
