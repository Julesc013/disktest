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
