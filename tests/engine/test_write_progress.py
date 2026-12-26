"""W14-03/04/05 · A13/A16–20/A28. One unresolved principal write."""
from dataclasses import replace
import errno
from io import BytesIO, StringIO
import os
from unittest import TestCase
from unittest.mock import patch

from disktest.controls import Effect, EffectReceipt
from disktest.evidence import replay
from disktest.records import Resolution
from disktest.report import export_prefix, verify_saved_report
from disktest.simulation.direct_fixture import trial
from .test_direct_order import launch, prepare, step


def ready(order, mode):
    ui = prepare(order, mode)
    s = order.start(ui, ui.preview)
    for name in ("baseline", "write", "flush", "compare"):
        assert step(order, s) == name
    return s


class WriteProgress(TestCase):
    def test_returned_requests_survive_a_later_uncertain_write_without_coverage(self):
        for mode, unit in (("write", 512), ("verify", 4096)):
            for fault in ("short", "timeout", "failed-fence", "settled-error"):
                with self.subTest(mode=mode, fault=fault), trial(
                        unit=unit, request_bytes=2*unit, window=64*unit) as (order, image, root, *_):
                    s = ready(order, mode)
                    write, sync, offsets = os.pwritev, os.fsync, []

                    def issue(fd, data, offset):
                        self.assertTrue(os.path.samestat(os.fstat(fd), image.stat()))
                        offsets.append(offset)
                        if len(offsets) != 4:
                            return write(fd, data, offset)
                        if fault == "timeout":
                            raise TimeoutError("no receipt")
                        result = write(fd, [memoryview(data[0])[:unit]], offset)
                        if fault == "short":
                            return result
                        raise OSError(errno.EIO, "part of the request changed")

                    def fence(fd):
                        if fd == order.owner.disk_fd and fault == "failed-fence":
                            raise OSError(errno.EIO, "no persistence proof")
                        return sync(fd)

                    with patch.object(os, "pwritev", issue), patch.object(os, "fsync", fence):
                        step(order, s)
                    self.assertEqual(offsets, [0, 2*unit, 4*unit, 6*unit])
                    witness = s.journal_witness
                    state = replay(root, witness)
                    self.assertTrue(state.verified)
                    h = state.history
                    self.assertEqual((h.principal_bytes, h.initial_write_bytes), (6*unit, 6*unit))
                    self.assertIsNone(s.decision().grade)
                    if fault == "settled-error":
                        self.assertFalse(h.unresolved)
                        self.assertEqual(h.interrupted_bytes, 2*unit)
                        self.assertEqual(s.surface.coverage.count("written"), 6)
                        self.assertEqual(s.choose(s.clock).span, (8, 128))
                        continue
                    self.assertEqual(h.last.span, (0, 64*unit))
                    self.assertTrue(h.unresolved)
                    self.assertEqual(s.possible, (0, 64))
                    self.assertEqual(h.pending_write, (6*unit, 8*unit))
                    self.assertEqual(s.principal_blocks, 6)
                    self.assertEqual(s.surface.coverage.count("written"), 0)
                    self.assertEqual(s.choose(86400).method, "reconcile")
                    for effect, end in ((Effect.COMPLETE, None), (Effect.ABSENT, None), (Effect.PARTIAL, 6)):
                        with self.assertRaises(PermissionError):
                            s.resolve_effect(EffectReceipt(s.effect_ticket, s.plan.target, True, effect, "guess", end))
                        with self.assertRaises(ValueError):
                            span = {Effect.COMPLETE: h.last.span, Effect.PARTIAL: (0, 6*unit)}.get(effect)
                            h.accept(Resolution(h.last, effect.value, span, "guess"))
                    self.assertEqual(s.journal_witness, witness)
                    record = state.synced[-1]
                    self.assertEqual(record.write_progress, h.pending_write)
                    prior = replace(h, outstanding=True, unresolved=False, write_progress=None)
                    for limits in ((0, 0), (True, unit), (unit, 2*unit+1), (unit, 0), (0, 65*unit), [0, unit]):
                        with self.assertRaises(ValueError):
                            prior.accept(replace(record, write_progress=limits))
                    with self.assertRaises(ValueError):
                        prior.accept(replace(record, effect="complete", span=h.last.span))
                    output = StringIO()
                    export_prefix(root, s.journal_witness, output, native=order.recorder)
                    body = output.getvalue()
                    self.assertIn("Unconfirmed request  bytes [%d, %d)" % (6*unit, 8*unit), body)
                    self.assertIn("Result  No grade", body)
                    verify_saved_report(root, BytesIO(body.encode()), incomplete=True)
                    with self.assertRaises(ValueError):
                        verify_saved_report(root, BytesIO(body.encode()))

    def test_loss_between_calls_preserves_the_prefix_without_inventing_a_submission(self):
        with trial(request_bytes=4096) as (order, image, root, external, *_):
            s = ready(order, "write")
            ticket = launch(s)
            with patch.object(os, "pwritev", wraps=os.pwritev) as write, order.transfer(ticket, lambda: False) as job:
                job.poll(s.clock)
                external.live = False
                job.poll(s.clock)
                self.assertTrue(job.settled)
                self.assertEqual(write.call_count, 1)
            self.assertTrue(s.lost)
            h = replay(root, s.journal_witness).history
            self.assertTrue(h.unresolved)
            self.assertEqual(h.principal_bytes, 4096)
            self.assertIsNone(h.pending_write)
            self.assertEqual(s.surface.coverage.count("written"), 0)
            self.assertIsNone(s.decision().grade)
