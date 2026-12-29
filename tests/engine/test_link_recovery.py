"""A04/A06/A17/A20/A28. A path count needs contemporaneous independent evidence."""
import ctypes
import errno
import json
from unittest import TestCase
from unittest.mock import patch

from disktest import linux_station, sas_wire, sat, workshop
from disktest.controls import Command
from disktest.execution import control
from .test_direct_order import prepare, step
from .test_health_gaps import finish
from .test_ocp_spare import station
from .test_sat import pages
from .test_sat_order import disk, open_order
from .test_sas_link import HBA


NAMES = ("invalid_dword_count","running_disparity_error_count",
         "loss_of_dword_sync_count","phy_reset_problem_count")


class LinkRecovery(TestCase):
    def test_sas_single_link_and_uncorrelated_events(self):
        for event in ("both","absent","target-only","host-only","late","reset","more","regression","moved",
                      "baseline","late-reset","late-target","late-absent","during","path-eio","post-eio"):
            with self.subTest(event=event), station() as (host,root,_,_):
                self.exercise(host,root,event,None)

    def test_sat_observes_ata_statistics_again(self):
        for event in ("both","absent","late","reset","more","baseline","late-reset","path-eio","post-eio"):
            with self.subTest(event=event), disk() as (_,root,_,_,data,_), patch.object(
                    linux_station,"_protect_devices"):
                workshop.LEASES.mkdir(mode=0o700,exist_ok=True)
                scope = workshop.LEASES/"initiators"
                scope.write_text("naa."+HBA+"\n")
                scope.chmod(0o600)
                self.exercise(workshop.Workshop(root/"records",dedicated=True),root,event,data)

    def test_sat_guard_lost_during_idle_recheck_closes_the_path_ticket(self):
        import io
        from disktest.report import export_prefix, verify_saved_report
        with disk() as (_,root,_,_,data,_), patch.object(linux_station,"_protect_devices") as protect:
            settings = root/"leases/initiators"
            settings.write_text("naa."+HBA+"\n")
            settings.chmod(0o600)
            phy = root/"class/sas_phy/phy-0:3"
            for name,value in zip(NAMES,(4,0,0,0)):
                (phy/name).write_text("%d\n" % value)
            with open_order(workshop.Workshop(root/"records",dedicated=True),root) as order:
                ui = prepare(order,"read")
                session = order.start(ui,ui.preview)
                self.assertEqual(step(order,session),"baseline")
                data["log-6"] = pages(crc=1)[-1]
                (phy/NAMES[0]).write_text("5\n")
                for _ in range(14):
                    if session.choose(session.clock).method=="path":
                        break
                    step(order,session)
                self.assertTrue(session.unresolved_path)
                submit = sas_wire._submit
                calls = []
                def withdraw(fd,header):
                    answer = submit(fd,header)
                    calls.append(1)
                    if len(calls)==9:
                        protect.return_value.check.side_effect = PermissionError("guard lost")
                    return answer
                with patch.object(sas_wire,"_submit",withdraw):
                    self.assertEqual(step(order,session),"path")
                self.assertTrue(session.lost)
                self.assertIsNone(session.active)
                self.assertIsNone(session.decision().grade)
                out = io.StringIO()
                export_prefix(root/"records",session.journal_witness,out,native=order.recorder)
                verify_saved_report(root/"records",io.BytesIO(out.getvalue().encode()),incomplete=True)

    def test_keep_the_link_proof_through_an_incomplete_post_and_review(self):
        for event in ("exit-reset","exit-target","exit-disk","cut-reset","cut-target",
                      "short-only","short-reset","short-target","short-closing","older-link","new-link"):
            with self.subTest(event=event), station() as (host,root,_,_):
                self.exercise(host,root,event,None)
        for event in ("exit-reset","cut-reset","short-reset","short-only"):
            with self.subTest(event=event,protocol="sat"), disk() as (_,root,_,_,data,_), patch.object(
                    linux_station,"_protect_devices"):
                workshop.LEASES.mkdir(mode=0o700,exist_ok=True)
                scope = workshop.LEASES/"initiators"
                scope.write_text("naa."+HBA+"\n")
                scope.chmod(0o600)
                self.exercise(workshop.Workshop(root/"records",dedicated=True),root,event,data)

    def test_target_regression_between_path_attempts_is_not_an_unchanged_link(self):
        for event in ("retry-verify","retry-post","retry-drop","retry-stable"):
            with self.subTest(event=event), station() as (host,root,_,_):
                self.exercise(host,root,event,None)

    def exercise(self, host, root, event, data):
        phy = root/"class/sas_phy/phy-0:3"
        def change(count):
            for name,value in zip(NAMES,(count,0,0,int(event=="reset" and count>4))):
                (phy/name).write_text(str(value)+"\n")
        if event!="absent":
            change(4)
        with open_order(host,root) as order:
            ui = prepare(order,"read")
            s = order.start(ui,ui.preview)
            if event!="baseline":
                self.assertEqual(step(order,s),"baseline")
            failed = []
            reviewing = False
            intervening = []
            between = event in ("older-link","new-link")
            if event not in ("absent","late","target-only","during","new-link"):
                change(3 if event=="regression" else 5)
            amount = 2 if event=="more" else 1
            if data is not None:
                data["log-6"] = pages(crc=amount)[-1]
            submit = sas_wire._submit
            def source(fd,h):
                cmd = ctypes.string_at(h.cmdp,h.cmd_len)
                method = s.active.action.method if s.active else None
                suspect = sat.COMMANDS["log-4"][0] if data is not None else sas_wire.COMMANDS["verify-errors"][0]
                resolved = "path-confirmed" in s.resolutions
                if cmd==suspect and between and method=="wear" and not failed:
                    failed.append(method)
                    if event=="new-link":
                        change(5)
                    raise OSError(errno.EIO,"lost page after seeing unchanged non-medium")
                if cmd==suspect and not failed and ((method=="path" and (event=="path-eio" or event.startswith("retry-")))
                        or (method=="post" and resolved and (event=="post-eio" or event.startswith("cut-")))):
                    if event=="cut-reset":
                        (phy/NAMES[-1]).write_text("0\n")
                    failed.append(method)
                    raise OSError(errno.EIO,"one unavailable measurement")
                if resolved and event=="late-reset":
                    (phy/NAMES[-1]).write_text("1\n")
                if resolved and event=="late-absent":
                    (phy/NAMES[0]).unlink(missing_ok=True)
                result = submit(fd,h)
                if cmd==suspect and resolved and method=="post" and event.startswith("short-") and not failed:
                    failed.append(method)
                    h.resid += 1
                    if event=="short-closing":
                        (phy/NAMES[-1]).write_text("1\n")
                if data is not None:
                    return result
                if cmd==sas_wire.COMMANDS["non-medium"][0]:
                    delta = 0 if between and not failed else amount
                    ctypes.memset(h.dxferp+h.dxfer_len-h.resid-1,10+delta+int(reviewing and event=="exit-disk"),1)
                if cmd==sas_wire.COMMANDS["write-errors"][0] and event=="during":
                    change(5)
                if cmd==sas_wire.COMMANDS["ports"][0] and event!="host-only":
                    target = 0 if resolved and event=="late-target" else 1
                    if event=="new-link" and not failed:
                        target = 0
                    if (reviewing and event=="exit-target") or (resolved and not failed and event in ("cut-target","short-target")):
                        target = 2
                    if (event.startswith("retry-") and failed and not resolved and
                            method==("post" if event=="retry-post" else "verify")):
                        intervening.append(method)
                        target = {"retry-stable":1,"retry-drop":0}.get(event,2)
                    ctypes.memset(h.dxferp+12+35,target,1)
                return result

            with patch.object(sas_wire,"_submit",source):
                if between:
                    actions,report = finish(self,order,s,limit=18)
                    self.assertEqual(failed,["wear"])
                    self.assertIn("Result  "+("PASS" if event=="new-link" else "No grade"),report)
                    self.assertEqual(actions["path"],1)
                    return
                for _ in range(0 if event=="baseline" else 12):
                    if s.choose(s.clock).method=="path":
                        break
                    step(order,s)
                self.assertEqual(s.unresolved_path,event!="baseline")
                if event in ("late","moved"):
                    change(5 if event=="late" else 6)
                if event.startswith(("cut-","exit-","short-")):
                    for _ in range(12):
                        action = s.choose(s.clock)
                        if action.method=="review":
                            break
                        if action.method=="wait":
                            s.clock = action.wake
                        else:
                            if (event in ("cut-reset","short-reset") and action.method=="post"
                                    and not failed and "path-confirmed" in s.resolutions):
                                (phy/NAMES[-1]).write_text("1\n")
                            step(order,s)
                            if failed and event in ("short-reset","short-closing"):
                                (phy/NAMES[-1]).write_text("0\n")
                    self.assertEqual(action.method,"review")
                    if event.startswith("exit-"):
                        self.assertEqual(s.decision().grade,"PASS")
                        reviewing = True
                        if event=="exit-reset":
                            (phy/NAMES[-1]).write_text("1\n")
                        control(s,Command.EXIT)
                        self.assertIsNone(s.decision().grade)
                        return
                    self.assertEqual(failed,["post"])
                actions,report = finish(self,order,s,limit=12)
                if event.startswith("retry-"):
                    self.assertEqual(failed,["path"])
                    self.assertTrue(intervening)
                    self.assertGreaterEqual(actions["post"],1)
                    self.assertIn("Result  "+("PASS" if event=="retry-stable" else "No grade"),report)
                    return
                if event=="short-only":
                    self.assertIn("Result  PASS",report)
                    return
                if event.startswith(("cut-","short-")):
                    self.assertIn("incomparable-path-evidence",s.concerns)
                    self.assertIn("Result  No grade",report)
                    return
            self.assertIsNotNone(report,(actions,s.decision()))
            self.assertEqual(len(failed),int(event.endswith("-eio")))
            if event=="baseline":
                self.assertIn("pre-baseline-change",s.concerns)
                self.assertEqual(actions["post"],1)
                self.assertIn("Result  No grade",report)
                return
            self.assertEqual(actions["path"],1+int(event=="path-eio"))
            self.assertGreaterEqual(actions["post"],1)
            self.assertEqual(s.surface.coverage.count("read"),32)
            passed = event in ("both","path-eio","post-eio")
            self.assertIn("Result  "+("PASS" if passed else "No grade"),report)
            if event.startswith("late-"):
                self.assertTrue(s.unresolved_path or s.concerns)
            else:
                self.assertEqual(s.unresolved_path,not passed)
            rows = [json.loads(line) for line in (order.recorder.directory/"sas.jsonl").read_text().splitlines()]
            path = next(r for r in reversed(rows) if r["phase"]=="path")
            self.assertTrue(path["replies"] and path["reading"])
            if event=="both":
                self.assertIn("path-confirmed",s.resolutions)
                self.assertEqual(path["event"]["reason"],"host-link-recovered")
