"""W14-03/06. Exercise physical backing checks entirely on private images."""
from dataclasses import replace
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from disktest import workflow
from disktest.simulation.direct_fixture import trial
from disktest.simulation.host_fixture import ImageHost
from disktest.simulation.rehearse import exercise
from disktest.preferences import Preferences
from .test_direct_order import prepare
from .test_diagnostics import entries


class OutputStorage(TestCase):
    def test_replaced_report_path_invalidates_the_preview_before_start(self):
        from contextlib import redirect_stdout
        from io import StringIO
        from disktest.simulation import rehearse
        with TemporaryDirectory() as home:
            reports = Path(home, "reports")
            prefs = Preferences(debug_directory=home+"/debug", report_directory=str(reports))
            def replace_path(label):
                reports.rename(reports.with_name("old"))
                reports.mkdir(mode=0o700)
                return "yes"
            with patch.object(workflow, "choose", side_effect=replace_path), \
                    patch.object(workflow, "ask_order", return_value="000007"), \
                    patch.object(rehearse, "ask", return_value="1"), \
                    patch.object(workflow, "ask", side_effect=("HPE", "exit")), \
                    patch.object(rehearse, "sleep"), redirect_stdout(StringIO()):
                with self.assertRaises(PermissionError):
                    exercise(None, save_report=True, fixture="sas-direct", defaults=prefs)
            trace, = Path(home, "debug").iterdir()
            self.assertFalse(any(r["event"] == "intent" for r in entries(trace)))

    def test_only_additional_destinations_can_be_pinned_during_review(self):
        with trial() as (order, *_), TemporaryDirectory() as d, TemporaryDirectory() as e:
            first, second = [os.open(p, os.O_DIRECTORY | os.O_RDONLY) for p in (d, e)]
            self.addCleanup(os.close, first)
            self.addCleanup(os.close, second)
            order.pin_outputs((first,))
            ui = prepare(order)
            with self.assertRaises(PermissionError):
                order.pin_outputs((second,))
            order.pin_outputs((first, second))
            self.assertEqual([fd for fd, _ in order.owner.destinations], [first, second])
            order.start(ui, ui.preview)
            with self.assertRaises(PermissionError):
                order.pin_outputs((first, second, order.owner._folder))

    def test_each_output_volume_is_checked_against_the_same_approved_drive(self):
        for role in ("debug", "logs", "reports", None):
            with self.subTest(role=role), TemporaryDirectory() as home:
                paths = {name: str(Path(home)/name) for name in ("debug", "logs", "reports")}
                defaults = Preferences(log_directory=paths["logs"], report_directory=paths["reports"],
                                       debug_directory=paths["debug"])
                seen = set()
                def backing(host, fd):
                    try:
                        name = Path(os.readlink("/proc/self/fd/%d" % fd)).name
                    except FileNotFoundError:  # inventory uses a synthetic directory handle
                        return (253,0)
                    seen.add(name)
                    return (8,0) if name == role else (253,0)
                with patch.object(ImageHost, "backing_device", backing):
                    def start():
                        return exercise("read", fixture="sas-direct", display="none",
                                        record="normal", save_report=True, defaults=defaults)
                    if role:
                        with self.assertRaises(PermissionError):
                            start()
                    else:
                        self.assertEqual(start(), 0)
                        self.assertTrue(set(paths) <= seen)
                path, = Path(paths["debug"]).iterdir()
                events = entries(path)
                self.assertEqual(any(x["event"] == "intent" for x in events), role is None)
                if role is None:
                    activity = [e for e in events if e["event"] == "activity"]
                    self.assertTrue(activity)
                    self.assertTrue(all(e["witness"]["idle"] for e in activity))
                    self.assertTrue(any(e["reply"] and e["reply"][0].startswith("4d") for e in activity))
                self.assertEqual(any(x["event"] == "sas" and x["batch"]["phase"] == "recheck"
                                     for x in events), role is None)

    def test_changed_or_recycled_directory_after_preview_cannot_start_a_write(self):
        for fault in ("backing", "recycled", "clean"):
            with self.subTest(fault=fault), trial() as (order, image, records, *_), TemporaryDirectory() as d:
                state = [(253,0)]
                fd = os.open(d, os.O_DIRECTORY | os.O_RDONLY)
                try:
                    access = order.owner.host_access
                    order.owner.host_access = replace(access, backing_device=lambda n:
                            state[0] if n == fd else access.backing_device(n))
                    order.pin_outputs((fd,))
                    ui = prepare(order)
                    if fault == "backing":
                        state[0] = (8,0)
                    elif fault == "recycled":
                        os.dup2(order.owner._folder, fd, inheritable=False)
                    if fault == "clean":
                        self.assertIsNotNone(order.start(ui, ui.preview))
                    else:
                        with self.assertRaises(PermissionError):
                            order.start(ui, ui.preview)
                        self.assertIsNone(ui.session)
                    self.assertFalse(any(image.read_bytes()))
                finally:
                    os.close(fd)


class RequestedReport(TestCase):
    """A23/A24/A28/A29. Every verified closeout honours the elected destinations."""

    def test_incomplete_report_and_operator_file_survive_early_return(self):
        from contextlib import ExitStack, redirect_stdout
        from io import BytesIO, StringIO
        from disktest.simulation import sas_trial
        from disktest.operator_io import verify_saved_report
        factory = sas_trial._replies
        for case in ("changed", "uncertain", "clean"):
            for printing in (False,True):
                with self.subTest(case=case,printing=printing), TemporaryDirectory() as home, ExitStack() as stack:
                    root = Path(home)
                    prefs = Preferences(debug_directory=home+"/debug", log_directory=home+"/logs",
                                        report_directory=home+"/reports")
                    batches = []
                    def replace_identity(drive, count):
                        batches.append(count)
                        reader = factory(drive,count)
                        def observe(name):
                            value = reader(name)
                            if len(batches) == 3 and name == "identity":
                                return replace(value,payload=value.payload[:-1]+b"\x03")
                            return value
                        return observe
                    if case == "changed":
                        stack.enter_context(patch.object(sas_trial,"_replies",side_effect=replace_identity))
                    if case == "uncertain":
                        stack.enter_context(patch("os.pwritev",return_value=0))
                    output = StringIO() if printing else None
                    screen = stack.enter_context(redirect_stdout(StringIO()))
                    code = exercise("verify",report_to=output,save_report=True,keep=root/"evidence",
                                    keep_native=True,record="normal",defaults=prefs,
                                    fixture="sas-direct" if case=="uncertain" else "hdd")
                    incomplete = case != "clean"
                    self.assertEqual(code,3 if incomplete else 0)
                    logs = list((root/"logs").glob("*.log.txt"))
                    saved = list((root/"reports").glob("*.report.txt"))
                    self.assertEqual((len(logs),len(saved)),(1,1))
                    path = saved[0]
                    self.assertEqual(path.name,logs[0].name[:-8]+".report.txt")
                    self.assertEqual(path.stat().st_mode & 0o777,0o600)
                    body = path.read_bytes()
                    if printing:
                        self.assertEqual(body,output.getvalue().encode())
                    if incomplete:
                        self.assertIn(b"Result  No grade",body)
                        self.assertIn("incomplete",logs[0].read_text().lower())
                    self.assertIn("Saved report",screen.getvalue())
                    verify_saved_report(root/"evidence",BytesIO(body),incomplete=incomplete)
                    with self.assertRaises(ValueError):
                        verify_saved_report(root/"evidence",BytesIO(body),incomplete=not incomplete)

class RunIdentity(TestCase):
    def test_files_and_private_jobs_share_one_fresh_identifier(self):
        import json
        import subprocess
        from .test_retained_report import CLI
        with TemporaryDirectory() as root:
            home = Path(root)
            env = dict(os.environ,HOME=root,XDG_STATE_HOME=root+"/state",XDG_CONFIG_HOME=root+"/cfg")
            seen = set()
            for fixture in ("hdd","sas-direct","sas-direct"):
                p = subprocess.run(CLI+["--fixture",fixture,"--scripted","verify","--keep-state",
                                        "--keep-native","--save-report","--record","verbose"],
                                   env=env,cwd=root,capture_output=True,timeout=40)
                self.assertEqual(p.returncode,0,p.stderr)
                fresh, = set(home.glob("*.report.txt"))-seen
                seen.add(fresh)
                session = fresh.name[:-len(".report.txt")].rsplit("-",1)[1]
                self.assertRegex(session,r"^[0-9a-f]{32}$")
                self.assertTrue(list(home.glob("*-"+session+".log.txt")))
                private = home/"state/disktest"
                self.assertIn("Session  "+session,fresh.read_text())
                trace, = (private/"logs").glob("session-"+session+".debug.jsonl*")
                self.assertEqual(entries(trace)[0]["id"],session)
                folder = private/"jobs"/session
                self.assertEqual(json.loads((folder/"sas.jsonl").read_text().splitlines()[0])["session"],session)
                self.assertEqual(subprocess.run(CLI+["--verify-report",str(folder)],input=fresh.read_bytes(),
                    env=env,cwd=root,capture_output=True,timeout=10).returncode,0)
            self.assertEqual(len(seen),3)
