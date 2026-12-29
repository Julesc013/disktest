"""W14-03/06 A04/A26–A29. Only the operator process opens operator paths."""
from contextlib import contextmanager
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from disktest import preferences
from .test_diagnostics import entries


@contextmanager
def access(folder):
    from disktest.operator_files import operator
    saved = preferences.Preferences(recording="verbose",prefix="Bench / Ω ",
                                    state_directory=str(folder/"should-not-authorise-state"),
                                    log_directory=str(folder/"logs"),report_directory=str(folder/"reports"),
                                    debug_directory=str(folder/"debug"))
    parent = os.getpid()
    def settings():
        if os.getpid() == parent:
            raise AssertionError("privileged owner read preferences")
        return saved
    with patch.object(preferences,"current",settings), operator() as session:
        yield session


class Files(TestCase):
    def test_settings_diagnostic_and_both_human_streams_belong_to_the_operator(self):
        with TemporaryDirectory() as d:
            folder = Path(d)
            with access(folder) as (prefs,trace,files):
                self.assertNotEqual(files.pid,os.getpid())
                self.assertEqual(prefs.prefix,"Bench / Ω ")
                self.assertIsNone(prefs.state_directory)
                self.assertFalse(os.get_inheritable(trace.directory_fd))
                expected = "☑ test  " + "x"*300000
                trace.event("example",text=expected)
                for role in ("log","report"):
                    pin = files.pin(role)
                    try:
                        self.assertFalse(os.get_inheritable(pin))
                        self.assertTrue(os.path.samestat(os.fstat(pin),Path(prefs.directory(role)).stat()))
                        with files.open(role,None,"OEM","Model-A","FICT",trace.identity) as (path,stream):
                            self.assertEqual(stream.write(expected),len(expected))
                            stream.flush()
                        self.assertEqual(Path(path).read_text(),expected)
                        self.assertEqual(Path(path).stat().st_uid,os.getuid())
                        self.assertEqual(Path(path).stat().st_mode & 0o777,0o600)
                    finally:
                        os.close(pin)
                self.assertFalse((folder/"should-not-authorise-state").exists())
                trace.code = 0
            archive, = (folder/"debug").glob("session-*")
            self.assertIn(archive.suffix,(".gz",".zst"))
            rows = entries(archive)
            self.assertEqual([r["event"] for r in rows],["open","example","close"])
            self.assertEqual(rows[1]["text"],expected)
            self.assertEqual(rows[0]["id"],trace.identity)
            self.assertEqual(rows[-1]["code"],0)
            self.assertEqual(archive,trace.path)

    def test_renamed_folder_or_unknown_role_has_no_fallback(self):
        with TemporaryDirectory() as d:
            folder = Path(d)
            with access(folder) as (_,trace,files):
                with self.assertRaises(ValueError):
                    files.pin("state")
                os.close(files.pin("log"))
                (folder/"logs").rename(folder/"old")
                (folder/"logs").mkdir(mode=0o700)
                with self.assertRaises((PermissionError,OSError)):
                    with files.open("log","QO","A","B","C",trace.identity):
                        self.fail("changed output accepted")
                self.assertFalse(list((folder/"logs").iterdir()))
                self.assertFalse(list((folder/"old").iterdir()))

    def test_owner_exception_preserves_diagnostic_and_reaps_child(self):
        with TemporaryDirectory() as d:
            with self.assertRaisesRegex(RuntimeError,"sample error"):
                with access(Path(d)) as (_,trace,files):
                    raise RuntimeError("sample error")
            with self.assertRaises(ChildProcessError):
                os.waitpid(files.pid,os.WNOHANG)
            self.assertEqual(entries(trace.path)[-2]["event"],"exception")

    def test_incomplete_preferences_and_path_only_pins_cannot_reach_picker(self):
        from disktest import operator_files
        send = operator_files._reply
        for case in ("missing","unset","path-only","unmodified"):
            with self.subTest(case=case), TemporaryDirectory() as d:
                def reply(channel, value, fd=None):
                    if isinstance(value,dict) and "debug_directory" in value:
                        if case == "missing":
                            del value["prefix"]
                        elif case == "unset":
                            value["report_directory"] = None
                        elif case == "path-only":
                            pin = os.open(value["debug_directory"],os.O_PATH|os.O_DIRECTORY)
                            try:
                                return send(channel,value,pin)
                            finally:
                                os.close(pin)
                    return send(channel,value,fd)
                with patch.object(operator_files,"_reply",reply):
                    if case == "unmodified":
                        with access(Path(d)) as (prefs,trace,files):
                            self.assertEqual(prefs.prefix,"Bench / Ω ")
                    else:
                        with self.assertRaises((PermissionError,ValueError)):
                            with access(Path(d)):
                                self.fail("incomplete response entered the picker")

    def test_diagnostic_encoding_loss_does_not_abort_or_claim_complete_recording(self):
        with TemporaryDirectory() as d:
            with access(Path(d)) as (_,trace,files):
                trace.event("unavailable",value=object())
                self.assertTrue(trace.failed)
                trace.event("still-running")
                os.close(files.pin("log"))
            final = entries(trace.path)[-1]
            self.assertEqual((final["event"],final["dropped"]),("close",2))

    def test_stalled_operator_cannot_hold_an_order_or_reply_to_the_next_request(self):
        import time
        from disktest import operator_files as files
        reply = files._reply
        serve = files._serve
        for phase in ("intake","reader","ack","finish","close","normal"):
            def delayed(channel,value,fd=None):
                hello = isinstance(value,dict) and "debug_directory" in value
                if ((phase=="ack" and type(value) is int and value==2) or
                        (phase=="intake" and hello)):
                    time.sleep(2)
                if isinstance(value,str) and phase in ("close","finish"):
                    # Slow acknowledgement and slow exit are separate faults.
                    time.sleep(0.4 if phase=="close" else 4)
                reply(channel,value,fd)
                if phase=="reader" and hello:
                    time.sleep(2)
            def slow(*args):
                serve(*args)
                if phase=="close":
                    time.sleep(4)

            # Only shorten the request limit when testing a missing reply.
            # In "close", the production exit deadline must reap the child
            # after a valid, slow acknowledgement without losing the path.
            timeout = files._TIMEOUT if phase in ("normal","close") else 0.25
            with self.subTest(phase=phase),TemporaryDirectory() as folder, \
                    patch.object(files,"_TIMEOUT",timeout), \
                    patch.object(files,"_reply",delayed),patch.object(files,"_serve",slow):
                start = time.monotonic()
                if phase=="intake":
                    with self.assertRaises(TimeoutError),access(Path(folder)):
                        self.fail("unconfirmed settings reached intake")
                else:
                    with access(Path(folder)) as (_,trace,channel):
                        trace.event("status",text="x"*300000)
                        stalled = phase in ("ack","reader")
                        self.assertEqual(trace.failed,stalled)
                        if stalled:
                            with self.assertRaises(OSError):
                                channel.pin("log")
                        else:
                            os.close(channel.pin("log"))
                    with self.assertRaises(ChildProcessError):
                        os.waitpid(channel.pid,os.WNOHANG)
                    if stalled or phase=="finish":
                        self.assertTrue(trace.failed)
                        self.assertIsNone(trace.path)
                    else:
                        self.assertIsNotNone(trace.path, "confirmed finish must retain the diagnostic path")
                        self.assertEqual(entries(trace.path)[-1]["event"],"close")
                self.assertLess(time.monotonic()-start,3.0 if phase=="close" else 1.65)

    def test_only_the_owner_decides_how_to_close_after_terminal_signals(self):
        import signal
        for sig in (signal.SIGINT,signal.SIGHUP,signal.SIGTERM,signal.SIGKILL):
            with self.subTest(sig=sig), TemporaryDirectory() as d:
                with access(Path(d)) as (_,trace,files):
                    os.kill(files.pid,sig)
                    if sig == signal.SIGKILL:
                        os.waitid(os.P_PID,files.pid,os.WEXITED|os.WNOWAIT)
                    trace.event("after")
                    trace.code = 3
                if sig == signal.SIGKILL:
                    self.assertTrue(trace.failed)
                    raw, = Path(d,"debug").glob("session-*.jsonl")
                    with access(Path(d)):
                        pass
                    archive, = raw.parent.glob(raw.name+".*")
                    self.assertEqual(entries(archive)[-1]["event"],"interrupted")
                else:
                    self.assertEqual([row["event"] for row in entries(trace.path)],["open","after","close"])
                    self.assertEqual(entries(trace.path)[-1]["code"],3)

    def test_changed_file_must_not_receive_credit_for_the_intended_report(self):
        from disktest.operator_io import activity_file
        for separate in (False,True):
            for case in ("intact","rename","move","truncate","edit","late-edit","link"):
                with self.subTest(separate=separate,case=case), TemporaryDirectory() as d:
                    folder = Path(d)
                    with access(folder) as (_,trace,files):
                        os.close(files.pin("report"))
                        parts = ("QO","A","M","S",trace.identity)
                        target = (files.open("report",*parts) if separate else
                                  activity_file(folder/"reports",*parts,report=True))
                        try:
                            with target as (path,stream):
                                stream.write("first")
                                stream.flush()
                                if case == "rename":
                                    path.rename(folder/"stale")
                                if case == "move":
                                    path.parent.rename(folder/"old")
                                    path.parent.mkdir(mode=0o700)
                                if case == "truncate":
                                    path.write_text("bad")
                                if case == "edit":
                                    path.write_text("other")
                                if case == "link":
                                    os.link(path,folder/"linked")
                                stream.write("second")
                                stream.flush()
                                if case == "late-edit":
                                    path.write_text("x"*11)
                        except OSError:
                            if case == "intact":
                                raise
                        else:
                            self.assertEqual(case,"intact")
                            self.assertEqual(path.read_bytes(),b"firstsecond")

    def test_changed_diagnostic_location_never_returns_someone_elses_path(self):
        for case in ("intact","folder","file"):
            with self.subTest(case=case), TemporaryDirectory() as d:
                root = Path(d)
                with access(root) as (_,trace,files):
                    trace.event("start")
                    raw, = (root/"debug").glob("session-*.jsonl")
                    if case == "folder":
                        raw.parent.rename(root/"elsewhere")
                        raw.parent.mkdir(mode=0o700)
                    elif case == "file":
                        raw.rename(root/"moved")
                    if case != "intact":
                        raw.write_bytes(b"unrelated")
                        raw.chmod(0o600)
                if case == "intact":
                    self.assertFalse(trace.failed)
                    self.assertTrue(trace.path.is_file())
                else:
                    self.assertTrue(trace.failed)
                    self.assertIsNone(trace.path)
                    self.assertEqual(raw.read_bytes(),b"unrelated")
