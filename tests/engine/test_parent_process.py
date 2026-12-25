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
from .test_direct_order import prepare, run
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


def interrupt(base, pipe, unit, cut):
    # The parent chose a temporary filesystem supporting this alignment.
    # It owns cleanup even when the session cannot run a finally block.
    tempfile.tempdir = str(base)
    with incoming(received(unit)) as (order, image, removals):
        ui = prepare(order)

        def stop(point, writes, barriers):
            if point == cut:
                evidence = dict(witness=vars(ui.session.journal_witness),
                                directory=str(order.recorder.directory.relative_to(base)),
                                image=str(image.relative_to(base)), writes=writes,
                                barriers=barriers, removals=len(removals))
                os.write(pipe, json.dumps(evidence).encode("ascii"))
                os._exit(0)

        observe_parent(order, ui, image, stop)


class ParentProcess(TestCase):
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
                    rd, wr = os.pipe()
                    pid = os.fork()
                    if not pid:
                        os.close(rd)
                        try:
                            interrupt(base, wr, unit, cut)
                        finally:
                            os._exit(1)
                    os.close(wr)
                    with os.fdopen(rd, "rb") as stream:
                        data = stream.read()
                    self.assertEqual(os.waitpid(pid, 0)[1], 0)
                    observed = json.loads(data)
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
