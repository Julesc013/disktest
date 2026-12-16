"""Actual disposable process checks for the revised default action."""
import os
import unittest

from support.worker_pty import PtySession


class PauseDefault(unittest.TestCase):
    def worker(self):
        worker = PtySession(self, duration=1.2, lock=True)
        self.addCleanup(worker.close)
        pid = worker.ready()
        worker.interrupt()
        worker.wait("Worker state: paused")
        return worker, pid

    def test_enter_resumes_the_same_worker_without_quit_confirmation(self):
        worker, pid = self.worker()
        worker.wait("Resume this run")
        worker.answer("")
        result = worker.result()
        self.assertEqual(result["returncode"], 0)
        self.assertFalse(result["interrupted"])
        self.assertIn("WORKER_DONE %s" % pid, result["stdout"])
        self.assertNotIn("Quit this run?", worker.text)

    def test_quit_still_requires_explicit_yes_and_default_no(self):
        worker, pid = self.worker()
        worker.answer("no")
        worker.wait("Quit this run?")
        before = worker.counter.read_text()
        worker.answer("")
        worker.wait("Resume this run [Yes]", after="Quit this run?")
        self.assertEqual(worker.counter.read_text(), before)
        worker.answer("")
        result = worker.result()
        self.assertEqual(result["returncode"], 0)
        self.assertIn("WORKER_DONE %s" % pid, result["stdout"])

    def test_idle_pause_heartbeat_does_not_reprint_the_panel(self):
        worker, _pid = self.worker()
        worker.wait("Resume this run")
        worker.drain(.3)
        before = worker.text.count("Resume this run")
        worker.drain(.9)
        self.assertEqual(worker.text.count("Resume this run"), before)
        worker.answer("yes")
        self.assertEqual(worker.result()["returncode"], 0)

    def test_repeated_interrupt_keeps_explicit_keyboard_focus_without_submitting(self):
        worker, pid = self.worker()
        worker.wait("Resume this run [Yes]")
        os.write(worker.fd, b"\t")
        worker.wait("Resume this run [No]")
        before = worker.counter.read_text()
        worker.interrupt()
        worker.wait("Resume this run [No]", after="Still paused.")
        self.assertEqual(worker.counter.read_text(), before)
        self.assertNotIn("Quit this run?", worker.text)
        worker.answer("")
        worker.wait("Quit this run? [No]")
        worker.answer("no")
        worker.wait("Resume this run [Yes]", after="Quit this run?")
        worker.answer("yes")
        result = worker.result()
        self.assertFalse(result["interrupted"])
        self.assertIn("WORKER_DONE %s" % pid, result["stdout"])

    def test_target_bound_non_surface_worker_cannot_accept_skip(self):
        for input_mode in ("auto", "line"):
            with self.subTest(input_mode=input_mode):
                setup = ("r.set_target_context(reference='/dev/SYNTHETIC-NOT-OPENED')\n"
                         "r.operation_label='Required barrier fixture'\n"
                         "r.ui.input_mode=%r" % input_mode)
                worker = PtySession(self, mode="boundary", duration=20, timeout=25,
                                    setup=setup, lock=True, controlled_release=True)
                self.addCleanup(worker.close)
                pid = worker.ready()
                worker.interrupt()
                worker.wait("Resume this run [Yes]")
                self.assertNotIn("Skip step [s]", worker.text)
                worker.answer("skip")
                worker.wait("Choose a displayed action.")
                worker.wait("Resume this run [Yes]", after="Choose a displayed action.")
                worker.wait_for_counter_advance()
                worker.answer("")
                worker.wait("RESUME_CHECK_OK")
                worker.release_marker.touch(mode=0o600, exist_ok=False)
                result = worker.result()
                self.assertFalse(result["skipped"] or result["interrupted"])
                self.assertEqual(result["returncode"], 0)
                self.assertIn("WORKER_DONE %s" % pid, result["stdout"])

    def test_interrupt_discards_already_read_quit_answer_in_both_input_modes(self):
        for mode in ("worker", "boundary", "pause-point"):
            for input_mode in ("auto", "line"):
                with self.subTest(mode=mode, input_mode=input_mode):
                    setup = """
import os, signal
from disktest.terminal_ui import ControlInput
r.set_target_context(reference='/dev/SYNTHETIC-NOT-OPENED')
r.ui.input_mode = %r
feed = ControlInput.feed
armed = True
def interrupt_old_answer(control, data, now=None):
    global armed
    if armed and control.panel.label == 'Quit this run?' and b'\\n' in data:
        armed = False
        print('FIXTURE INTERRUPT BEFORE ANSWER', flush=True)
        os.kill(os.getpid(), signal.SIGINT)
    return feed(control, data, now)
ControlInput.feed = interrupt_old_answer
""" % input_mode
                    point = mode == "pause-point"
                    worker = PtySession(self, mode=mode, duration=20 if mode == "boundary" else 1.3,
                                        timeout=25, setup=setup, lock=True, point=point, controlled_release=(mode == "boundary"))
                    self.addCleanup(worker.close)
                    if not point:
                        pid = worker.ready()
                        worker.interrupt()
                    worker.wait("Resume this run [Yes]")
                    worker.answer("no")
                    worker.wait("Quit this run? [No]")
                    worker.answer("yes")
                    worker.wait("FIXTURE INTERRUPT BEFORE ANSWER")
                    worker.wait("Quit this run? [No]", after="FIXTURE INTERRUPT BEFORE ANSWER", deadline=4)
                    self.assertNotIn("canonical: quit", worker.text)
                    worker.answer("")
                    worker.wait("Resume this run [Yes]", after="Quit this run? [No]")
                    worker.answer("")
                    worker.wait("RESUME_CHECK_OK")
                    if point:
                        worker.wait("POINT_RESULT")
                        continue
                    if worker.release_marker:
                        worker.release_marker.touch(mode=0o600, exist_ok=False)
                    result = worker.result()
                    self.assertFalse(result["interrupted"])
                    self.assertIn("WORKER_DONE %s" % pid, result["stdout"])
