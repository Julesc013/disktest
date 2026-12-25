"""A04/A11/A13/A16/A28. A cancellation callback can also change the order."""
import os
from unittest import TestCase

from disktest.controls import Command, ControlRequest
from disktest.evidence import replay
from disktest.supervision import supervised_write
from .test_direct_order import prepare, step as advance, trial
from .test_intent_gate import damage
from .test_scratch_exclusion import peer
from .test_scratch_file import ready, step


class LastPoll(TestCase):
    def test_control_and_intent_are_current_after_every_write_poll(self):
        for unit in (512, 4096):
            for route in ("file", "helper", "direct", "session"):
                for event in ("clean", "cancel", "end", "journal", "peer", "both"):
                    with self.subTest(unit=unit, route=route, event=event):
                        self.exercise(unit, route, event)

    def exercise(self, unit, route, event):
        direct = route in ("direct", "session")
        with (trial(unit=unit) if direct else ready(unit)) as row:
            if direct:
                order, path, root = row[:3]
                ui = prepare(order, "write")
                s = order.start(ui, ui.preview)
                self.assertEqual(advance(order, s), "baseline")
            else:
                s, layout, worker, image, _, _, root = row
                path = image.path
                for method in "baseline label activity health read clear".split():
                    step(s, layout, worker, method)

            seen = []
            def poll(source):
                if source != route or seen:
                    return False
                if direct and not order.owner.image_leased:
                    return False
                if source == "file" and image._uncertain is None:
                    return False
                seen.append(event)
                if event == "journal":
                    damage(root, "replace")
                if event == "end":
                    self.assertTrue(s.control(ControlRequest(s.control_revision, ticket.sequence, Command.END)))
                if event in ("peer", "both"):
                    self.assertEqual(peer(path), "blocked")
                return event in ("cancel", "both")

            ticket = s.launch(s.choose(s.clock), s.plan.target, s.clock,
                              cancelled=lambda: poll("session" if direct else "file"))
            self.assertEqual(ticket.action.method, "write")
            try:
                if direct:
                    with order.transfer(ticket, lambda: poll("direct")) as job:
                        while not job.settled:
                            job.poll(s.clock)
                elif route == "helper":
                    with supervised_write(s, ticket, image, cancelled=lambda: poll("helper")) as job:
                        self.assertEqual(job.started, event == "clean")
                else:
                    s.settle(ticket, worker.execute(ticket), s.clock)
            except OSError:
                if event != "journal" or not s.journal_failed:
                    raise
            self.assertEqual(seen, [event])
            actual = path.read_bytes()[:unit] if direct else os.pread(image._file_fd, unit, 0)
            self.assertEqual(actual, b"\xa5"*unit if event == "clean" else bytes(unit))
            if event == "journal":
                self.assertTrue(s.journal_failed)
                self.assertFalse(s.lost)
            else:
                state = replay(root, s.journal_witness)
                self.assertTrue(state.verified)
                self.assertEqual(state.history.sample_bytes, unit if event == "clean" else 0)
                self.assertFalse(state.history.unresolved)
                self.assertEqual(s.lost, event in ("peer", "both"))

    def test_control_callback_cannot_swap_the_target_or_its_users(self):
        from unittest.mock import patch
        from disktest import linux_owner
        from .test_closing_inventory import change
        from .test_received_partitions import incoming, mbr

        for route in ("direct", "session"):
            for fault in ("clean", "mount", "child", "backing", "descriptor"):
                with self.subTest(route=route, fault=fault), incoming(mbr(512)) as (order, image, removals):
                    owner = order.owner
                    ui = prepare(order)
                    s = order.start(ui, ui.preview)
                    self.assertEqual(advance(order, s), "baseline")
                    seen = []
                    def poll(source):
                        if source == route and owner.image_leased and not seen:
                            seen.append(fault)
                            if fault == "descriptor":
                                (owner._proc/"101/task/101/fd/14").touch()
                            else:
                                change(owner._sysfs, fault)
                        return False

                    ticket = s.launch(s.choose(s.clock), s.plan.target, s.clock,
                                      cancelled=lambda: poll("session"))
                    self.assertEqual(ticket.action.method, "write")
                    with patch.object(linux_owner, "_raw_device", return_value=("block", (8, 1))), \
                            patch.object(os, "pwritev", wraps=os.pwritev) as writes, \
                            order.transfer(ticket, lambda: poll("direct")) as job:
                        while not job.settled:
                            job.poll(s.clock)
                    self.assertEqual(seen, [fault])
                    clean = fault == "clean"
                    self.assertEqual(writes.call_count, int(clean))
                    self.assertFalse(removals)
                    self.assertEqual(s.lost, not clean)
                    if not clean:
                        self.assertEqual(image.read_bytes(), mbr(512))
                    history = replay(order.recorder.directory, s.journal_witness)
                    self.assertTrue(history.verified)
                    self.assertFalse(history.history.unresolved)
                    self.assertEqual(history.history.sample_bytes, 512 if clean else 0)

    def test_active_journal_must_survive_the_last_host_walk(self):
        from unittest.mock import patch
        from disktest import direct_io
        from disktest.evidence import EVIDENCE_NAME, JournalUncertain
        from .test_direct_order import run
        from .test_received_partitions import incoming, mbr

        for cleanup in (False, True):
            for fault in ("clean", "stamp", "replace"):
                with self.subTest(cleanup=cleanup, fault=fault), incoming(mbr(512)) as (order, image, removals):
                    ui = prepare(order)
                    owner = order.owner
                    root = order.recorder.directory
                    path = root/EVIDENCE_NAME
                    chosen = direct_io._remove_child if cleanup else os.pwritev
                    send, dispatch, tasks = direct_io.call, owner.check_dispatch, owner._tasks
                    ready, seen, issued = [], [], []
                    def checked():
                        dispatch()
                        ready.append(1)
                    def walk(*args):
                        if ready and not seen:
                            seen.append(fault)
                            data = path.read_bytes()
                            if fault == "stamp":
                                st = path.stat()
                                os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns-10**9))
                            elif fault == "replace":
                                damage(root, fault)
                            self.assertEqual(data, path.read_bytes())
                        return tasks(*args)
                    def issue(fn, *args, **kwargs):
                        if fn is not chosen or seen:
                            return send(fn, *args, **kwargs)
                        def count(*values):
                            issued.append(1)
                            return fn(*values)
                        with patch.object(owner, "check_dispatch", checked), patch.object(owner, "_tasks", walk):
                            return send(count, *args, **kwargs)
                    with patch.object(direct_io, "call", issue):
                        try:
                            run(order, ui)
                        except (JournalUncertain, PermissionError):
                            if fault == "clean" or not ui.session.journal_failed:
                                raise
                    self.assertEqual(seen, [fault])
                    clean = fault == "clean"
                    self.assertEqual(len(issued), int(clean))
                    self.assertEqual(len(removals), int(clean))
                    self.assertEqual(ui.session.decision().grade, "PASS" if clean else None)
                    self.assertEqual(image.read_bytes(), bytes(128*512) if cleanup or clean else mbr(512))
                    if not clean:
                        self.assertTrue(ui.session.journal_failed)
