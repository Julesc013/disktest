"""A24–A28. Test the same CLI from outside the source directory."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from stat import S_IMODE
from subprocess import run
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase

from .test_rehearsal import SCRIPT


def invoke(root, *arguments, data=b""):
    return run([sys.executable, "-IB", str(SCRIPT), *arguments], input=data, cwd=root, timeout=20,
               capture_output=True)


class Entry(TestCase):
    def test_guided_approval_is_never_read_from_a_pipe(self):
        with TemporaryDirectory() as root:
            for data in (b"1\n000007\nHPE\nnone\nverify\nstart\nexit\n",
                         b"1\n000007\nHPE\nnone\nstart\nskip write\nretry write\napprove\nexit\n"):
                r = invoke(root, data=data)
                self.assertEqual(r.returncode, 2)
                self.assertIn(b"terminal", r.stderr)
                self.assertNotIn(b"Approved", r.stdout)
                self.assertFalse(list(Path(root).iterdir()))
            self.assertEqual(invoke(root, "--scripted", "read").returncode, 0)

    def test_preview_distinguishes_the_order_and_layout_and_explains_auto(self):
        for drive, method, words in (("hdd", "auto", b"Auto / Write"),
                                     ("hpe-ssd", "auto", b"Auto / Read"),
                                     ("hdd", "smart", b"Extended SMART"),
                                     ("hdd", "verify", b"Verify")):
            with self.subTest(fixture=drive, method=method), TemporaryDirectory() as root:
                r = invoke(root, "--scripted", method, "--fixture", drive)
                self.assertEqual(r.returncode, 0, r.stderr)
                before = r.stdout.split(b"Approved  revision 1")[0]
                self.assertIn(words, before)
                self.assertIn(b"Check final layout", before)
                self.assertIn(b"Check final layout    blank", r.stdout)
                self.assertNotIn(b"verify  blank", r.stdout)

    def test_simultaneous_verbose_recordings_keep_individual_sessions_and_separate_reports(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            def start(i):
                return invoke(root, "--scripted", "read", "--display", "none", "--record", "verbose",
                              "--log-directory", tmp, "--keep-evidence", "case%d" % i, "--report")
            with ThreadPoolExecutor(max_workers=4) as pool:
                runs = list(pool.map(start, range(4)))
            for i, out in enumerate(runs):
                self.assertEqual(out.returncode, 0, out.stderr)
                self.assertFalse(out.stderr)
                self.assertTrue(out.stdout.startswith(b"DiskTest 0.9 RC14   OFFLINE"))
                check = invoke(root, "--verify-report", "case%d" % i, data=out.stdout)
                self.assertEqual(check.returncode, 0, check.stderr)
            files = list(root.glob("QO000007_HPE_Fixture_EXAMPLE*.log.txt"))
            self.assertEqual(len(files), 4)
            for file in files:
                self.assertEqual(S_IMODE(file.stat().st_mode), 0o600)
                data = file.read_bytes()
                self.assertEqual(data.count(b"Approved  revision 1"), 1)
                self.assertIn(b"Approval SHA-256", data)
                self.assertIn(b"Result                PASS", data)
                self.assertNotIn(b"\x1b", data)
                self.assertEqual(sum(out.stdout.split(b"Session  ")[1][:32] in data for out in runs), 1)

    def test_no_silent_drop_or_hidden_consent(self):
        with TemporaryDirectory() as tmp:
            for args in (("--log-directory", tmp),
                         ("--log-directory", tmp, "--record", "none")):
                self.assertEqual(invoke(tmp, "--scripted", "write", *args).returncode, 2)
                self.assertFalse(list(Path(tmp).iterdir()))
            r = invoke(tmp, "--scripted", "read", "--record", "normal",
                       "--log-directory", tmp, "--display", "none")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(r.stdout, b"")
            self.assertEqual(len(list(Path(tmp).glob("*.log.txt"))), 1)

    def test_direct_profile_uses_the_visible_order_recording_and_report_path(self):
        import json
        with TemporaryDirectory() as tmp:
            logs, records = Path(tmp,"logs"), Path(tmp,"records")
            logs.mkdir(mode=0o700)
            result = invoke(tmp,"--fixture","sas-direct","--scripted","smart","--short-test",
                            "--tail-sample","--record","verbose","--log-directory",str(logs),
                            "--report","--keep-native","--keep-evidence",str(records))
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertIn(b"Result  PASS",result.stdout)
            rows = [json.loads(line) for line in (records/"sas.jsonl").read_text().splitlines()]
            self.assertTrue(all(row["schema"] == 3 for row in rows))
            self.assertEqual([r["replies"][0][0] for r in rows if r["phase"]=="accepted"],
                             ["1d2000000000","1d4000000000"])
            self.assertEqual(rows[-1]["method"],"post")
            self.assertEqual([r[0] for r in rows[-1]["replies"]].count("4d005000000000100000"),1)
            saved, = logs.iterdir()
            body = saved.read_bytes()
            self.assertIn(b"Approved  revision 1",body)
            self.assertIn(b"PASS",body)
            self.assertNotIn(b"1d2000000000",body+result.stdout)
            check = invoke(tmp,"--verify-report",str(records),data=result.stdout)
            self.assertEqual(check.returncode,0,check.stderr)
            self.assertNotEqual(invoke(tmp,"--verify-incomplete",str(records),data=result.stdout).returncode,0)
            unseen = invoke(tmp,"--fixture","sas-direct","--scripted","write","--keep-evidence",
                            str(Path(tmp,"unexpected")),"--report")
            self.assertEqual(unseen.returncode,2)
            self.assertFalse(Path(tmp,"unexpected").exists())
            self.assertEqual(invoke(tmp,"--fixture","sas-direct","--scripted","write","/dev/fiction").returncode,2)

    def test_direct_ssd_reaches_final_health_and_logs_only_approved_writes(self):
        import json
        with TemporaryDirectory() as tmp:
            evidence = Path(tmp)/"ssd"
            args = ("--fixture", "sas-direct-ssd", "--scripted")
            result = invoke(tmp, *args, "auto", "--tail-sample", "--report",
                            "--keep-evidence", str(evidence), "--keep-native")
            self.assertEqual(result.returncode, 0, result.stderr)
            report = result.stdout
            self.assertIn(b"Written principal  0 bytes", report)
            reads = [line for line in report.splitlines() if line.startswith(b"read [")]
            self.assertEqual(reads, [b"read [0, 64)  ok", b"read [64, 128)  ok"])
            self.assertIn(b"Charged samples  8192 bytes  Charged retries  0 bytes", report)
            self.assertIn(b"Result  PASS", report)
            rows = [json.loads(line) for line in (evidence/"sas.jsonl").read_bytes().splitlines()]
            self.assertEqual([row["method"] for row in rows], ["intake", "baseline", "wear", "post"])
            for row in rows:
                self.assertEqual(row["ticket"], row["spare"]["ticket"])
                self.assertEqual(row["session"], row["spare"]["session"])
                self.assertEqual(row["spare"]["percentage"], 91)
            self.assertEqual(invoke(tmp, "--verify-report", str(evidence), data=report).returncode, 0)
            for mode in ("smart", "write", "verify"):
                denied = invoke(tmp, *args, mode, "--report")
                self.assertNotEqual(denied.returncode, 0)
                self.assertNotIn(b"Approved", denied.stdout)
            new = Path(tmp)/"without-native"
            denied = invoke(tmp, *args, "read", "--report", "--keep-evidence", str(new))
            self.assertEqual(denied.returncode, 2)
            self.assertFalse(new.exists())

    def test_private_report_separates_successful_reads_from_write_and_readback_bytes(self):
        from hashlib import sha256
        for mode, writes, reads, readback in (("read", 0, 16384, 0), ("verify", 16384, 0, 16384)):
            with self.subTest(mode=mode), TemporaryDirectory() as tmp:
                result = invoke(tmp, "--scripted", mode, "--report", "--keep-evidence", "history")
                self.assertEqual(result.returncode, 0, result.stderr)
                output = result.stdout
                write_line = b"Written principal  %d bytes  Initial writes  %d bytes\n" % (writes, writes)
                read_line = b"Successful reads  %d bytes  Successful readback  %d bytes\n" % (reads, readback)
                self.assertIn(write_line + read_line, output)
                self.assertEqual(invoke(tmp, "--verify-report", "history", data=output).returncode, 0)

                def signed(body):
                    return body + b"Report SHA-256  " + sha256(body).hexdigest().encode() + b"\n"

                body = output.rsplit(b"Report SHA-256  ", 1)[0]
                changed = body.replace(b"Successful reads  ", b"Successful reads  1")
                self.assertEqual(invoke(tmp, "--verify-report", "history", data=signed(changed)).returncode, 3)
                legacy = body.replace(b"Private session report v2\n", b"Private session report\n")
                legacy = legacy.replace(b"Initial writes  ", b"Initial sweep  ").replace(read_line, b"")
                self.assertEqual(invoke(tmp, "--verify-report", "history", data=signed(legacy)).returncode, 0)
                changed = legacy.replace(b"Initial sweep  ", b"Initial sweep  1")
                self.assertEqual(invoke(tmp, "--verify-report", "history", data=signed(changed)).returncode, 3)


class GuidedApproval(TestCase):
    def test_unseen_initial_or_revised_preview_cannot_authorise_a_start(self):
        from contextlib import redirect_stdout
        from io import StringIO
        from unittest.mock import patch
        from disktest import workflow
        from disktest.simulation import rehearse

        class Screen(StringIO):
            failed = False

            def write(self, text):
                if not self.failed and missing in text:
                    self.failed = True
                    raise OSError("temporary output loss")
                return super().write(text)

        for missing, approve in (("Long step             Auto", False), ("Long step             Verify", False),
                                 ("Baseline health       OK", True), ("no such output", True)):
            with self.subTest(missing=missing), TemporaryDirectory() as root:
                screen = Screen()
                answers = iter(("HPE", "exit"))
                with patch.object(rehearse, "ask", return_value="1"), \
                        patch.object(workflow, "ask", side_effect=lambda _, **options: next(answers)), \
                        patch.object(workflow, "ask_order", return_value="QO000001"), \
                        patch.object(workflow, "choose", side_effect=("change", "yes")), \
                        patch.object(workflow, "change", return_value={"long_step": "verify"}), \
                        patch.object(rehearse, "sleep"), redirect_stdout(screen):
                    def exercise():
                        return rehearse.exercise(None, fixture="sas-direct", record="normal", log_directory=root)
                    if approve:
                        self.assertEqual(exercise(), 0)
                    else:
                        with self.assertRaisesRegex(PermissionError, "preview"):
                            exercise()
                self.assertEqual(screen.failed, missing != "no such output")
                logs = list(Path(root).glob("*.log.txt"))
                self.assertEqual(len(logs), int(approve))
                if approve:
                    self.assertIn("Approved  revision", logs[0].read_text())


class IdentityAndWear(TestCase):
    def test_order_header_and_wear_warning_on_screen_in_recording_and_verified_report(self):
        with TemporaryDirectory() as root:
            args = ("--fixture", "sas-direct-ssd", "--scripted", "auto", "--record", "concise",
                    "--log-directory", root)
            screen = invoke(root, *args, "--display", "concise")
            self.assertEqual(screen.returncode, 0, screen.stderr)
            report = invoke(root, *args, "--report", "--keep-native", "--keep-evidence", "records")
            self.assertEqual(report.returncode, 0, report.stderr)
            self.assertEqual(invoke(root, "--verify-report", "records", data=report.stdout).returncode, 0)
            logs = list(Path(root).glob("*.log.txt"))
            self.assertEqual(len(logs), 2)
            for name, data in [("screen", screen.stdout), ("report", report.stdout)] + [
                    (p.name, p.read_bytes()) for p in logs]:
                with self.subTest(output=name):
                    self.assertIn(b"Model Example SSD Serial FICTION-0001", b" ".join(data.split()))
                    self.assertIn(b"SSD wear warning 50% used Warning at 50% Reject at 100%", b" ".join(data.split()))
                    self.assertIn(b"Result  PASS" if name == "report" else b"Result".ljust(22)+b"PASS", data)
                    self.assertLess(data.index(b"Model  "), data.index(b"Approved  "))

    def test_archived_pi2_rehearsal_uses_the_same_offline_cli_and_verifier(self):
        with TemporaryDirectory() as root:
            evidence = Path(root)/"evidence"
            response = invoke(root,"--fixture","sas-direct-pi2","--scripted","verify","--report",
                              "--tail-sample","--keep-native","--keep-evidence",str(evidence))
            self.assertEqual(response.returncode,0,response.stderr)
            for token in (b"MG06SCA800EY", b"128 blocks of 512 bytes  PI type 2",
                          b"Principal transfer  131072 bytes", b"Result  PASS"):
                self.assertIn(token,response.stdout)
            self.assertEqual(invoke(root,"--verify-report",str(evidence),data=response.stdout).returncode,0)
            altered = response.stdout.replace(b"PI type 2",b"PI type 0")
            self.assertEqual(invoke(root,"--verify-report",str(evidence),data=altered).returncode,3)

class WheelScope(TestCase):
    def test_wheel_console_enforces_the_declared_privilege_boundary(self):
        from contextlib import redirect_stderr, redirect_stdout
        from io import StringIO
        from unittest.mock import patch
        from disktest import bootstrap
        for real,effective in ((1000,0),(0,1000),(0,0),(1000,1001),(1000,1000)):
            output,error = StringIO(),StringIO()
            with self.subTest(real=real,effective=effective), redirect_stdout(output), redirect_stderr(error), \
                    patch("os.geteuid",return_value=effective),patch("os.getuid",return_value=real), \
                    patch.object(sys,"argv",["disktest","--version"]):
                result = bootstrap.console_main()
                if real==effective==1000:
                    self.assertEqual(result,0)
                    self.assertIn("disktest ",output.getvalue())
                else:
                    self.assertEqual(result,125)
                    self.assertFalse(output.getvalue())
                    self.assertIn("wheel",error.getvalue())

    def test_builtin_wheel_launcher_declines_root_before_interpreter_startup(self):
        from tools.build.disktest_build import SCRIPT as entry
        with TemporaryDirectory() as root:
            folder = Path(root)
            other = folder/"python"
            other.write_text("#!/bin/sh\necho ran\n")
            other.chmod(0o700)
            command = folder/"disktest"
            # Only the identity observation is substituted. No elevation.
            for uid,code in ((b"0",125),(b"1000",0)):
                with self.subTest(uid=uid):
                    command.write_bytes(entry.replace(b"$(command -p id -u)",uid)
                                             .replace(b"$(command -p id -ru)",uid))
                    command.chmod(0o700)
                    proc = run([command],cwd=root,capture_output=True,timeout=5)
                    self.assertEqual(proc.returncode,code)
                    self.assertEqual(bool(proc.stdout),code==0)
