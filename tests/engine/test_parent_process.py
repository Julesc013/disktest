"""W14-03/04/05 · A04/A11/A14/A16/A20/A28. Process loss with a received child."""
from io import BytesIO, StringIO
import json
import os
import tempfile
from unittest import TestCase
from unittest.mock import patch

from disktest import direct_io
from disktest.evidence import PrefixWitness, replay
from disktest.report import export_prefix, verify_saved_report
from disktest.simulation.host_fixture import _workspace
from .test_direct_order import prepare, run, step
from .test_received_partitions import incoming, mbr


def received(unit):
    # Keep data inside the child distinguishable from the requested final zeros.
    table = bytearray(mbr(unit))
    table[40*unit:91*unit] = b"\x39"*(51*unit)
    return bytes(table)


def observe_parent(order, ui, image, visit):
    """Report actual calls independently of the journal's interpretation."""
    send = direct_io.call
    writes, barriers = [], []

    def intercept(function, *args, **kwargs):
        probe = (function is os.preadv and ui.session is not None and ui.session.active is not None
                 and ui.session.active.action.method == "probe")
        if not probe and function not in (os.pwritev, os.fsync, direct_io._remove_child):
            return send(function, *args, **kwargs)
        if function is os.fsync and len(writes) == 2:
            visit("settled", writes, len(barriers))

        def issue(*values):
            assert image.is_file() and os.path.samestat(os.fstat(values[0]), image.stat())
            if function is os.pwritev and writes:
                visit("before", writes, len(barriers))
            if function is os.fsync and len(writes) == 2:
                visit("barrier", writes, len(barriers))
            result = function(*values)
            if probe:
                visit("probe", writes, len(barriers))
            elif function is os.pwritev:
                writes.append(result)
                if len(writes) == 2:
                    visit("returned", writes, len(barriers))
            elif function is os.fsync:
                barriers.append(result)
                if len(writes) == 2:
                    visit("flushed", writes, len(barriers))
            else:
                visit("removed", writes, len(barriers))
            return result

        return send(issue, *args, **kwargs)

    with patch.object(direct_io, "call", intercept):
        run(order, ui)


def interrupt(base, pipe, unit, cut, records=None):
    # The parent chose a temporary filesystem supporting this alignment.
    # It owns cleanup even when the session cannot run a finally block.
    tempfile.tempdir = str(base)
    with incoming(received(unit), records=records) as (order, image, removals):
        ui = prepare(order)

        def stop(point, writes, barriers):
            if point == cut:
                evidence = dict(image=str(image.relative_to(base)), writes=writes,
                                barriers=barriers, removals=len(removals))
                if records is None:
                    evidence.update(witness=vars(ui.session.journal_witness),
                                    directory=str(order.recorder.directory.relative_to(base)))
                os.write(pipe, json.dumps(evidence).encode("ascii"))
                os._exit(0)

        observe_parent(order, ui, image, stop)


def interrupt_checkpoint(base, pipe, unit, mode, acknowledged, records=None):
    from disktest.simulation.direct_fixture import trial
    from .test_write_progress import ready
    tempfile.tempdir = str(base)
    with trial(unit=unit, blocks=48, window=16*unit, request_bytes=2*unit,
               records=records) as (order, image, root, *_):
        s = ready(order, mode)
        step(order, s)
        assert s.surface.coverage.count("written") == 16
        write, settle = os.pwritev, s.journal.settlement
        calls = []

        def stop():
            observed = dict(witness=vars(s.journal_witness), directory=str(root.relative_to(base)),
                            image=str(image.relative_to(base)), calls=calls)
            os.write(pipe, json.dumps(observed).encode("ascii"))
            os._exit(0)

        def short(fd, buffers, offset):
            assert image.is_file() and os.path.samestat(os.fstat(fd), image.stat())
            assert len(buffers[0]) == 2*unit and len(calls) < 3
            if len(calls) == 2:
                buffers = [memoryview(buffers[0])[:unit]]
            n = write(fd, buffers, offset)
            calls.append([offset, n])
            return n

        def acknowledge(row):
            # A visible settlement is insufficient until the owner has its witness.
            witness = settle(row)
            if not acknowledged:
                stop()
            return witness

        with patch.object(os, "pwritev", short), patch.object(s.journal, "settlement", acknowledge):
            step(order, s)
            assert acknowledged
            stop()


class ParentProcess(TestCase):
    def observe_exit(self, base, interrupt_order, *args):
        rd, wr = os.pipe()
        pid = os.fork()
        if not pid:
            os.close(rd)
            try:
                interrupt_order(base, wr, *args)
            except BaseException:
                import traceback
                traceback.print_exc()
            finally:
                os._exit(1)
        os.close(wr)
        with os.fdopen(rd, "rb") as stream:
            data = stream.read()
        self.assertEqual(os.waitpid(pid, 0)[1], 0)
        return json.loads(data)

    def test_loss_of_issuer_keeps_unmatched_observations_without_a_new_receipt(self):
        from .measure_issuer import CUTS, measure
        phases = ("reviewed baseline", "none", "before", "before", "accepted", "active",
                  "terminal", "settled without review", "reviewed short-self-test")
        self.assertEqual(len(phases), len(CUTS))
        for unit in (512, 4096):
            for cut, phase in zip(CUTS, phases):
                with self.subTest(unit=unit, cut=cut), _workspace(unit) as base:
                    result = measure(base, unit, cut)
                    self.assertEqual(result["diagnostic"], phase)
                    self.assertEqual(result["pending"], cut not in ("baseline", "settled", "reviewed"))
                    self.assertTrue(result["verified_checkpoint"])
                    self.assertFalse(result["verified_incomplete"])

    def test_interruption_needs_independent_native_and_journal_witnesses(self):
        from dataclasses import replace
        from hashlib import sha256
        from disktest.evidence import EVIDENCE_NAME
        from disktest.report import DiagnosticCheckpoint
        from .measure_issuer import interrupt

        with _workspace(512) as base:
            retained = self.observe_exit(base, interrupt, 512, "terminal")
            directory = base/retained["directory"]
            witness = PrefixWitness(**retained["witness"])
            checkpoint = DiagnosticCheckpoint(witness, retained["native_bytes"], retained["native_digest"])
            journal, native = directory/EVIDENCE_NAME, directory/"sas.jsonl"
            frames, data = journal.read_bytes(), native.read_bytes()
            lines = data.splitlines(keepends=True)
            output = StringIO()
            export_prefix(directory, checkpoint, output)
            original = output.getvalue().encode()
            self.assertIn(b"Diagnostic observation  terminal", original)
            self.assertIn(b"Settlement unconfirmed", original)
            self.assertNotIn(b"Effect  #2", original)

            def verify(proof=checkpoint, body=original):
                verify_saved_report(directory, BytesIO(body), incomplete=True, checkpoint=proof)

            def refuse(proof):
                sink = StringIO()
                with self.assertRaises(ValueError):
                    export_prefix(directory, proof, sink)
                self.assertFalse(sink.getvalue())
                with self.assertRaises(ValueError):
                    verify(proof)

            with patch("tempfile.TemporaryFile", side_effect=OSError("read-only")):
                verify()
            for body in (original[:-1], original+b"x", original.replace(b"terminal", b"accepted"),
                         original.replace(b"No grade", b"PASS")):
                self.assertNotEqual(body, original)
                with self.assertRaises(ValueError):
                    verify(body=body)
            for changed in (replace(checkpoint, native_bytes=len(data)-1),
                            replace(checkpoint, native_bytes=float(len(data))),
                            replace(checkpoint, native_digest="0"*64),
                            replace(checkpoint, journal=replace(witness, end=witness.end+1))):
                refuse(changed)
            for altered in (data[:-1], b"".join(lines[:-1]), data+lines[-1], data.replace(b"accepted", b"rejected")):
                self.assertNotEqual(data, altered)
                native.write_bytes(altered)
                refuse(checkpoint)
            # Even a new checksum cannot make invalid phase order or a foreign
            # ticket agree with this intent. A shorter valid prefix alone would
            # need the original independent witness to detect the loss.
            for index, key, value in ((2, "phase", "active"), (3, "ticket", 3), (4, "session", "other"),
                                      (4, "phase", "pending"), (5, "method", "extended-self-test")):
                edit = lines.copy()
                item = json.loads(edit[index])
                item[key] = value
                edit[index] = json.dumps(item, separators=(",", ":"), sort_keys=True).encode()+b"\n"
                altered = b"".join(edit)
                native.write_bytes(altered)
                refuse(DiagnosticCheckpoint(witness, len(altered), sha256(altered).hexdigest()))
            native.unlink()
            refuse(checkpoint)
            native.touch(mode=0o600)
            native.write_bytes(data)
            for modified in (frames[:-1], frames+frames, frames+b"x"):
                journal.write_bytes(modified)
                refuse(checkpoint)
            journal.write_bytes(frames)
            verify()

    def test_extended_test_can_outlive_the_last_independent_checkpoint(self):
        from disktest.report import DiagnosticCheckpoint
        from disktest.simulation.direct_fixture import Station, trial
        from .test_direct_order import launch

        def issue(base, pipe, unit, cut):
            tempfile.tempdir = str(base)
            station = Station()
            with trial(unit=unit, firmware=station) as (order, image, root, *_):
                ui = prepare(order, "smart")
                ui.edit(short_self_test=False)
                s = station.s = order.start(ui, ui.preview)
                for method in ("baseline", "write", "flush", "compare"):
                    self.assertEqual(step(order, s), method)
                ticket = launch(s)
                self.assertEqual(ticket.action.method, "extended-self-test")

                def retain():
                    packet = dict(directory=str(root.relative_to(base)), witness=vars(s.journal_witness),
                                  size=order.recorder.size, digest=order.recorder.digest.hexdigest())
                    data = json.dumps(packet).encode("ascii")
                    self.assertEqual(os.write(pipe, data), len(data))

                send = station.submit

                def submit(raw, header):
                    if raw[:1] != b"\x1d" or cut == "journal":
                        return send(raw, header)
                    retain()
                    result = send(raw, header)
                    self.assertTrue(station.running)
                    if cut == "unchanged":
                        os._exit(0)
                    return result

                station.submit = submit
                poll = order.submit(ticket, s.clock)
                if cut == "journal":
                    poll(1)
                    review = s.journal.review

                    def append(row):
                        retain()
                        return review(row)

                    with patch.object(s.journal, "review", append):
                        poll(2)
                    self.assertIsNone(s.active)
                self.assertEqual(len(station.commands), 1)
                os._exit(0)

        for cut, unit in (("unchanged", 4096), ("native", 512), ("journal", 4096)):
            with self.subTest(cut=cut), _workspace(unit) as base:
                saved = self.observe_exit(base, issue, unit, cut)
                root = base/saved["directory"]
                witness = PrefixWitness(**saved["witness"])
                proof = DiagnosticCheckpoint(witness, saved["size"], saved["digest"])
                state = replay(root, witness)
                self.assertTrue(state.verified)
                self.assertIsNone(state.problem)
                self.assertEqual(len(state.observed)-len(state.synced), int(cut == "journal"))
                self.assertEqual((root/"sas.jsonl").stat().st_size > saved["size"], cut == "native")
                self.assertEqual(state.history.sample_bytes, unit)
                out = StringIO()
                if cut != "unchanged":
                    with self.assertRaises(ValueError):
                        export_prefix(root, proof, out)
                    self.assertFalse(out.getvalue())
                    continue
                export_prefix(root, proof, out)
                body = out.getvalue().encode()
                self.assertIn(b"Submission unknown", body)
                self.assertIn(b"Charged samples  4096 bytes", body)
                self.assertIn(b"Result  No grade", body)
                verify_saved_report(root, BytesIO(body), incomplete=True, checkpoint=proof)

    def test_same_short_write_before_and_after_owner_receives_the_witness(self):
        for mode, unit in (("write", 512), ("verify", 4096)):
            for acknowledged in (False, True):
                with self.subTest(mode=mode, acknowledged=acknowledged), _workspace(unit) as base:
                    observed = self.observe_exit(base, interrupt_checkpoint, unit, mode, acknowledged)
                    self.assertEqual(observed["calls"], [[16*unit, 2*unit], [18*unit, 2*unit], [20*unit, unit]])
                    raw = (base/observed["image"]).read_bytes()
                    self.assertEqual(raw[21*unit:], bytes(27*unit))
                    self.assertEqual(any(raw[16*unit:21*unit]), mode == "verify")
                    root = base/observed["directory"]
                    witness = PrefixWitness(**observed["witness"])
                    state = replay(root, witness)
                    self.assertTrue(state.verified)
                    self.assertEqual(len(state.observed) - len(state.synced), int(not acknowledged))
                    self.assertIsNone(replay(root).history)
                    h = state.history
                    self.assertEqual(h.last.span, (16*unit, 32*unit))
                    self.assertEqual(h.principal_bytes, (20 if acknowledged else 16)*unit)
                    self.assertEqual(h.outstanding, not acknowledged)
                    self.assertEqual(h.unresolved, acknowledged)
                    self.assertEqual(h.pending_write, (20*unit, 22*unit) if acknowledged else None)
                    report = StringIO()
                    export_prefix(root, witness, report)
                    body = report.getvalue().encode()
                    self.assertIn(b"Result  No grade", body)
                    self.assertEqual(b"Unconfirmed request" in body, acknowledged)
                    with self.assertRaises(ValueError):
                        verify_saved_report(root, BytesIO(body))
                    if acknowledged:
                        verify_saved_report(root, BytesIO(body), incomplete=True)
                        native = root/"sas.jsonl"
                        native.write_bytes(native.read_bytes()[:-1])
                    with self.assertRaises(ValueError):
                        verify_saved_report(root, BytesIO(body), incomplete=True)

    def test_unknown_barrier_needs_a_new_flush_without_repeating_the_write(self):
        from .test_closing_inventory import change
        for mode, unit, missing in (("write", 512, "barrier"), ("verify", 4096, "flushed")):
            for replace in (False, True):
                with self.subTest(mode=mode, replace=replace), incoming(received(unit)) as (order, image, removed):
                    ui = prepare(order, mode)
                    actions, counts = [], []

                    def observe(point, writes, barriers):
                        if point == missing and "fault" not in actions:
                            actions.append("fault")
                            raise OSError("no acknowledgement of parent flush")
                        if point == "probe":
                            self.assertEqual(ui.session.surface.coverage.count("persisted"), 0)
                            self.assertFalse(removed)
                            if replace:
                                change(order.owner._sysfs, "child")
                        if point in ("probe", "flushed", "removed"):
                            actions.append(point)
                            counts.append((writes[:], barriers))

                    observe_parent(order, ui, image, observe)
                    s = ui.session
                    expected = ["fault", "probe"] + ([] if replace else ["flushed", "removed"])
                    self.assertEqual(actions, expected)
                    initial = 1 + int(missing == "flushed")
                    self.assertEqual(counts, [([unit, 128*unit], initial + int(i > 0))
                                              for i in range(len(expected)-1)])
                    self.assertEqual(len(removed), int(not replace))
                    self.assertEqual(s.surface.coverage.count("persisted"), 0 if replace else 128)
                    self.assertEqual(s.lost, replace)
                    self.assertEqual(s.decision().grade, None if replace else "PASS")
                    saved = replay(order.recorder.directory, s.journal_witness)
                    self.assertTrue(saved.verified)
                    self.assertEqual(saved.history.principal_bytes, 128*unit)
                    self.assertEqual(saved.history.review.method, "custody" if replace else "post")
                    self.assertEqual(saved.history.review.decision, s.decision())

    def test_bytes_alone_cannot_settle_a_parent_write_or_a_child_removal(self):
        for unit in (512, 4096):
            for cut in ("before", "returned", "settled", "flushed", "removed"):
                with self.subTest(unit=unit, cut=cut), _workspace(unit) as base:
                    observed = self.observe_exit(base, interrupt, unit, cut)
                    pending = cut in ("before", "returned")
                    self.assertEqual(observed["writes"], [unit] if cut == "before" else [unit, 128*unit])
                    self.assertEqual(observed["barriers"], 1 + int(cut in ("flushed", "removed")))
                    self.assertEqual(observed["removals"], int(cut == "removed"))
                    expected = b"\xa5"*unit + received(unit)[unit:] if cut == "before" else bytes(128*unit)
                    self.assertEqual((base/observed["image"]).read_bytes(), expected)
                    root = base/observed["directory"]
                    witness = PrefixWitness(**observed["witness"])
                    state = replay(root, witness)
                    self.assertTrue(state.verified)
                    h = state.history
                    self.assertEqual(h.sample_bytes, unit)
                    self.assertEqual(h.principal_bytes, 0 if pending else 128*unit)
                    self.assertEqual(h.outstanding, pending)
                    self.assertEqual(h.last.method, "zero")
                    self.assertEqual(h.last.span, (0, 128*unit))
                    slot = (base/observed["image"]).parent/"dev"/"block"/"8:1"
                    self.assertEqual(slot.is_symlink(), cut != "removed")
                    expected_review = None if pending else "flush" if cut == "removed" else "zero"
                    self.assertEqual(h.review and h.review.method, expected_review)
                    self.assertIsNone(h.review and h.review.decision.grade)
                    self.assertIsNone(replay(root).history)
                    report = StringIO()
                    export_prefix(root, witness, report)
                    text = report.getvalue()
                    self.assertEqual("Outstanding effect" in text, pending)
                    self.assertIn("Result  No grade", text)
                    for incomplete in (False, True):
                        with self.assertRaises(ValueError):
                            verify_saved_report(root, BytesIO(text.encode()), incomplete=incomplete)
