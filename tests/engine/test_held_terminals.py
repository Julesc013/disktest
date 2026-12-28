"""W14-03/06 A22–A29. Disconnect a real PTY at each custody boundary."""
from contextlib import contextmanager
import os
from pathlib import Path
import signal
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch


def owner(protocol,long_step):
    from tests.engine.test_sat_order import disk
    from tests.engine.test_station_picker import private_station
    from disktest import preferences, report, workshop
    root = Path.cwd()
    prefs = preferences.Preferences(recording="verbose",debug_directory=str(root/"debug"),
                                    log_directory=str(root/"logs"),report_directory=str(root/"reports"),
                                    long_step=long_step)
    provider = disk() if protocol.startswith("sat") else private_station()
    if protocol == "sat-screen":
        # Stop after verified projection and before copying to the terminal.
        # No sleep or race against the operator's keystroke.
        import select
        project = report._project
        def observe(*args,**kwargs):
            project(*args,**kwargs)
            report._project = project
            # One syscall. A separate newline can itself fail after the
            # parent sees the marker and hangs up, before delivery begins.
            marker = b"Projection prepared"
            assert os.write(sys.stdout.fileno(),marker) == len(marker)
            poller = select.poll()
            poller.register(sys.stdout.fileno(),select.POLLHUP)
            assert poller.poll(10000)
        report._project = observe

    def current():
        (root/"writer.pid").write_text(str(os.getpid()))
        return prefs

    with patch.object(preferences,"current",current), \
            patch.object(workshop,"HOST_RECORDS",root/"host"),provider:
        return workshop.supervised()


@contextmanager
def terminal(folder,slot,protocol,*,long_step="verify"):
    from tests.engine import measure_terminals
    with patch.object(measure_terminals,"SCRIPT",Path(__file__).resolve()), \
            patch.dict(os.environ,TERM="xterm-256color"):
        t = measure_terminals.Terminal(folder,slot,args=(protocol,long_step))
    try:
        t.resize((80,100,120,60,160)[slot%5])
        yield t
    finally:
        t.close()


def prepare(t):
    for prompt,answer in ((b"Select drive",b"1"),(b"Quality Order",t.order.encode()),(b"Brand on order",b"")):
        t.expect(prompt)
        t.send(answer+b"\n")
    t.expect(b"Start or change")
    t.expect(b"Exit")
    t.send(b"c\n")
    t.expect(b"Apply")
    t.send(b"\x1b[B"*4+b"\x1b[C\x1b[B\n")
    t.expect(b"Start or change")
    t.expect(b"Exit")


def verify(folder,expected):
    from disktest.operator_io import verify_saved_report
    from tests.engine.test_diagnostics import entries
    job, = (folder/"host").iterdir()
    report, = (folder/"reports").glob("*.report.txt")
    with report.open("rb") as stream:
        verify_saved_report(job,stream)
    rows = report.read_text().splitlines()
    assert sum(row.startswith("Approved  ") for row in rows) == 1
    assert any(row.startswith("Result  ") and ("PASS" in row)==(expected==0) for row in rows)
    trace, = (folder/"debug").glob("session-*")
    events = entries(trace)
    assert events[0]["id"] == job.name
    assert [r["event"] for r in events].count("saved-report") == 1
    assert events[-1]["event"] == "close" and events[-1]["code"] == expected and not events[-1]["dropped"]
    return job.name


class TerminalLoss(TestCase):
    def test_lost_report_screen_still_exports_the_separate_checked_file(self):
        with TemporaryDirectory() as d, terminal(d,0,"sat-screen") as t:
            prepare(t)
            t.send(b"yes\n")
            t.expect(b"Review action")
            t.expect(b"Exit")
            t.send(b"report\n")
            t.expect(b"Projection prepared")
            os.close(t.fd)
            t.fd = None
            t.wait_for_exit(0)
            verify(Path(d),0)

    def test_flow_stopped_screen_is_bounded_without_changing_the_calling_terminal(self):
        from contextlib import redirect_stdout
        import termios
        import threading
        from time import monotonic
        from disktest.terminal import say, terminal_output, write_message

        for method in ("message","foreground"):
            for paused in (False,True):
                with self.subTest(method=method,paused=paused):
                    master,slave = os.openpty()
                    restart = threading.Timer(1.8,termios.tcflow,args=(slave,termios.TCOON))
                    try:
                        with os.fdopen(slave,"w",closefd=False) as stream:
                            if paused:
                                termios.tcflow(slave,termios.TCOOFF)
                                restart.start()
                            start = monotonic()
                            if method=="message":
                                self.assertEqual(write_message(stream,"Visible\n"),not paused)
                            else:
                                with redirect_stdout(stream), terminal_output():
                                    self.assertTrue(sys.stdout.isatty())
                                    if paused:
                                        with self.assertRaises(OSError):
                                            say("Visible")
                                    else:
                                        say("Visible")
                            self.assertLess(monotonic()-start,1.45)
                            self.assertTrue(os.get_blocking(slave))
                            self.assertFalse(stream.closed)
                            if not paused:
                                import select
                                self.assertTrue(select.select([master],[],[],1)[0])
                                self.assertIn(b"Visible",os.read(master,512))
                    finally:
                        if paused:
                            restart.cancel()
                            restart.join()
                            termios.tcflow(slave,termios.TCOON)
                        os.close(master)
                        os.close(slave)

    def test_only_destination_errors_mean_screen_loss(self):
        from disktest import report
        from io import StringIO
        class Failed(StringIO):
            def write(self, block):
                raise OSError("terminal disconnected")

        for source in (True, False):
            with self.subTest(source=source), TemporaryDirectory() as d:
                def project(*args):
                    if source:
                        raise OSError("journal read")
                    args[2].write("checked")
                with patch.object(report,"_project",project), self.assertRaises(OSError) as raised:
                    report.export_prefix(d,None,Failed())
                self.assertEqual(isinstance(raised.exception,report.DestinationError),not source)

    def test_lost_terminal_settles_once_without_new_consent_or_exit_120(self):
        for stage in ("exit","review","terminate","pause","approval"):
            with self.subTest(stage=stage), TemporaryDirectory() as d, \
                    terminal(d,1,"sat" if stage in ("review","pause") else "sas") as t:
                prepare(t)
                t.send(b"yes\n")
                t.expect(b"Approved")
                if stage == "pause":
                    t.send(b"\x03")
                    t.expect(b"Resume")
                elif stage != "approval":
                    t.expect(b"Review action")
                if stage == "exit":
                    t.send(b"exit\n")
                elif stage == "terminate":
                    self.assertEqual(os.getpgid(t.pid),t.pid)
                    self.assertNotEqual(os.getpgrp(),t.pid)
                    os.killpg(t.pid,signal.SIGTERM)
                else:
                    os.close(t.fd)
                    t.fd = None
                expected = 3 if stage in ("approval","pause") else 0
                t.wait_for_exit(expected)
                verify(Path(d),expected)


if __name__ == "__main__":
    sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
    sys.exit(owner(*sys.argv[1:]))
