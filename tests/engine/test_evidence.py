"""W14-05. Exercise regular-file intent and settlement crash windows."""
from dataclasses import replace
import errno
import os
import stat
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import zlib

from disktest.evidence import (
    EVIDENCE_NAME, Intent, JournalFull, JournalUncertain, Settlement, new_journal, replay,
)


INTENT = Intent("synthetic-run", "a" * 64, "synthetic-target", 1, 1, "zero", (3, 7))
COMPLETE = Settlement(INTENT, "complete", (3, 7))


class AppendEvidence(unittest.TestCase):
    def test_interrupted_direct_write_separates_charged_and_completed_bytes(self):
        from disktest.evidence import _History
        intent = replace(INTENT, span=(4096, 32768), logical=512)
        interrupted = Settlement(intent, "interrupted", (4096, 16384), failed_from=12288)
        for bad in (
            replace(interrupted, effect="complete", span=intent.span),
            replace(interrupted, failed_from=True), replace(interrupted, failed_from=None),
            replace(interrupted, failed_from=0), replace(interrupted, failed_from=16384),
            replace(interrupted, failed_from=12289), replace(interrupted, span=(0, 16384)),
            replace(interrupted, span=(4096, 33280)),
            replace(interrupted, intent=replace(intent, method="write")),
            replace(interrupted, intent=replace(intent, retry=True)),
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                _History().accept(bad.intent).accept(bad)
        history = _History().accept(intent).accept(interrupted)
        self.assertEqual(history.principal_bytes, 8192)
        self.assertEqual(history.interrupted_bytes, 4096)
        self.assertFalse(history.outstanding or history.unresolved)

    def test_synced_intent_and_settlement_replay_against_independent_witness(self):
        raw_sync = os.fsync
        with TemporaryDirectory() as directory:
            p = Path(directory, EVIDENCE_NAME)
            with patch("os.fsync", wraps=raw_sync) as sync, new_journal(directory) as journal:
                self.assertEqual(sync.call_count, 2)
                self.assertEqual(p.stat().st_mode & 0o777, 0o600)
                intent_witness = journal.intent(INTENT)
                self.assertEqual(sync.call_count, 3)
                self.assertEqual(replay(directory, intent_witness).synced, (INTENT,))
                final_witness = journal.settlement(COMPLETE)
                self.assertEqual(sync.call_count, 4)
            complete = replay(directory, final_witness)
            self.assertEqual(complete.observed, (INTENT, COMPLETE))
            self.assertEqual(complete.synced, complete.observed)
            self.assertTrue(complete.verified)
            self.assertIsNone(complete.problem)
            self.assertEqual(replay(directory, intent_witness).synced, (INTENT,))
            self.assertEqual(replay(directory).synced, ())
            with self.assertRaises(FileExistsError), new_journal(directory):
                self.fail("Existing test evidence was opened for append")

    def test_settlement_binding_and_interval_are_exact(self):
        with TemporaryDirectory() as directory, new_journal(directory) as journal:
            with self.assertRaises(ValueError):
                journal.settlement(COMPLETE)
            journal.intent(INTENT)
            for changed in (
                replace(INTENT, session="other"), replace(INTENT, target="different"),
                replace(INTENT, generation=True), replace(INTENT, generation=2),
                replace(INTENT, ticket=2), replace(INTENT, approval="b" * 64),
                replace(INTENT, method="verify"), replace(INTENT, span=(2, 7)),
            ):
                with self.subTest(changed=changed), self.assertRaises(ValueError):
                    journal.settlement(replace(COMPLETE, intent=changed))
            for result, span in (
                ("complete", (4, 7)), ("partial", (2, 6)), ("partial", INTENT.span),
                ("partial", (4, 4)), ("partial", (True, 6)), ("absent", INTENT.span),
                ("unknown", INTENT.span), ("PASS", INTENT.span),
            ):
                with self.subTest(result=result, span=span), self.assertRaises(ValueError):
                    journal.settlement(Settlement(INTENT, result, span))
            journal.settlement(Settlement(INTENT, "partial", (4, 6)))
            for changed in (INTENT, replace(INTENT, session="different", ticket=2)):
                with self.subTest(changed=changed), self.assertRaises(ValueError):
                    journal.intent(changed)
            second = replace(INTENT, ticket=2)
            journal.intent(second)
            final = journal.settlement(Settlement(second, "absent"))
            self.assertEqual(len(replay(directory, final).synced), 4)

    def test_unknown_effect_has_evidence_and_blocks_a_new_intent(self):
        with TemporaryDirectory() as directory, new_journal(directory) as journal:
            journal.intent(INTENT)
            unknown = Settlement(INTENT, "unknown")
            tail = journal.settlement(unknown)
            self.assertEqual(replay(directory, tail).synced, (INTENT, unknown))
            with self.assertRaises(ValueError):
                journal.intent(replace(INTENT, ticket=2))

    def test_corruption_and_every_torn_settlement_position(self):
        with TemporaryDirectory() as directory:
            path = Path(directory, EVIDENCE_NAME)
            with new_journal(directory) as journal:
                first = journal.intent(INTENT)
                final = journal.settlement(COMPLETE)
            data = path.read_bytes()
            for position in range(first.end + 1, final.end):
                path.write_bytes(data[:position])
                retained = replay(directory, first)
                self.assertEqual(retained.observed, (INTENT,))
                self.assertEqual(retained.synced, (INTENT,))
                self.assertEqual(retained.problem[1], first.end)
                self.assertTrue(retained.problem[0].startswith("torn"))
            path.write_bytes(data[:first.end])
            missing = replay(directory, final)
            self.assertEqual(missing.observed, (INTENT,))
            self.assertEqual(missing.synced, ())
            self.assertFalse(missing.verified)
            self.assertIsNone(missing.problem)
            for offset, records in ((first.end - 1, ()), (final.end - 1, (INTENT,))):
                altered = bytearray(data)
                altered[offset] ^= 1
                path.write_bytes(altered)
                failed = replay(directory, final)
                self.assertEqual(failed.observed, records)
                self.assertEqual(failed.synced, ())
                self.assertEqual(failed.problem[0], "checksum")

    def test_complete_unsynced_settlement_is_observed_without_earning_credit(self):
        with TemporaryDirectory() as directory, new_journal(directory) as journal:
            first = journal.intent(INTENT)
            with patch("os.fsync", side_effect=OSError(errno.EIO, "fake sync failure")):
                with self.assertRaises(JournalUncertain) as failed:
                    journal.settlement(COMPLETE)
            self.assertEqual(failed.exception.__cause__.errno, errno.EIO)
            snapshot = replay(directory, first)
            self.assertEqual(snapshot.observed, (INTENT, COMPLETE))
            self.assertEqual(snapshot.synced, (INTENT,))
            with patch("os.write", side_effect=AssertionError("journal retried a write")):
                with self.assertRaises(JournalUncertain):
                    journal.settlement(COMPLETE)
                with self.assertRaises(JournalUncertain):
                    journal.intent(replace(INTENT, ticket=2))

    def test_short_writes_are_drained_and_enospc_poisoning_preserves_prefix(self):
        original = os.write
        with TemporaryDirectory() as directory, new_journal(directory) as journal:
            def partial(fd, data):
                return original(fd, data[:7])
            with patch("os.write", side_effect=partial) as strip:
                first = journal.intent(INTENT)
            self.assertGreater(strip.call_count, 1)
            self.assertEqual(replay(directory, first).synced, (INTENT,))
            calls = []
            def no_space(fd, data):
                calls.append(fd)
                if len(calls) == 1:
                    return original(fd, data[:8])
                raise OSError(errno.ENOSPC, "fixture full")
            with patch("os.write", side_effect=no_space):
                with self.assertRaises(JournalUncertain):
                    journal.settlement(COMPLETE)
            partial_tail = replay(directory, first)
            self.assertEqual(partial_tail.observed, (INTENT,))
            self.assertEqual(partial_tail.synced, (INTENT,))
            self.assertEqual(partial_tail.problem, ("torn-header", first.end))

    def test_intent_reserves_capacity_for_terminal_record(self):
        count = 0
        with TemporaryDirectory() as directory, new_journal(directory, limit=4096) as journal:
            for sequence in range(1, 30):
                attempt = replace(INTENT, ticket=sequence)
                try:
                    journal.intent(attempt)
                except JournalFull:
                    break
                tail = journal.settlement(Settlement(attempt, "absent"))
                count += 1
            else:
                self.fail("Test journal exceeded its reserved capacity")
            self.assertGreater(count, 0)
            self.assertEqual(len(replay(directory, tail).synced), 2 * count)
            self.assertLessEqual(tail.end, 4096)
            self.assertEqual(Path(directory, EVIDENCE_NAME).stat().st_size, tail.end)

    def test_invalid_complete_payload_and_reordered_sequences(self):
        header = struct.Struct(">4sQII")
        with TemporaryDirectory() as directory:
            path = Path(directory, EVIDENCE_NAME)
            with new_journal(directory) as journal:
                first = journal.intent(INTENT)
            saved = path.read_bytes()
            for sequence, body, expected in (
                (2, b'{"kind":"intent","kind":"settlement"}', "invalid-record"),
                (7, b'{"kind":"intent"}', "invalid-header"),
            ):
                data = struct.pack(">4sQI", b"DTJ1", sequence, len(body))
                frame = header.pack(b"DTJ1", sequence, len(body), zlib.crc32(data + body)) + body
                with self.subTest(sequence=sequence):
                    path.write_bytes(saved + frame)
                    result = replay(directory, first)
                    self.assertEqual(result.observed, (INTENT,))
                    self.assertEqual(result.synced, (INTENT,))
                    self.assertEqual(result.problem, (expected, first.end))

    def test_rebinding_requires_same_target_and_fresh_approval(self):
        with TemporaryDirectory() as directory, new_journal(directory) as journal:
            journal.intent(INTENT)
            journal.settlement(COMPLETE)
            for changed in (replace(INTENT, target="replacement", ticket=2),
                            replace(INTENT, generation=2, ticket=2)):
                with self.subTest(changed=changed), self.assertRaises(ValueError):
                    journal.intent(changed)
            current = replace(INTENT, generation=2, ticket=2, approval="b" * 64)
            witness = journal.intent(current)
            self.assertEqual(replay(directory, witness).synced[-1], current)

    def test_directory_sync_must_succeed_before_accepting_intent(self):
        native = os.fsync
        with TemporaryDirectory() as directory:
            def broken(fd):
                if stat.S_ISDIR(os.fstat(fd).st_mode):
                    raise OSError(errno.EIO, "directory sync failed")
                native(fd)
            with patch("os.fsync", side_effect=broken) as sync:
                with self.assertRaises(OSError), new_journal(directory):
                    self.fail("A writer was created after failed directory sync")
            self.assertEqual(sync.call_count, 2)
            self.assertEqual(replay(directory).observed, ())

    def test_append_interrupt_poisoning_and_no_inherited_authority(self):
        with TemporaryDirectory() as directory, new_journal(directory) as journal:
            with patch("os.fsync", side_effect=KeyboardInterrupt):
                with self.assertRaises(KeyboardInterrupt):
                    journal.intent(INTENT)
            self.assertEqual(replay(directory).observed, (INTENT,))
            self.assertEqual(replay(directory).synced, ())
            with self.assertRaises(JournalUncertain):
                journal.intent(INTENT)
            with self.assertRaises(JournalUncertain):
                journal.settlement(COMPLETE)

    def test_substituting_a_fresh_file_never_appends_to_replacement(self):
        with TemporaryDirectory() as directory:
            path = Path(directory, EVIDENCE_NAME)
            with new_journal(directory) as journal:
                first = journal.intent(INTENT)
                aside = path.with_name("prior")
                path.rename(aside)
                path.write_bytes(b"new")
                path.chmod(0o600)
                with self.assertRaises(JournalUncertain):
                    journal.settlement(COMPLETE)
                self.assertEqual(path.read_bytes(), b"new")
                self.assertEqual(aside.stat().st_size, first.end)


class FullPreview(unittest.TestCase):
    def test_interpreter_is_original_acquisition_evidence_and_absent_for_legacy_records(self):
        import platform
        import sys
        from .bench import HDD, GOOD
        from .test_class_limits import limits, resolve
        from disktest.records import Preview
        from disktest.evidence import _History, _body, _record
        from disktest.report import lines
        row = Preview.from_plan("f"*32,resolve(HDD, limits()),GOOD)
        label = sys.implementation.name+" "+platform.python_version()
        self.assertIn("Interpreter  "+label,list(lines(row,1)))
        history = _History().accept(row)
        self.assertEqual(_record(_body(row)),row)
        old = replace(row,interpreter=None)
        self.assertNotIn(b'"interpreter"',_body(old))
        self.assertEqual(_record(_body(old)),old)
        self.assertFalse(any(line.startswith("Interpreter") for line in lines(old,1)))
        new = replace(row,interpreter="cpython 3.16.0a2")
        _History().accept(new)
        for other in (old,replace(row,interpreter="cpython 3.1.1")):
            with self.assertRaises(ValueError):
                history.accept(other)
        for bad in (False,1,["3.8.20"],"","cpython 3","cpython 3.12.16\nResult  PASS","x"*300):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                _History().accept(replace(row,interpreter=bad))

    def test_large_drive_and_maximum_printable_vpd_serial_round_trip(self):
        from .bench import SSD, GOOD
        from .test_class_limits import limits, resolve
        from disktest.records import Preview
        for serial in ("S"*16, "S"*128, '"'*251):
            with self.subTest(length=len(serial)), TemporaryDirectory() as root:
                disk = replace(SSD, identity="naa.5000aabbcc223344", model="D"*16, serial=serial,
                               blocks=3417968750, logical=4096, pi=0, io_pi=0, short_self_test_supported=True)
                budget = limits()
                budget["profiles"]["ssd"].update(principal_write_bytes=14000000000000,
                                                   stability_seconds=86400, sample_bytes=8192)
                plan = resolve(disk, budget, long_step="verify", short_self_test=True, tail_sample=True)
                plan.validate()
                preview = Preview.from_plan("a"*32, plan, GOOD)
                with new_journal(root) as journal:
                    stamp = journal.preview(preview)
                    journal.check_preview(preview)
                    self.assertEqual(replay(root, stamp).synced, (preview,))
                self.assertEqual(preview.principal_bytes, 28000000000000)

    def test_large_revised_order_preserves_the_whole_remaining_procedure(self):
        from .bench import SSD, GOOD
        from .test_class_limits import limits, resolve
        from disktest.records import Preview, Review, RevisedWork
        from disktest.session import Session

        target = replace(SSD,logical=4096,blocks=3417968750,pi=0,io_pi=0,instance=21004,
                         short_self_test_supported=True)
        rules = limits()
        rules["profiles"]["ssd"].update(principal_write_bytes=14000000000000, retry_bytes=1<<30,
                                         sample_bytes=8192, stability_seconds=86400)
        initial = resolve(target,rules,long_step="read")
        revised = resolve(target,rules,long_step="verify",short_self_test=True,tail_sample=True)
        with TemporaryDirectory() as root, new_journal(root) as journal:
            preview = Preview.from_plan("f"*32, initial, GOOD)
            journal.preview(preview)
            for version, plan in enumerate((initial,revised),1):
                session = Session(plan)
                session.approve(plan)
                row = Review(preview.session,plan.scope_digest,version,0,86400*(version-1),
                             "approve" if version==1 else "reapprove","ok",None,
                             GOOD if version==1 else None,session.decision(),session.choose(0),
                             work=RevisedWork.from_plan(revised,2) if version==2 else None)
                tail = journal.review(row)
            self.assertEqual(replay(root,tail).synced[-1],row)
            self.assertIn("short-self-test",row.work.required)
            self.assertEqual(row.work.principal_bytes,28000000000000)
            before = Path(root,EVIDENCE_NAME).read_bytes()
            with self.assertRaises(ValueError):
                journal.review(replace(row,revision=3,decision=replace(row.decision,missing=("x"*9000,))))
            self.assertEqual(Path(root,EVIDENCE_NAME).read_bytes(),before)

    def test_larger_preview_does_not_relax_other_frame_limits(self):
        from disktest.evidence import _body
        with TemporaryDirectory() as root, new_journal(root) as journal:
            first = journal.intent(INTENT)
            path = Path(root, EVIDENCE_NAME)
            payload = _body(COMPLETE).ljust(1025)
            header = struct.pack(">4sQI", b"DTJ1", 2, len(payload))
            with path.open("ab") as stream:
                stream.write(header+struct.pack(">I", zlib.crc32(header+payload))+payload)
            result = replay(root, first)
            self.assertEqual(result.observed, (INTENT,))
            self.assertTrue(result.problem)

    def test_invalid_envelopes_never_discard_the_verified_prefix(self):
        import json
        from disktest.evidence import _body
        with TemporaryDirectory() as root, new_journal(root) as journal:
            witness = journal.intent(INTENT)
            path = Path(root, EVIDENCE_NAME)
            first = path.read_bytes()
            for kind in ("preview", "review", "intent", "settlement", "resolution"):
                for value in (None, False, [], "damaged", 12):
                    for width in (128, 1025):
                        with self.subTest(kind=kind, value=value, width=width):
                            raw = json.dumps(dict(kind=kind, value=value)).encode().ljust(width)
                            head = struct.pack(">4sQI", b"DTJ1", 2, len(raw))
                            path.write_bytes(first+head+struct.pack(">I", zlib.crc32(head+raw))+raw)
                            state = replay(root, witness)
                            self.assertEqual(state.synced, (INTENT,))
                            self.assertEqual(state.observed, (INTENT,))
                            self.assertEqual(state.problem, ("invalid-record", len(first)))
            raw = _body(COMPLETE)
            head = struct.pack(">4sQI", b"DTJ1", 2, len(raw))
            path.write_bytes(first+head+struct.pack(">I", zlib.crc32(head+raw))+raw)
            self.assertEqual(replay(root, witness).observed, (INTENT, COMPLETE))
