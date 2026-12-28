"""A24/A28. Close, discard all session authority and verify in a new interpreter."""
from hashlib import sha256
from pathlib import Path
from stat import S_IMODE
from subprocess import run
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase

from disktest.evidence import EVIDENCE_NAME

CLI = [sys.executable, "-IB", str(Path(__file__).resolve().parents[2]/"run.py")]


def replay(root, folder, body, *extra):
    return run(CLI+["--verify-report", str(folder), *extra], input=body, capture_output=True,
               cwd=root, timeout=10)


class Retention(TestCase):
    def test_verification_without_standard_input_reports_an_input_error(self):
        with TemporaryDirectory() as root:
            for option in ("--verify-report", "--verify-diagnostic", "--verify-incomplete"):
                with self.subTest(option=option):
                    p = run(["/bin/sh", "-c", 'exec "$@" 0<&-', "trial", *CLI, option, root],
                            cwd=root, capture_output=True, timeout=12)
                    self.assertEqual(p.returncode, 3)
                    self.assertIn(b"stdin", p.stderr)
                    self.assertNotIn(b"Traceback", p.stderr)
                    self.assertFalse(p.stdout)

    def test_replay_is_independent_read_only_and_cannot_reapprove(self):
        with TemporaryDirectory() as root:
            folder = Path(root, "record")
            start = CLI+["--fixture", "hpe-ssd", "--scripted", "read", "--report", "--keep-evidence", str(folder)]
            trial = run(start, cwd=root, capture_output=True, timeout=12)
            self.assertEqual(trial.returncode, 0, trial.stderr)
            self.assertEqual(S_IMODE(folder.stat().st_mode), 0o700)
            log = folder/EVIDENCE_NAME
            self.assertEqual(list(folder.iterdir()), [log])
            self.assertEqual(S_IMODE(log.stat().st_mode), 0o600)
            original = log.read_bytes()
            self.assertNotIn(b"Result  PASS", original)
            confirmed = replay(root, folder, trial.stdout)
            self.assertEqual(confirmed.returncode, 0, confirmed.stderr)
            self.assertIn(b"matches", confirmed.stdout)
            self.assertFalse(confirmed.stderr)
            self.assertNotIn(b"Approved", confirmed.stdout)
            self.assertNotEqual(run(start, cwd=root, capture_output=True, timeout=5).returncode, 0)
            self.assertNotEqual(replay(root, folder, trial.stdout, "--scripted", "read").returncode, 0)
            self.assertEqual(log.read_bytes(), original)
            self.assertEqual(list(folder.iterdir()), [log])
            body = trial.stdout.rsplit(b"Report SHA-256  ", 1)[0].replace(b"Result  PASS", b"Result  FAIL")
            changed = body+b"Report SHA-256  "+sha256(body).hexdigest().encode()+b"\n"
            for report in (changed, trial.stdout[:-5], trial.stdout+b"appended", b"x"*1024):
                self.assertNotEqual(replay(root, folder, report).returncode, 0)
            for damaged in (original[:-1], original+b"extra", original[:20]+bytes([original[20]^1])+original[21:]):
                log.write_bytes(damaged)
                refused = replay(root, folder, trial.stdout)
                self.assertNotEqual(refused.returncode, 0)
                self.assertNotIn(b"matches", refused.stdout)
                self.assertEqual(log.read_bytes(), damaged)

    def test_retention_never_reuses_an_existing_or_linked_destination(self):
        with TemporaryDirectory() as root:
            alias = Path(root, "alias")
            alias.symlink_to(root)
            for folder in (root, alias):
                bad = run(CLI+["--scripted", "write", "--report", "--keep-evidence", str(folder)],
                          cwd=root, capture_output=True, timeout=5)
                self.assertNotEqual(bad.returncode, 0)
                self.assertNotIn(b"Approved", bad.stdout)
            self.assertEqual(list(Path(root).iterdir()), [alias])

    def test_archive_verification_does_not_require_a_writable_directory(self):
        from io import BytesIO, StringIO
        from unittest.mock import patch
        from contextlib import redirect_stdout
        from disktest.simulation.rehearse import exercise
        from disktest.operator_io import verify_saved_report
        with TemporaryDirectory() as root, redirect_stdout(StringIO()):
            folder = Path(root, "evidence")
            out = StringIO()
            self.assertEqual(exercise("read", out, fixture="hpe-ssd", keep=folder), 0)
            with patch("tempfile.TemporaryFile", side_effect=OSError("read-only")):
                verify_saved_report(folder, BytesIO(out.getvalue().encode()))
            (folder/(EVIDENCE_NAME+".0001")).touch(mode=0o600)
            with self.assertRaises(ValueError):
                verify_saved_report(folder, BytesIO(out.getvalue().encode()))

    def test_preapproval_refusal_does_not_create_an_empty_archive(self):
        with TemporaryDirectory() as root:
            folder = Path(root, "unused")
            bad = run(CLI+["--fixture", "hpe-ssd", "--scripted", "verify", "--report",
                           "--keep-evidence", str(folder)], cwd=root, capture_output=True, timeout=6)
            self.assertEqual(bad.returncode, 4)
            self.assertFalse(folder.exists())

    def test_refused_direct_orders_do_not_reserve_or_leave_records(self):
        with TemporaryDirectory() as root:
            args = CLI+["--fixture", "sas-direct-ssd", "--report", "--keep-native",
                        "--keep-evidence"]
            for option in (["write"], ["verify"], ["smart"], ["auto", "--short-test"]):
                with self.subTest(option=option):
                    folder = Path(root, option[0])
                    denied = run(args+[str(folder), "--scripted"]+option, cwd=root, capture_output=True, timeout=10)
                    self.assertFalse(folder.exists(), (option, denied.stderr))
                    self.assertEqual(denied.returncode, 4)
                    self.assertIn(b"STOP", denied.stdout)
                    self.assertNotIn(b"Approved", denied.stdout)
            folder = Path(root, "read")
            accepted = run(args+[str(folder), "--scripted", "read"], cwd=root, capture_output=True, timeout=25)
            self.assertEqual(accepted.returncode, 0, accepted.stderr)
            self.assertEqual(replay(root, folder, accepted.stdout).returncode, 0)

    def test_unconfirmed_direct_write_is_exportable_and_never_reissued(self):
        import os
        from contextlib import redirect_stdout
        from io import BytesIO, StringIO
        from unittest.mock import patch
        from disktest.simulation import direct_fixture, rehearse
        from disktest.operator_io import verify_saved_report

        original = os.pwritev
        for target, fault in (("write","ack"), ("write","lost"), ("pattern","short"),
                              ("zero","error"), ("pattern","clean")):
            with self.subTest(target=target, fault=fault), TemporaryDirectory() as tmp:
                external = direct_fixture.SolidDiagnostic()
                calls = []
                folder = Path(tmp, "record")
                out, screen = StringIO(), StringIO()

                def write(fd, buffers, offset):
                    method = external.read_session().active.action.method
                    calls.append((method, offset))
                    if method == target and fault == "error":
                        raise OSError("submission outcome unknown")
                    if method == target and fault == "short":
                        return original(fd, [memoryview(buffers[0])[:4096]], offset)
                    n = original(fd, buffers, offset)
                    if method == target and fault == "ack":
                        raise OSError("acknowledgement lost")
                    if method == target and fault == "lost":
                        external.live = False
                    return n

                with patch.object(direct_fixture, "SolidDiagnostic", return_value=external), \
                        patch.object(os, "pwritev", side_effect=write), redirect_stdout(screen):
                    result = rehearse.exercise("write" if target == "zero" else "verify", out,
                                               fixture="sas-direct-ssd-extended", keep=folder, keep_native=True)
                failed = fault != "clean"
                data = out.getvalue().encode()
                self.assertEqual(result, 3 if failed else 0)
                verify_saved_report(folder, BytesIO(data), incomplete=failed)
                with self.assertRaises(ValueError):
                    verify_saved_report(folder, BytesIO(data), incomplete=not failed)
                if failed:
                    span = "%s  bytes [0, %d)" % (target, 4096 if target == "write" else 262144)
                    self.assertEqual(calls, [("write", 0)]+([(target, 0)] if target != "write" else []))
                    self.assertIn("Outstanding effect", out.getvalue())
                    self.assertIn(span, out.getvalue())
                    self.assertIn(span, screen.getvalue())
                    self.assertNotIn("Firmware activity", screen.getvalue())
                    self.assertIn("Result  No grade", out.getvalue())
                else:
                    self.assertIn("Result  PASS", out.getvalue())
