"""A01/A03/A16/A20. Session dispatch verified on private ordinary files.

This test adapter exercises real payloads only. Health and layout are synthetic.
The reference executor fsyncs each individual write. The model's later flush
therefore consumes independently checked synced ranges already returned.
"""
from dataclasses import replace
from itertools import repeat
import os
from struct import iter_unpack
from unittest import TestCase

from disktest.disposable import disposable_file
from disktest.model import Report, LayoutObservation, LayoutState
from disktest.policy import plan
from disktest.session import Session
from .bench import GOOD, HDD, ORDER, RULES, SSD


BLOCK = 512
BLOCKS = 8
CAPACITY = BLOCK * BLOCKS
SEED = b"".join(bytes([0x60 + block]) * BLOCK for block in range(BLOCKS))
SAMPLE = b"\xa5" * BLOCK
WHOLE = (0, BLOCKS)


def matches_pattern(data, lo, hi):
    if len(data) != (hi - lo) * BLOCK:
        return False
    expected = (word for block in range(lo, hi) for word in repeat(block + 1, BLOCK // 4))
    return all(word == value for (word,), value in zip(iter_unpack(">I", data), expected))


class FileTrace:
    def __init__(self, test, storage, method):
        self.test = test
        self.storage = storage
        self.target = replace(SSD if method == "read" else HDD, blocks=BLOCKS)
        self.plan = plan(self.target, replace(ORDER, long_step=method), RULES,
                         layout=LayoutObservation(self.target, LayoutState.BLANK))
        self.session = Session(self.plan)
        self.session.approve(self.plan)
        self.storage.write(0, SEED)
        self.now = 0
        self.dispatched = []
        self.reads = []
        self.synced = set()
        self.principal_writes = []

    def read(self, span):
        lo, hi = span
        with self.storage.path.open("rb") as separate:
            separate.seek(lo * BLOCK)
            data = separate.read((hi - lo) * BLOCK)
        self.test.assertEqual(len(data), (hi - lo) * BLOCK)
        return data

    def write(self, method, span):
        lo, hi = span
        if method == "pattern":
            payload = b"".join((block + 1).to_bytes(4, "big") * (BLOCK // 4) for block in range(lo, hi))
        else:
            payload = (SAMPLE if method == "write" else bytes(BLOCK)) * (hi - lo)
        synced = self.storage.write(lo * BLOCK, payload)
        self.test.assertEqual(synced.span, (lo * BLOCK, hi * BLOCK))
        self.synced.update(range(lo, hi))
        if method != "write":
            self.principal_writes.append(span)

    def step(self, *, prefix_fault=None, limit=None):
        action = self.session.choose(self.now)
        if action.method == "review":
            return "review"
        if action.method == "wait":
            self.test.assertGreater(action.wake, self.now)
            self.now = action.wake
            return "wait"
        ticket = self.session.launch(action, self.target, self.now, limit=limit)
        method, span = ticket.action.method, ticket.action.span
        self.dispatched.append((method, span))
        self.test.assertIsNone(self.session.decision().grade)
        report = Report(self.target, "ok")
        if method in ("baseline", "post", "wear"):
            report = Report(self.target, "ok", GOOD)
        elif method == "verify":
            report = Report(self.target, "blank")
        elif method == "read":
            lo, hi = span
            data = self.storage.read(lo * BLOCK, (hi - lo) * BLOCK)
            self.test.assertEqual(data, self.read(span))
            self.reads.append((span, data))
        elif method in ("write", "zero", "pattern"):
            if prefix_fault is None:
                self.write(method, span)
            else:
                self.test.assertEqual((method, span), ("zero", WHOLE))
                self.write(method, (span[0], prefix_fault))
                report = Report(self.target, "fault", hole=(prefix_fault, prefix_fault + 1),
                                unsubmitted="file-prefix-only")
        elif method == "flush":
            self.test.assertTrue(set(range(*span)) <= self.synced)
        elif method in ("compare", "stability"):
            if self.read(span) != SAMPLE * (span[1] - span[0]):
                report = Report(self.target, "mismatch")
        elif method == "readback":
            if not matches_pattern(self.read(span), *span):
                report = Report(self.target, "mismatch")
        else:
            self.test.fail("Unexpected operation: " + method)
        self.session.settle(ticket, report, self.now)
        return method

    def finish(self, *, checkpoint=None):
        for _ in range(32):
            method = self.session.choose(self.now).method
            limit = checkpoint if method == self.plan.surface else None
            if self.step(limit=limit) == "review":
                self.test.assertEqual(self.session.decision().grade, "PASS")
                return
        self.test.fail("Session did not reach review")


class DisposableSessions(TestCase):
    def test_zero_uses_exact_synced_extents_without_full_readback(self):
        with disposable_file(CAPACITY) as storage:
            trace = FileTrace(self, storage, "write")
            trace.finish(checkpoint=2)
            self.assertEqual(trace.principal_writes, [(0, 2), (2, 4), (4, 6), (6, 8)])
            self.assertEqual(trace.read(WHOLE), bytes(CAPACITY))
            self.assertNotIn(("readback", WHOLE), trace.dispatched)

    def test_full_read_observes_original_payload_before_the_sample(self):
        with disposable_file(CAPACITY) as storage:
            trace = FileTrace(self, storage, "read")
            trace.finish(checkpoint=2)
            self.assertEqual([span for span, _ in trace.reads], [(0, 2), (2, 4), (4, 6), (6, 8)])
            self.assertEqual(b"".join(data for _, data in trace.reads), SEED)
            self.assertEqual(trace.read(WHOLE), SAMPLE + SEED[BLOCK:])
            self.assertEqual(trace.principal_writes, [])

    def test_verify_leaves_the_independently_compared_complete_pattern(self):
        with disposable_file(CAPACITY) as storage:
            trace = FileTrace(self, storage, "verify")
            trace.finish(checkpoint=2)
            self.assertTrue(matches_pattern(trace.read(WHOLE), *WHOLE))
            self.assertEqual(trace.dispatched.count(("readback", WHOLE)), 1)
            self.assertEqual(trace.principal_writes, [(0, 2), (2, 4), (4, 6), (6, 8)])

    def test_known_partial_prefix_resumes_suffix_and_only_retries_the_gap(self):
        with disposable_file(CAPACITY) as storage:
            trace = FileTrace(self, storage, "write")
            for method in ("baseline", "write", "flush", "compare"):
                self.assertEqual(trace.step(), method)
            self.assertEqual(trace.step(prefix_fault=3), "zero")
            self.assertEqual(trace.read((0, 3)), bytes(3 * BLOCK))
            self.assertEqual(trace.read((3, 8)), SEED[3 * BLOCK:])
            self.assertEqual(trace.session.gaps(), ((3, BLOCKS),))
            trace.finish()
            self.assertEqual(trace.principal_writes, [(0, 3), (4, 8), (3, 4)])
            self.assertEqual(trace.read(WHOLE), bytes(CAPACITY))

    def test_independent_reader_detects_externally_swapped_pattern_blocks(self):
        with disposable_file(CAPACITY) as storage:
            trace = FileTrace(self, storage, "verify")
            for method in ("baseline", "write", "flush", "compare", "pattern", "flush"):
                self.assertEqual(trace.step(), method)
            start, end = 2, 4
            payload = trace.read((start, end))
            self.assertTrue(matches_pattern(payload, start, end))
            with storage.path.open("r+b") as independent:
                independent.seek(start * BLOCK)
                independent.write(payload[BLOCK:] + payload[:BLOCK])
                independent.flush()
                os.fsync(independent.fileno())
            self.assertFalse(matches_pattern(trace.read(WHOLE), *WHOLE))
            self.assertEqual(trace.step(), "readback")
            self.assertIsNone(trace.session.decision().grade)
            self.assertIn("comparison", trace.session.decision().missing)
            self.assertEqual(trace.principal_writes, [WHOLE])
