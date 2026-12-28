"""A02/A04/A20/A28. A missing observation and a lost device are different events."""
from collections import Counter
import ctypes
import errno
from io import BytesIO, StringIO
import os
from unittest import TestCase
from unittest.mock import patch

from disktest import linux_station, sas_order, sas_wire, workshop
from disktest.controls import Command
from disktest.execution import control
from disktest.report import export_prefix, verify_saved_report
from .test_direct_order import prepare, launch
from .test_ocp_spare import station
from .test_sas_link import HBA
from .test_sat import identify, pages
from .test_sat_order import disk, open_order, threshold


def finish(case, order, session, *, limit=32):
    attempts = Counter()
    for _ in range(limit):
        action = session.choose(session.clock)
        if action.method == "wait":
            case.assertGreater(action.wake,session.clock)
            session.clock = action.wake
        elif session.lost or session.possible:
            break
        elif action.method == "review":
            case.assertTrue(control(session,Command.EXIT))
            report = StringIO()
            export_prefix(order.recorder.directory,session.journal_witness,report,native=order.recorder)
            verify_saved_report(order.recorder.directory,BytesIO(report.getvalue().encode()))
            return attempts, report.getvalue()
        else:
            ticket = launch(session)
            attempts[ticket.action.method] += 1
            poll = order.submit(ticket,session.clock)
            if poll:
                for _ in range(12):
                    if session.active is None:
                        break
                    poll(session.clock+1)
                case.assertIsNone(session.active)
    return attempts, None


class HealthGaps(TestCase):
    def check_order(self, order, session, phase, damaged):
        with patch("os.pwritev",wraps=os.pwritev) as write:
            attempts, report = finish(self,order,session)
        if damaged:
            self.assertIsNone(session.decision().grade)
            self.assertTrue(session.lost or session.concerns)
            return
        self.assertFalse(session.lost, (attempts,session.concerns,session.decision().missing))
        self.assertEqual(attempts[phase],2)
        self.assertGreater(session.clock,0)
        self.assertEqual(attempts["read"],1)
        self.assertEqual(write.call_count,1)
        self.assertIn("Result  PASS",report)
        self.assertEqual(session.decision().grade,"PASS")

    def test_sas_missing_counter_or_directory_keeps_the_completed_read(self):
        for phase, page, fault in (("wear","verify-errors","error"),("post","supported","short"),
                                   ("post","verify-errors","error"),("post","endurance","error"),
                                   ("post","supported","empty"),("post","verify-errors","empty"),
                                   ("post","supported","bad-status"),("post","serial","empty"),
                                   ("post","verify-errors","gone"),("post","serial","error"),
                                   ("post","supported","foreign"),("post","verify-errors","changed")):
            with self.subTest(phase=phase,page=page,fault=fault), station() as (host,root,_,_):
                row, selected = host.select(host.refresh(),1)
                with sas_order.acquire_native(row,root/"leases",host.records,station=selected) as order:
                    ui = prepare(order,"read")
                    session = order.start(ui,ui.preview)
                    submit = sas_wire._submit
                    cut = []
                    def source(fd,h):
                        command = ctypes.string_at(h.cmdp,h.cmd_len)
                        if not cut and session.active and session.active.action.method == phase:
                            if fault == "changed" and command == sas_wire.COMMANDS["non-medium"][0]:
                                result = submit(fd,h)
                                ctypes.memset(h.dxferp+h.dxfer_len-h.resid-1,11,1)
                                return result
                            if command == sas_wire.COMMANDS[page][0]:
                                cut.append(page)
                                if fault in ("short","foreign","empty","bad-status"):
                                    result = submit(fd,h)
                                    if fault in ("empty","bad-status"):
                                        h.resid = h.dxfer_len
                                        h.host_status = int(fault=="bad-status")
                                    else:
                                        h.resid += 1
                                    if fault == "foreign":
                                        ctypes.memset(h.dxferp,6,1)
                                    return result
                                raise OSError(errno.ENODEV if fault=="gone" else errno.EIO,"injected gap")
                        return submit(fd,h)
                    with patch.object(sas_wire,"_submit",source):
                        self.check_order(order,session,phase,page=="serial" or fault in ("gone","foreign","changed","bad-status"))
                    self.assertEqual(cut,[page])

    def test_malformed_tail_cannot_retract_a_complete_leading_parameter(self):
        for page,value in (("read-errors",1),("non-medium",11),("endurance",100)):
            for changed in (True,False):
                with self.subTest(page=page,changed=changed), station() as (host,root,_,_):
                    row,selected = host.select(host.refresh(),1)
                    with sas_order.acquire_native(row,root/"leases",host.records,station=selected) as order:
                        ui = prepare(order,"read")
                        s = order.start(ui,ui.preview)
                        read = sas_wire._submit
                        broken = []
                        def source(fd,h):
                            result = read(fd,h)
                            if (not broken and s.active and s.active.action.method=="post"
                                    and ctypes.string_at(h.cmdp,h.cmd_len)==sas_wire.COMMANDS[page][0]):
                                data = bytearray(ctypes.string_at(h.dxferp,h.dxfer_len-h.resid))
                                if changed:
                                    data[-1] = value
                                data += bytes.fromhex("80010004 112233")
                                data[2:4] = (len(data)-3).to_bytes(2,"big")
                                self.assertLessEqual(len(data),h.dxfer_len)
                                broken.append(bytes(data))
                                ctypes.memmove(h.dxferp,broken[0],len(data))
                                h.resid = h.dxfer_len-len(data)
                            return result
                        with patch.object(sas_wire,"_submit",source):
                            self.check_order(order,s,"post",changed)
                        self.assertEqual(len(broken),1)
                        self.assertTrue(s.closed)
                        self.assertIn("post",s.proofs)

    def test_sat_missing_telemetry_preserves_prior_contradictions(self):
        for phase, page, fault in (("baseline","log-4","error"),("post","log-4","short"),
                                   ("post","smart","error"),("post","log-4","threshold"),
                                   ("post","log-4","empty"),("baseline","smart","empty"),
                                   ("post","identify","empty"),
                                   ("post","log-4","pending"),("post","identify","wrong"),
                                   ("post","log-4","written"),("post","log-4","foreign"),
                                   ("post","log-4","reset"),("post","log-4","regressed")):
            with self.subTest(phase=phase,page=page,fault=fault), disk() as (_,root,_,_,data,_), \
                    patch.object(linux_station,"_protect_devices"):
                workshop.LEASES.mkdir(mode=0o700,exist_ok=True)
                scope = workshop.LEASES/"initiators"
                scope.write_text("naa."+HBA+"\n")
                scope.chmod(0o600)
                host = workshop.Workshop(root/"records",dedicated=True)
                with open_order(host,root) as order:
                    ui = prepare(order,"read")
                    session = order.start(ui,ui.preview)
                    original = data.copy()
                    cut = []
                    def active():
                        return not cut and session.active and session.active.action.method == phase
                    def source(issued):
                        if not active():
                            return original[page]
                        cut.append(page)
                        if fault == "short":
                            return original[page][:-1]
                        if fault == "empty":
                            return b""
                        if fault == "wrong":
                            return identify(32,model="OTHER",firmware="E007")
                        raise OSError(errno.EIO,"missing monitor page")
                    if fault == "threshold":
                        data["status"] = lambda _: threshold() if active() else original["status"]
                    if fault == "pending":
                        data["log-3"] = lambda _: pages(pending=1)[1] if active() else original["log-3"]
                    if fault in ("written","foreign","reset","regressed"):
                        def count(_):
                            if cut or (session.active and session.active.action.method=="post"):
                                if fault=="regressed" and cut:
                                    return original["log-1"]
                                return pages(written=125 if fault=="foreign" else 124,
                                             resets=4 if fault=="reset" else 5)[0]
                            return original["log-1"]
                        data["log-1"] = count
                    data[page] = source
                    self.check_order(order,session,phase,
                                     page=="identify" or fault not in ("short","error","written","empty"))
                    self.assertEqual(cut,[page])
