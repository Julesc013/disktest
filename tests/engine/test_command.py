"""Real PTY, command and storage workers. Separate order stalls are independent."""
from concurrent.futures import ThreadPoolExecutor
import io
import os
from pathlib import Path
import pty
import signal
import sys
from tempfile import TemporaryDirectory
import threading
import time
import unittest
from unittest.mock import patch

from disktest.command import Commands
from disktest.output import Output


class WorkerControl(unittest.TestCase):
    def test_control_bound_to_attempt(self):
        with TemporaryDirectory() as tmp:
            log = Output(tmp, io.StringIO())
            self.addCleanup(log.close)
            cmd = Commands(log)
            cmd.begin("Active", "No proof yet", "Skip this step")
            master, slave = pty.openpty()
            self.addCleanup(os.close, master)
            def send():
                time.sleep(0.25)
                os.kill(os.getpid(), signal.SIGINT)
                time.sleep(0.08)
                os.write(master, b"s\n")
            thread = threading.Thread(target=send)
            with os.fdopen(slave) as terminal, patch("sys.stdin", terminal), cmd.controls():
                thread.start()
                begin = time.monotonic()
                result = cmd.run((sys.executable, "-c", "import time; time.sleep(9)"),
                                 timeout=5, interruptible=True)
                thread.join()
                self.assertTrue(cmd.skip)
                self.assertEqual(result.code, -signal.SIGTERM)
                self.assertTrue(result.cancelled)
                self.assertLess(time.monotonic()-begin, 4)
                cmd.begin("Next step", "New attempt", "Skip this step")
                self.assertFalse(cmd.skip)
                cmd.interrupted = True
                os.write(master, b"s\n")
                cmd.poll(settled=True)
                self.assertFalse(cmd.skip)
            self.assertIn("No step skipped", log.screen.getvalue())

    def test_unrelated_orders_progress(self):
        for count in (2, 8, 11, 16):
            with TemporaryDirectory() as tmp, ThreadPoolExecutor(max_workers=count) as pool:
                entered, release = threading.Event(), threading.Event()
                def stalled():
                    entered.set()
                    return release.wait(20)
                def order(index):
                    log = Output(tmp, io.StringIO())
                    cmd = Commands(log)
                    try:
                        if index == 0:
                            cmd.blocking("Simulated stalled flush", stalled)
                        with (Path(tmp)/str(index)).open("xb") as stream:
                            result = cmd.run(("dd", "if=/dev/zero", "count=1", "bs=4096"),
                                             stdout=stream)
                            self.assertEqual(result.code, 0)
                            os.fsync(stream.fileno())
                            self.assertEqual(stream.tell(), 4096)
                        return log.root
                    finally:
                        log.close()
                slow = pool.submit(order, 0)
                try:
                    self.assertTrue(entered.wait(3))
                    others = [pool.submit(order, n) for n in range(1, count)]
                    self.assertEqual(len({f.result(12) for f in others}), count-1)
                    self.assertFalse(slow.done())
                finally:
                    release.set()
                slow.result(5)

    def test_late_input_never_skips_next_attempt(self):
        with TemporaryDirectory() as tmp:
            log = Output(tmp, io.StringIO())
            self.addCleanup(log.close)
            cmd = Commands(log)
            master, slave = pty.openpty()
            self.addCleanup(os.close, master)
            with os.fdopen(slave) as terminal, patch("sys.stdin", terminal):
                cmd.begin("health", "status")
                cmd.interrupted = True
                cmd.poll()
                os.write(master, b"s\n")
                cmd.begin("long", "one", "Omit")
                cmd.poll()
                self.assertFalse(cmd.skip)
                self.assertFalse(cmd.waiting)

    def test_timeout_covers_descendant_holding_pipe(self):
        with TemporaryDirectory() as tmp:
            log = Output(tmp, io.StringIO())
            self.addCleanup(log.close)
            cmd = Commands(log)
            now = time.monotonic()
            result = cmd.run((sys.executable, "-c", "import subprocess; subprocess.Popen(['sleep','8'])"),
                             timeout=0.3)
            self.assertTrue(result.timed_out)
            self.assertLess(time.monotonic() - now, 5)
