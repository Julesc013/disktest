"""A24–A27. Exercise the actual offline operator entry from an unrelated cwd."""
from pathlib import Path
import os
import pty
import select
import signal
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from unittest import TestCase

SCRIPT = (Path(__file__).resolve().parents[2]/"run.py")


class Rehearsal(TestCase):
    def test_scripted_workload_keeps_a_fictional_scope(self):
        with TemporaryDirectory() as cwd:
            for method in ("auto", "read", "write", "smart", "verify"):
                run = subprocess.run([sys.executable, "-IB", str(SCRIPT), "--scripted", method],
                                     cwd=cwd, capture_output=True, text=True, timeout=12)
                self.assertEqual(run.returncode, 0, run.stderr)
                self.assertIn("OFFLINE", run.stdout)
                self.assertLess(run.stdout.index("Long step"), run.stdout.index("Approved"))
                self.assertEqual(run.stdout.count("Result                PASS"), 1)
                self.assertNotIn("\x1b", run.stdout)
            self.assertEqual(list(Path(cwd).iterdir()), [])
            refused = subprocess.run([sys.executable, "-IB", str(SCRIPT), "--scripted", "/dev/not-a-target"],
                                     cwd=cwd, capture_output=True, text=True, timeout=12)
            self.assertNotEqual(refused.returncode, 0)
            self.assertNotIn("Approved", refused.stdout)

    def test_foreground_edit_and_interrupt(self):
        pid, master = pty.fork()
        if not pid:
            os.execv(sys.executable, [sys.executable, "-IB", str(SCRIPT), "--demo"])
        data = bytearray()
        def wait_for(text):
            until = time.monotonic()+8
            while text not in data:
                if not select.select([master], [], [], max(0, until-time.monotonic()))[0]:
                    self.fail((text, data[-300:]))
                try:
                    part = os.read(master, 4096)
                except OSError:
                    part = b""
                if not part:
                    self.fail((text, data[-300:]))
                data.extend(part)
            del data[:data.index(text)+len(text)]
        try:
            for prompt, answer in ((b"Select", b"1\n"), (b"Quality Order", b"\x7f\x7fqo000007\n"),
                                   (b"Brand on order", b"Dell\n"),
                                   (b"Start or change", b"c\n"), (b"Apply", b"verify\napply\n"), (b"Start or change", b"yes\n"),
                                   (b"Approved", b"\x03"), (b"Resume", b"resume\n"),
                                   (b"Review action", b"exit\n")):
                if prompt == b"Review action":
                    wait_for(b"Result")
                    wait_for(b"PASS")
                wait_for(prompt)
                os.write(master, answer)
            wait_for(b"Rehearsal closed")
            self.assertEqual(os.waitpid(pid, 0)[1], 0)
            pid = None
        finally:
            if pid:
                try:
                    os.kill(pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                os.waitpid(pid, 0)
            os.close(master)

    def test_absent_stdout_preserves_independent_saved_report(self):
        from hashlib import sha256
        if os.geteuid() == 0:
            self.skipTest("isolated user home required")
        for stream, warning in ((False, True), (True, True), (True, False)):
            with self.subTest(report=stream, stderr=warning), TemporaryDirectory() as home:
                cmd = 'exec "$@" 1>&-' + ('' if warning else ' 2>&-')
                args = ["/bin/sh", "-c", cmd, "disktest", sys.executable, "-IBS", str(SCRIPT),
                        "--display", "none", "--record", "none", "--save-report", "--scripted", "verify"]
                result = subprocess.run(args+(["--report"] if stream else []), capture_output=True,
                                        env=dict(os.environ, HOME=home, XDG_STATE_HOME=home+"/state",
                                                 XDG_CONFIG_HOME=home+"/config", TMPDIR=home), timeout=12)
                self.assertEqual(result.returncode, 3 if stream else 0, result.stderr)
                self.assertEqual(b"Report incomplete" in result.stderr, stream and warning)
                path, = Path(home).glob("*.report.txt")
                body, _, digest = path.read_bytes().rpartition(b"Report SHA-256  ")
                self.assertEqual(digest.strip(), sha256(body).hexdigest().encode())
                self.assertIn(b"Result  PASS", body)

    def test_missing_standard_descriptors_cannot_displace_supervised_files(self):
        if os.geteuid() == 0:
            self.skipTest("isolated user home required")
        for mask in range(8):
            redirects = " ".join(cmd for i, cmd in enumerate(("0<&-", "1>&-", "2>&-")) if mask & (1 << i))
            with self.subTest(closed=redirects), TemporaryDirectory() as home:
                args = ["/bin/sh", "-c", 'exec "$@" '+redirects, "disktest", sys.executable, "-IBS",
                        str(SCRIPT), "--record", "none", "--save-report", "--scripted", "verify"]
                result = subprocess.run(args, capture_output=True, timeout=12,
                                        env=dict(os.environ, HOME=home, XDG_STATE_HOME=home+"/state",
                                                 XDG_CONFIG_HOME=home+"/config", TMPDIR=home))
                self.assertEqual(result.returncode, 0, result.stderr)
                path, = Path(home).glob("*.report.txt")
                self.assertIn(b"Result  PASS", path.read_bytes())

    def test_scripted_session_survives_a_real_closed_pipe(self):
        read, write = os.pipe()
        os.close(read)
        try:
            result = subprocess.run([sys.executable, "-IB", str(SCRIPT), "--scripted", "verify"],
                                    stdout=write, stderr=subprocess.PIPE, timeout=10)
        finally:
            os.close(write)
        self.assertEqual((result.returncode, result.stderr), (0, b""))

    def test_inherited_pipe_keeps_the_full_utf8_report_and_original_flags(self):
        program = """
import os, sys
sys.path.insert(0,sys.argv[1])
from disktest.terminal import ScriptedOutput
os.fchmod(1,0o400)
output = ScriptedOutput(sys.stdout)
output.encoding = "utf-8"
try:
    assert os.get_blocking(1)
    output.write("A"*4095 + chr(937)*16385 + " end")
    assert not output.lost
finally:
    output.close()
assert os.get_blocking(1)
os.write(1, b" retained")
"""
        result = subprocess.run([sys.executable, "-IBS", "-c", program, SCRIPT.parent/"source"],
                                capture_output=True, timeout=6)
        self.assertEqual((result.returncode, result.stderr), (0,b""))
        self.assertEqual(result.stdout, ("A"*4095 + "\u03a9"*16385 + " end retained").encode())

    def test_a_live_reader_that_stops_draining_never_holds_the_session(self):
        for report in (False, True):
            with self.subTest(report=report), TemporaryDirectory() as folder:
                read, write = os.pipe()
                try:
                    os.set_blocking(write, False)
                    try:
                        while True:
                            os.write(write, bytes(4096))
                    except BlockingIOError:
                        pass
                    os.set_blocking(write, True)
                    args = [sys.executable, "-IB", str(SCRIPT), "--scripted", "verify"]
                    if report:
                        args.append("--report")
                    result = subprocess.run(args, stdout=write, stderr=subprocess.PIPE, timeout=4,
                                            env=dict(os.environ, TMPDIR=folder))
                    self.assertEqual(os.get_blocking(write), True)
                    self.assertEqual(result.returncode, 3 if report else 0)
                    self.assertIn(b"incomplete" if report else b"degraded", result.stderr.lower())
                    self.assertNotIn(b"FAIL", result.stderr)
                finally:
                    os.close(read)
                    os.close(write)
