"""Actual disposable process checks for the revised default action."""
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
