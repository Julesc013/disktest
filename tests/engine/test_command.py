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

    def test_control_answer_and_log_match_on_same_echoing_terminal(self):
        import re
        import select
        for answer in ("e", "s", "R", ""):
            with self.subTest(answer=answer), TemporaryDirectory() as tmp:
                master, slave = pty.openpty()
                try:
                    with os.fdopen(os.dup(slave), "r", encoding="utf-8") as keyboard, \
                            os.fdopen(slave, "w", encoding="utf-8") as screen, \
                            patch("sys.stdin", keyboard), \
                            patch.dict(os.environ, {"TERM":"xterm", "NO_COLOR":""}):
                        log = Output(tmp, screen)
                        log.enable_log(True)
                        cmd = Commands(log)
                        cmd.begin("Active", "Candidate", "Skip operation")
                        cmd.interrupted = True
                        cmd.poll()
                        self.assertTrue(cmd.waiting)
                        os.write(master, (answer+"\n").encode())
                        self.assertTrue(select.select([keyboard], [], [], 2)[0])
                        cmd.poll()
                        self.assertFalse(cmd.waiting)
                        log.say("Decision recorded")
                        log.close()
                        captured = bytearray()
                        while select.select([master], [], [], 0.08)[0]:
                            captured.extend(os.read(master, 8192))
                        plain = re.sub(rb"\x1b\[[0-9;]+m", b"", captured).replace(b"\r\n", b"\n")
                        self.assertEqual(plain, (log.root / "order.log").read_bytes())
                finally:
                    os.close(master)


class Boundaries(unittest.TestCase):
    def test_repeated_interrupt_keeps_one_question(self):
        with TemporaryDirectory() as tmp:
            log = Output(tmp, io.StringIO())
            self.addCleanup(log.close)
            cmd = Commands(log)
            cmd.begin("Step", "Pending", "Skip")
            master, slave = pty.openpty()
            self.addCleanup(os.close, master)
            with os.fdopen(slave) as terminal, patch("sys.stdin", terminal), cmd.controls():
                for _ in range(2):
                    os.kill(os.getpid(), signal.SIGINT)
                    cmd.poll()
                self.assertEqual(log.screen.getvalue().count("Order status"), 1)
                os.write(master, b"s\n")
                cmd.poll()
                self.assertTrue(cmd.skip)
                cmd.begin("Next", "Unstarted", "Skip")
                self.assertFalse(cmd.skip)

    def test_interrupt_during_close_keeps_delivery(self):
        from .bench import Bench
        original = Output.close
        old = signal.getsignal(signal.SIGINT)
        def close(log, result):
            os.kill(os.getpid(), signal.SIGINT)
            original(log, result)
        with patch.object(Output, "close", close):
            try:
                job = Bench().run(["fictional"])
            except KeyboardInterrupt:
                self.fail("SIGINT escaped during delivery")
        self.assertEqual(job.code, 0)
        self.assertIn('"kind": "delivery"', job.debug[0])
        self.assertIs(signal.getsignal(signal.SIGINT), old)

    def test_end_during_first_unmount_leaves_second_mount(self):
        from dataclasses import replace
        from unittest.mock import Mock
        from disktest import device
        from disktest.model import Mount, Unsafe
        from .bench import Bench
        bench = Bench()
        bench.image = Path("fictional")
        disk = bench.resolve("fictional")
        first, second = (Mount(i, (42, i), Path("/media", str(i)), "station") for i in (2, 3))
        use = replace(bench.use(disk), mounts=(first, second))
        commands = Commands(Mock(operation=0))
        commands.begin("Preparation", "No test data written")
        commands.log.ask.return_value = "e"
        def unmount(argv, **kwargs):
            os.kill(os.getpid(), signal.SIGINT)
            return Mock(code=0, timed_out=False)
        with (patch.object(device, "same_target", return_value=True),
              patch.object(device, "check_writers"),
              patch.object(device, "inspect_use", return_value=use),
              patch.object(commands, "run", side_effect=unmount) as run,
              patch("select.select", return_value=([1], [], [])), commands.controls()):
            with self.assertRaisesRegex(Unsafe, "Preparation ended"):
                device.release_mounts(Mock(device=disk), use, commands)
        self.assertEqual(run.call_count, 1)
        self.assertEqual(run.call_args.args[0][-1], str(first.path))
