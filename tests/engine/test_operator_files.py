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
