"""W14-03/04/05/06 · A04/A12/A13/A16/A28. Survive the issuer without a final message."""
from io import BytesIO, StringIO
import os
import signal
import tempfile
from unittest import TestCase
from unittest.mock import patch

from disktest.evidence import EVIDENCE_NAME
from disktest.simulation.direct_fixture import Station, trial
from disktest.simulation.host_fixture import _workspace
from .measure_issuer import CUTS, interrupt
from .test_direct_diagnostic import start
from .test_direct_order import launch, step
from . import test_parent_process


def lose(base, unit=512, cut="returned"):
    from disktest.diagnostic_checkpoint import observe, recover
    root = base/"kept"
    root.mkdir(mode=0o700)
    with observe(root):
        calls = test_parent_process.ParentProcess().observe_exit(base, interrupt, unit, cut, root)
        assert calls == int(cut not in ("baseline", "intent", "before"))
        try:
            recover(root, StringIO())
        except (OSError, ValueError):
            pass
        else:
            raise AssertionError("recovery overlapped the live observer")
    return root


class CheckpointObserver(TestCase):
    def test_joint_receipt_survives_loss_of_both_processes_after_delivery(self):
        from disktest.diagnostic_checkpoint import NAME, observe, recover, verify
        with _workspace(512) as base:
            root = base/"kept"
            root.mkdir(mode=0o700)
            with observe(root) as watch:
                self.assertEqual(test_parent_process.ParentProcess().observe_exit(
                    base, interrupt, 512, "active", root), 1)
                # No EOF yet. Cut off the observer before it can run any cleanup.
                os.kill(watch.pid, signal.SIGKILL)
            self.assertTrue((root/NAME).is_file())
            body = StringIO()
            recover(root, body)
            self.assertIn("Diagnostic observation  active", body.getvalue())
            self.assertIn("Settlement unconfirmed", body.getvalue())
            verify(root, BytesIO(body.getvalue().encode()))

    def test_do_not_overwrite_a_replacement_or_start_after_observer_storage_failure(self):
        from disktest.diagnostic_checkpoint import NAME, observe
        for cause in ("moved", "full", "changed", "other-store"):
            with self.subTest(cause=cause), _workspace(512) as base:
                root = base/"kept"
                root.mkdir(mode=0o700)
                station = Station()
                real = os.pwrite
                def write(fd, data, position):
                    if (cause == "full" and (root/NAME).exists()
                            and os.path.samestat((root/NAME).stat(), os.fstat(fd))):
                        return real(fd, data[:-1], position)
                    return real(fd, data, position)
                with patch.object(os,"pwrite",write):
                    with observe(root), trial(records=root, firmware=station) as (order,image,*_):
                        s = start(order, station)
                        self.assertEqual(step(order,s), "baseline")
                        ticket = launch(s)
                        path = root/NAME
                        if cause == "moved":
                            path.rename(root/"detached")
                            path.write_bytes(b"foreign")
                            path.chmod(0o600)
                        elif cause == "changed":
                            path.write_bytes(bytes(path.stat().st_size))
                        elif cause == "other-store":
                            root.rename(base/"detached")
                            root.mkdir(mode=0o700)
                            path.write_bytes(b"foreign")
                        if cause == "other-store":
                            # The journal itself was detached. Its denial
                            # cannot be recorded on the substitute.
                            from disktest.evidence import JournalUncertain
                            with self.assertRaises(JournalUncertain):
                                order.submit(ticket,s.clock)
                            self.assertTrue(s.journal_failed)
                            self.assertEqual(s.denied.ticket,ticket.sequence)
                        else:
                            self.assertIsNone(order.submit(ticket,s.clock))
                        self.assertFalse(station.commands)
                        self.assertIsNone(s.decision().grade)
                        self.assertFalse(any(image.read_bytes()))
                if cause in ("moved", "other-store"):
                    self.assertEqual(path.read_bytes(),b"foreign")

    def test_observer_storage_rounds_separately_before_acquisition(self):
        from types import SimpleNamespace
        from disktest.evidence import check_storage
        with _workspace(512) as base:
            budget = SimpleNamespace(f_frsize=4096, f_bavail=2)
            with patch("os.fstatvfs", return_value=budget):
                check_storage(base, 1, 1)
                with self.assertRaises(PermissionError):
                    check_storage(base, 1, 1, checkpoint=204)
                budget.f_bavail += 1
                check_storage(base, 1, 1, checkpoint=204)

    def test_no_farewell_from_the_issuer_at_nine_distinct_boundaries(self):
        from disktest.diagnostic_checkpoint import recover, verify
        phases = ("reviewed baseline", "none", "before", "before", "accepted", "active",
                  "terminal", "settled without review", "reviewed short-self-test")
        for unit in (512, 4096):
            for cut, phase in zip(CUTS, phases):
                with self.subTest(unit=unit, cut=cut), _workspace(unit) as base:
                    root = lose(base, unit, cut)
                    initial = {p.name:p.read_bytes() for p in root.iterdir()}
                    output = StringIO()
                    recover(root, output)
                    text = output.getvalue()
                    self.assertIn("Diagnostic observation  "+phase+"\n", text)
                    self.assertIn("No authority to resume", text)
                    self.assertIn("Result  No grade", text)
                    self.assertEqual("Submission unknown" in text, cut in ("intent", "before", "returned"))
                    self.assertEqual("Settlement unconfirmed" in text, cut not in ("baseline", "settled", "reviewed"))
                    verify(root, BytesIO(text.encode()))
                    with self.assertRaises(ValueError):
                        verify(root, BytesIO(text.replace("No grade", "PASS").encode()))
                    self.assertEqual(initial, {p.name:p.read_bytes() for p in root.iterdir()})

    def test_fresh_name_same_bytes_torn_record_and_changed_tail(self):
        from disktest.diagnostic_checkpoint import NAME, recover
        for name in (NAME, EVIDENCE_NAME, "sas.jsonl"):
            for change in ("absent", "short", "long", "same", "damaged"):
                with self.subTest(name=name, change=change), _workspace(512) as base:
                    root = lose(base)
                    path = root/name
                    original = path.read_bytes()
                    if change == "absent":
                        path.unlink()
                    elif change == "same":
                        path.rename(root/"saved")
                        path.write_bytes(original)
                        path.chmod(0o600)
                    elif change == "damaged":
                        path.write_bytes(bytes([original[0]^1])+original[1:])
                    else:
                        path.write_bytes(original[:-1] if change=="short" else original+b"x")
                    sink = StringIO()
                    with self.assertRaises((OSError, ValueError)):
                        recover(root, sink)
                    self.assertEqual(sink.getvalue(), "")

    def test_observer_loss_denies_an_unissued_test_but_drains_an_accepted_one(self):
        from disktest.diagnostic_checkpoint import observe
        for submitted in (False, True):
            with self.subTest(submitted=submitted), _workspace(512) as base:
                root = base/"kept"
                root.mkdir(mode=0o700)
                station = Station()
                with observe(root) as watch, trial(records=root, firmware=station) as (order, image, *_):
                    s = start(order, station)
                    self.assertEqual(step(order, s), "baseline")
                    ticket = launch(s)
                    if submitted:
                        poll = order.submit(ticket, s.clock)
                    watch.disconnect()
                    if submitted:
                        poll(1)
                        poll(2)
                    else:
                        self.assertIsNone(order.submit(ticket, s.clock))
                    self.assertEqual(len(station.commands), int(submitted))
                    self.assertFalse(station.running)
                    self.assertIsNone(s.active)
                    self.assertIsNone(s.decision().grade)
                    self.assertFalse(any(image.read_bytes()))

    def test_loss_between_sync_and_handoff_never_infers_a_receipt(self):
        from disktest.diagnostic_checkpoint import observe, recover
        for stage in ("baseline", "intent", "native", "settlement", "review"):
            with self.subTest(stage=stage), _workspace(512) as base:
                root = base/"kept"
                root.mkdir(mode=0o700)

                def between(parent, pipe):
                    tempfile.tempdir = str(parent)
                    station = Station()
                    with trial(records=root, firmware=station) as (order, *_):
                        s = start(order, station)
                        def cut(target, name):
                            real = getattr(target, name)
                            def synced(*args, **kwargs):
                                real(*args, **kwargs)
                                os.write(pipe, b"true")
                                os._exit(0)
                            return patch.object(target, name, synced)

                        if stage == "baseline":
                            with cut(s.journal, "review"):
                                step(order, s)
                        step(order, s)
                        if stage == "intent":
                            with cut(s.journal, "intent"):
                                launch(s)
                        ticket = launch(s)
                        if stage == "native":
                            with cut(order.recorder, "record"):
                                order.submit(ticket, s.clock)
                        poll = order.submit(ticket, s.clock)
                        poll(1)
                        with cut(s.journal, stage):
                            poll(2)

                with observe(root):
                    self.assertTrue(test_parent_process.ParentProcess().observe_exit(base, between))
                sink = StringIO()
                with self.assertRaises((OSError, ValueError)):
                    recover(root, sink)
                self.assertFalse(sink.getvalue())
