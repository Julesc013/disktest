"""W14-03/04/05 · A13/A16–20/A28. One unresolved principal write."""
from dataclasses import replace
import errno
from io import BytesIO, StringIO
import os
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from disktest.controls import Effect, EffectReceipt
from disktest.evidence import JournalUncertain, new_journal, replay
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
    def test_full_returns_survive_station_loss_before_observation_or_settlement(self):
        from .test_station_continuity import connected, intervene
        for mode,unit in (("write",512),("verify",4096)):
            for cut in ("return","delivery","short","clean"):
                with self.subTest(mode=mode,cut=cut), connected(
                        blocks=32,unit=unit,window=16*unit,request_bytes=4*unit) as (
                            order,image,lease,state,_):
                    s = ready(order,mode)
                    direct,settle,counts = os.pwritev,s.settle,[]

                    def issue(fd,parts,offset):
                        self.assertTrue(os.path.samestat(os.fstat(fd),image.stat()))
                        second = len(counts)==1
                        if second and cut=="short":
                            with memoryview(parts[0])[:unit] as part:
                                count = direct(fd,[part],offset)
                        else:
                            count = direct(fd,parts,offset)
                        counts.append(count)
                        if second and cut in ("return","short"):
                            intervene(order,lease,state,"move")
                        return count

                    def deliver(ticket,report,now):
                        if cut=="delivery":
                            self.assertEqual(report.result,"ok")
                            intervene(order,lease,state,"bsg")
                        return settle(ticket,report,now)

                    with patch.object(os,"pwritev",issue), patch.object(s,"settle",deliver):
                        self.assertEqual(step(order,s),"zero" if mode=="write" else "pattern")
                    expected = {"return":[4,4],"short":[4,1],"delivery":[4]*4,"clean":[4]*4}[cut]
                    self.assertEqual(counts,[n*unit for n in expected])
                    folder = order.recorder.directory
                    saved = replay(folder,s.journal_witness)
                    self.assertTrue(saved.verified)
                    h = saved.history
                    failed = cut!="clean"
                    self.assertEqual(s.lost,failed)
                    self.assertEqual(h.unresolved,failed)
                    self.assertIsNone(s.decision().grade)
                    self.assertEqual(s.surface.coverage.count("written"),0 if failed else 16)
                    self.assertEqual(s.surface.coverage.count("persisted"),0)
                    returned = {"return":8,"delivery":16,"short":4,"clean":16}[cut]
                    self.assertEqual(h.principal_bytes,returned*unit)
                    self.assertEqual(s.principal_blocks,returned)
                    if not failed:
                        self.assertIsNone(h.write_progress)
                        next_step = s.choose(s.clock)
                        self.assertEqual((next_step.method,next_step.span),(s.plan.surface,(16,32)))
                        continue
                    admitted = len(counts)*4*unit
                    self.assertEqual(h.write_progress,(returned*unit,admitted))
                    self.assertEqual(h.pending_write,(4*unit,8*unit) if cut=="short" else None)
                    self.assertEqual(s.possible,(0,16))
                    out = StringIO()
                    export_prefix(folder,s.journal_witness,out,native=order.recorder)
                    body = out.getvalue()
                    self.assertIn("Full write returns  bytes [0, %d)  Persistence unconfirmed" % (returned*unit),body)
                    self.assertEqual("Unconfirmed request  bytes" in body,cut=="short")
                    self.assertEqual("Not submitted  bytes" in body,cut!="delivery")
                    verify_saved_report(folder,BytesIO(body.encode()),incomplete=True)
                    with self.assertRaises(ValueError):
                        verify_saved_report(folder,BytesIO(body.encode()))

    def test_abrupt_exit_or_lost_partial_receipt_in_the_second_checkpoint(self):
        for cause in ("close", "interrupt", "cancel", "fence", "copy"):
            with self.subTest(cause=cause), trial(
                    blocks=48, window=8192, request_bytes=1024) as (order, image, root, external, *_):
                s = ready(order, "write")
                self.assertEqual(step(order, s), "zero")
                ticket = launch(s)
                self.assertEqual(ticket.action.span, (16, 32))
                write, settle, save = os.pwritev, s.settle, s.journal.settlement
                calls = []

                def issue(fd, data, offset):
                    calls.append(offset)
                    if len(calls) == 3:
                        if cause == "interrupt":
                            raise KeyboardInterrupt
                        raise OSError(errno.EIO, "failed request")
                    return write(fd, data, offset)

                def deliver(t, report, now):
                    if cause in ("cancel", "fence"):
                        external.live = False
                    return settle(t, report, now)

                def store(row):
                    if cause == "copy":
                        with patch.object(os, "fsync", side_effect=OSError("lost acknowledgement")):
                            return save(row)
                    return save(row)

                def transfer():
                    with order.transfer(ticket, lambda: cause == "cancel" and len(calls) == 2) as job:
                        job.poll(s.clock)
                        job.poll(s.clock)
                        if cause != "close":
                            job.poll(s.clock)

                with patch.object(os, "pwritev", issue), patch.object(s, "settle", deliver), \
                        patch.object(s.journal, "settlement", store):
                    if cause in ("interrupt", "copy"):
                        with self.assertRaises(KeyboardInterrupt if cause == "interrupt" else JournalUncertain):
                            transfer()
                    else:
                        transfer()
                pending = cause not in ("cancel", "close")
                self.assertEqual(calls, [8192, 9216] + ([10240] if pending else []))
                with TemporaryDirectory() as folder, new_journal(folder) as replacement:
                    if cause == "copy":
                        self.assertTrue(replay(root, s.journal_witness).history.outstanding)
                        external.live = False
                        with patch.object(os, "pwritev", side_effect=AssertionError("reissued")):
                            s.recover_journal(replacement, None, s.plan.target, 120, source=root)
                    state = replay(folder if cause == "copy" else root, s.journal_witness)
                    self.assertTrue(state.verified)
                    self.assertTrue(state.history.unresolved)
                    self.assertEqual(state.history.principal_bytes, 10240)
                    self.assertEqual(state.history.pending_write, (10240, 11264) if pending else None)
                    self.assertEqual(s.principal_blocks, 20)
                    self.assertEqual(s.possible, (16, 32))
                    self.assertIsNone(s.decision().grade)
                    lost = cause in ("copy", "cancel", "fence")
                    self.assertEqual(s.lost, lost)
                    self.assertEqual(s.surface.coverage.count("written"), 0 if lost else 16)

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
