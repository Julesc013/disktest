"""W14-03/06 A22–A29. Disconnect a real PTY at each custody boundary."""
from contextlib import contextmanager
import os
from pathlib import Path
import signal
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch


def owner(protocol):
    from tests.engine.test_sat_order import disk
    from tests.engine.test_station_picker import private_station
    from disktest import preferences, workshop
    root = Path.cwd()
    prefs = preferences.Preferences(recording="verbose",debug_directory=str(root/"debug"),
                                    log_directory=str(root/"logs"),report_directory=str(root/"reports"),
                                    long_step="verify")
    provider = disk() if protocol == "sat" else private_station()
    def current():
        (root/"writer.pid").write_text(str(os.getpid()))
        return prefs

    with patch.object(preferences,"current",current), \
            patch.object(workshop,"HOST_RECORDS",root/"host"),provider:
        return workshop.supervised()


@contextmanager
def terminal(folder,slot,protocol):
    from tests.engine import measure_terminals
    with patch.object(measure_terminals,"SCRIPT",Path(__file__).resolve()), \
            patch.dict(os.environ,TERM="xterm-256color"):
        t = measure_terminals.Terminal(folder,slot,args=(protocol,))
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
    sys.exit(owner(sys.argv[1]))
