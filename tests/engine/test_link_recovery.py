"""A04/A06/A17/A20/A28. A path count needs contemporaneous independent evidence."""
import ctypes
import json
from unittest import TestCase
from unittest.mock import patch

from disktest import linux_station, sas_wire, workshop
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
        for event in ("both","absent","target-only","host-only","late","reset","more","regression","moved"):
            with self.subTest(event=event), station() as (host,root,_,_):
                self.exercise(host,root,event,None)

    def test_sat_observes_ata_statistics_again(self):
        for event in ("both","absent","late","reset","more"):
            with self.subTest(event=event), disk() as (_,root,_,_,data,_), patch.object(
                    linux_station,"_protect_devices"):
                workshop.LEASES.mkdir(mode=0o700,exist_ok=True)
                scope = workshop.LEASES/"initiators"
                scope.write_text("naa."+HBA+"\n")
                scope.chmod(0o600)
                self.exercise(workshop.Workshop(root/"records",dedicated=True),root,event,data)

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
            self.assertEqual(step(order,s),"baseline")
            if event not in ("absent","late","target-only"):
                change(3 if event=="regression" else 5)
            amount = 2 if event=="more" else 1
            if data is not None:
                data["log-6"] = pages(crc=amount)[-1]
            submit = sas_wire._submit
            def source(fd,h):
                cmd = ctypes.string_at(h.cmdp,h.cmd_len)
                result = submit(fd,h)
                if data is not None:
                    return result
                if cmd==sas_wire.COMMANDS["non-medium"][0]:
                    ctypes.memset(h.dxferp+h.dxfer_len-h.resid-1,10+amount,1)
                if cmd==sas_wire.COMMANDS["ports"][0] and event!="host-only":
                    ctypes.memset(h.dxferp+12+35,1,1)
                return result

            with patch.object(sas_wire,"_submit",source):
                for _ in range(12):
                    if s.choose(s.clock).method=="path":
                        break
                    step(order,s)
                self.assertTrue(s.unresolved_path)
                if event in ("late","moved"):
                    change(5 if event=="late" else 6)
                actions,report = finish(self,order,s,limit=12)
            self.assertIsNotNone(report,(actions,s.decision()))
            self.assertEqual(actions["path"],1)
            self.assertEqual(actions["post"],1)
            self.assertEqual(s.surface.coverage.count("read"),32)
            self.assertEqual(s.unresolved_path,event!="both")
            self.assertIn("Result  "+("PASS" if event=="both" else "No grade"),report)
            rows = [json.loads(line) for line in (order.recorder.directory/"sas.jsonl").read_text().splitlines()]
            path, = (r for r in rows if r["phase"]=="path")
            self.assertTrue(path["replies"] and path["reading"])
            if event=="both":
                self.assertIn("path-confirmed",s.resolutions)
                self.assertEqual(path["event"]["reason"],"host-link-recovered")
