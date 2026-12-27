"""W14-03/04 A04/A09/A12. Cross-check a disputed second port before layout."""
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from disktest.diagnostics import expand_activity, expand_sas, recording
from disktest.evidence import observer
from disktest.preferences import Preferences
from .test_diagnostics import entries
from .test_direct_order import prepare, run
from .test_linux_station import connected
from .test_sas_link import HBA, PORT, SECOND, page, port


def log(rate=1, *, reverse=False, reason=1, attached=4):
    live = bytearray(port())
    live[12:15] = bytes((16+attached,16*reason+10,14))
    other = port(2,SECOND,None,attached=0,rate=rate)
    return page(other,live) if reverse else page(live,other)


def current():
    # MODE SENSE(10), DBD. Independent 48-byte descriptors per Seagate
    # 100293068J tables 412/413, not slices of the LOG SENSE example.
    first, second = bytearray(48),bytearray(48)
    first[4:8] = bytes.fromhex("101a0e00")
    first[8:24] = bytes.fromhex(PORT+HBA)
    first[24] = 3
    second[1] = second[5] = 1
    second[8:16] = bytes.fromhex(SECOND)
    for phy in first,second:
        phy[32:34] = bytes.fromhex("88aa")
    return bytes.fromhex("006e0010000000005901006400060902")+first+second


def change(data, index, value):
    return data[:index]+bytes([value])+data[index+1:]


def sequence(first, later):
    replies = iter((first,))
    return lambda:next(replies,later)


class SecondPort(TestCase):
    def test_only_a_transient_first_rate_can_clear_before_layout(self):
        for reverse,reason,attached in ((False,1,4),(True,4,0)):
            first = log(8,reverse=reverse,reason=reason,attached=attached)
            settled = log(reason=reason,attached=attached)
            mode = change(current(),21,16*reason+10)
            issue = {"ports":sequence(first,settled),"phy-control":mode}
            with self.subTest(reverse=reverse), TemporaryDirectory() as root:
                with recording(Preferences(debug_directory=root),"station") as trace, \
                        connected(issue=issue) as (order,_,_,_,calls):
                    self.assertEqual(calls[-5:],["diagnostics","request-sense","ports","phy-control","ports"])
                    s = run(order,prepare(order,"verify"))
                    self.assertTrue(s.review_binding(s.clock))
                    self.assertTrue(s.decision().complete)
                    self.assertEqual(s.decision().grade,"PASS")
                    self.assertGreater(calls.count("phy-control"),4)
                    self.assertEqual(calls.count("ports"),2*calls.count("phy-control"))
                    self.assertEqual(trace.commands.names["MODE SENSE"],calls.count("phy-control"))
                # A closing check confirms a specific queued change. Its
                # raw responses belong to that ticket, not another poll.
                from disktest.sas_wire import COMMANDS
                rows = entries(trace.path)
                polls = list(expand_activity(rows))
                closing = [b for b in expand_sas(rows) if b["phase"]=="recheck" and b["ticket"]]
                self.assertEqual(sum(r["event"]=="sas-confirm" for r in rows), 3)
                self.assertEqual([b["method"] for b in closing], ["write","pattern","pattern"])
                self.assertEqual(len(polls)+len(closing),calls.count("phy-control"))
                names = ("diagnostics","request-sense","ports","phy-control","ports")
                for batch in closing:
                    self.assertEqual([r[0] for r in batch["replies"]],[COMMANDS[n][0].hex() for n in names])
                    self.assertEqual([r[1] for r in batch["replies"][2:]],[settled.hex(),mode.hex(),settled.hex()])
                self.assertEqual([r[1] for r in polls[0][2][1:]],[first.hex(),mode.hex(),settled.hex()])

    def test_no_corroboration_from_missing_stale_changed_or_other_peers(self):
        mode = current()
        cases = [("short",mode[:-1]),("extra",mode+b"x"),("absent",b"")]
        for i,value in ((0,1),(2,1),(4,1),(7,8),(8,0x19),(9,2),(11,99),(12,1),(13,5),
                        (14,0),(14,10),(15,1),(16,1),(17,1),(19,1),(20,0),(21,9),(22,8),
                        (23,8),(30,0),(38,0),(40,4),(41,1),(56,1),(60,1),(65,0),(68,16),
                        (69,0),(69,8),(70,8),(71,8),(79,0),(80,80),(88,1),(89,1)):
            cases.append(((i,value),change(mode,i,value)))
        for label,data in cases:
            issue = {"ports":sequence(log(8),log()),"phy-control":data}
            with self.subTest(label=label), patch("disktest.direct_io.initial_layout") as layout:
                with self.assertRaises(PermissionError), connected(issue=issue):
                    self.fail("unproven secondary reached intake")
                layout.assert_not_called()

    def test_final_log_cannot_disagree_or_preserve_the_contradiction(self):
        for last in (log(0),log(8),log(10),log()[:-1],page(port()),page(port(),port(2,SECOND)),
                     change(log(),10,10),change(log(),70,0),change(log(),14,8),change(log(),13,9)):
            issue = {"ports":sequence(log(8),last),"phy-control":current()}
            with self.subTest(last=last.hex()), self.assertRaises(PermissionError), connected(issue=issue):
                self.fail("unresolved rate was accepted")

    def test_disputed_after_clean_or_reopened_after_resolution_withdraws_before_accounting(self):
        for initial in (log(),sequence(log(8),log())):
            issue = {"ports":initial,"phy-control":current()}
            with self.subTest(first=initial), connected(issue=issue) as (order,image,_,state,calls):
                calls.clear()
                state["ports"] = sequence(log(8),log())
                trace = Mock()
                trace.commands.observe.side_effect = OSError("accounting lost")
                token = observer.set(trace)
                try:
                    with self.assertRaisesRegex(OSError,"accounting lost"):
                        order.owner.inspect_idle(order.recorder.session)
                finally:
                    observer.reset(token)
                self.assertFalse(order.owner._active)
                self.assertNotIn("phy-control",calls)
                self.assertFalse(any(image.read_bytes()))

    def test_loss_during_recheck_cannot_be_repaired_by_retrying_approval(self):
        for failure in ("lost","changed","closing"):
            issue = {"ports":sequence(log(8),log()),"phy-control":current()}
            with self.subTest(failure=failure), connected(issue=issue) as (order,image,_,state,calls):
                ui = prepare(order,"verify")
                if failure=="lost":
                    state["phy-control"] = Mock(side_effect=OSError("transport absent"))
                elif failure=="changed":
                    state["phy-control"] = change(current(),14,10)
                else:
                    state["ports"] = sequence(log(),log(8))
                with self.assertRaises(OSError):
                    order.start(ui,ui.preview)
                self.assertFalse(order.owner._active)
                state.update({"phy-control":current(),"ports":log()})
                with self.assertRaises(PermissionError):
                    order.start(ui,ui.preview)
                self.assertFalse(any(image.read_bytes()))

    def test_current_physical_limits_must_be_possible_on_both_ports(self):
        # The programmed range can change after negotiation. An active
        # physical rate outside either immutable bound is contradictory.
        for minimum,maximum in ((0x88,0xaa),(0x08,0x0a),(0x88,0x9a),(0xaa,0xaa)):
            mode = change(change(current(),48,minimum),49,maximum)
            with self.subTest(allowed=mode[48:50]), connected(
                    issue={"ports":sequence(log(8),log()),"phy-control":mode}) as (_,_,lease,_,calls):
                self.assertEqual(lease.port_map.physical,mode[8:])
                self.assertEqual(calls.count("phy-control"),1)
        for start,minimum,maximum in ((48,0x88,0x99),(96,0xbb,0xaa),(48,0x88,0xaf),
                                      (96,0x80,0xaa),(48,0x88,0x1a),(96,0xc8,0xaa),
                                      (48,0x89,0xaa),(96,0x88,0xba),(96,0xa8,0x9a),(96,0x98,0x8a)):
            mode = change(change(current(),start,minimum),start+1,maximum)
            with self.subTest(start=start,limits=mode[start:start+2]), patch("disktest.direct_io.initial_layout") as layout:
                issue = {"ports":sequence(log(8),log()),"phy-control":mode}
                with self.assertRaises(PermissionError), connected(issue=issue):
                    self.fail("contradictory physical bounds reached intake")
                layout.assert_not_called()

    def test_unit_address_and_local_phys_cannot_be_reused_by_another_port(self):
        from disktest.simulation.host_fixture import NAA
        unit = bytes.fromhex(NAA)
        def alias(data):
            return data[:80]+unit+data[88:]
        mode = current()[:72]+unit+current()[80:]
        for issue in ({"ports":alias(log())},
                      {"ports":sequence(alias(log(8)),alias(log())),"phy-control":mode},
                      {"ports":change(log(),73,0)}):
            with self.subTest(profile=tuple(issue)), patch("disktest.direct_io.initial_layout") as layout:
                with self.assertRaises(PermissionError), connected(issue=issue):
                    self.fail("ambiguous port identity reached intake")
                layout.assert_not_called()
        with patch("tests.engine.test_linux_station.HBA",NAA), self.assertRaises(PermissionError), \
                connected(issue={"ports":page(port(host=NAA))}):
            self.fail("the logical unit cannot be its own initiator")

    def test_new_peer_while_first_write_returns_never_authorises_a_second_effect(self):
        from io import BytesIO, StringIO
        import os
        from disktest.controls import Command
        from disktest.execution import control
        from disktest.report import export_prefix, verify_saved_report

        idle = page(port(),port(2,SECOND,None,attached=0,rate=1))
        changed = page(port(),port(2,SECOND))
        original = os.pwritev
        for kind in ("stable","persistent","once"):
            with self.subTest(kind=kind), connected(blocks=32,issue={"ports":idle}) as item:
                order,image,_,state,_ = item
                ui = prepare(order,"verify",tail=True)
                writes = []
                def submit(*args):
                    count = original(*args)
                    writes.append(count)
                    if kind=="persistent":
                        state["ports"] = changed
                    elif kind=="once":
                        state["ports"] = sequence(changed,idle)
                    return count
                with patch.object(os,"pwritev",submit):
                    s = run(order,ui)
                if kind=="stable":
                    self.assertEqual(writes,[512,512,32*512])
                    self.assertTrue(s.decision().complete)
                    self.assertEqual(s.decision().grade,"PASS")
                    self.assertTrue(control(s,Command.EXIT))
                else:
                    state["ports"] = idle
                    self.assertFalse(s.review_binding(s.clock))
                    self.assertTrue(s.lost)
                    self.assertIsNone(s.active)
                    self.assertIsNone(s.decision().grade)
                    self.assertFalse(s.decision().complete)
                    self.assertNotIn("write",s.proofs)
                    self.assertEqual(writes,[512])
                    self.assertEqual(image.read_bytes(),bytes([165])*512+bytes(31*512))
                text = StringIO()
                export_prefix(order.recorder.directory,s.journal_witness,text,native=order.recorder)
                verify_saved_report(order.recorder.directory,BytesIO(text.getvalue().encode()),incomplete=s.lost)
