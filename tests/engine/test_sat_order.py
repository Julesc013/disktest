"""W14-01/04 A04/A06/A09/A17/A18. Real owner, synthetic HBA, private data."""
from contextlib import contextmanager
import ctypes
from io import BytesIO, StringIO
import os
from unittest import TestCase
from unittest.mock import patch

from disktest import sas_order, sas_wire, sat
from disktest.controls import Command
from disktest.execution import control
from disktest.operator_io import export_prefix, verify_saved_report
from .test_direct_order import prepare, run
from .test_sat import GOOD, identify, pages, smart
from .test_station_picker import private_station


@contextmanager
def disk(*, unit=512, blocks=32, model="Example HDD", revision="E007", image_blocks=None):
    with private_station(blocks,unit,physical=4096,model=model[:16].strip(),revision=revision,
                         image_blocks=image_blocks) as (host,root,image,opened):
        device = root/"dev/block/8:0/device"
        (device/"vendor").write_text("ATA\n")
        protocol = root/"class/sas_device/end_device-0:3/target_port_protocols"
        protocol.write_text("sata\n")
        issued = []
        data = dict(zip(("log-1","log-3","log-4","log-6"),pages()))
        data.update(identify=identify(blocks,logical=unit,model=model,firmware=revision),
                    smart=smart(),status=GOOD)

        def submit(fd, header):
            assert os.path.samestat(os.fstat(fd),image.stat())
            cdb = ctypes.string_at(header.cmdp,header.cmd_len)
            name, = (k for k,(command,size) in sat.COMMANDS.items() if command == cdb and size == header.dxfer_len)
            issued.append(name)
            packet = data[name]
            if callable(packet):
                packet = packet(issued)
            if name == "status":
                assert header.dxfer_direction == -1 and not header.dxferp
                header.status,header.masked_status,header.driver_status,header.info = 2,1,8,1
                ctypes.memmove(header.sbp,packet,len(packet))
                header.sb_len_wr = len(packet)
            else:
                assert header.dxfer_direction == -3 and len(packet) <= header.dxfer_len
                ctypes.memmove(header.dxferp,packet,len(packet))
                header.resid = header.dxfer_len-len(packet)
            return 0

        with patch.object(sas_wire,"_submit",submit):
            yield host,root,image,protocol,data,issued


def open_order(host,root):
    row, station = host.select(host.refresh(),1)
    return sas_order.acquire_native(row,root/"leases",host.records,station=station)


class Attachment(TestCase):
    def test_direct_sata_requires_distinct_endpoints_and_one_consistent_port_if_reported(self):
        from disktest.simulation.host_fixture import page, descriptor, NAA, PORT
        from .test_sas_link import HBA, SECOND
        for remote,ports,eligible in ((HBA,(),False),(PORT,(PORT,SECOND),False),
                                      (PORT,(SECOND,),False),(PORT,(),True),(PORT,(PORT,),True)):
            with self.subTest(remote=remote,ports=ports), disk() as (host,root,image,_,data,issued):
                (root/"class/sas_device/end_device-0:3/sas_address").write_text("0x"+remote+"\n")
                raw = descriptor(NAA)+b"".join(descriptor(p,port=True) for p in ports)
                (root/"dev/block/8:0/device/vpd_pg83").write_bytes(page(0x83,raw))
                view = host.refresh()
                self.assertEqual(len(view.rows),int(eligible))
                self.assertFalse(issued)
                self.assertFalse(any(image.read_bytes()))
                if eligible:
                    with open_order(host,root) as order:
                        self.assertEqual(run(order,prepare(order,"verify")).decision().grade,"PASS")
                        self.assertTrue(any(image.read_bytes()))
                else:
                    self.assertIn("port",dict(view.excluded)["/dev/sda"])

    def test_sas_allows_a_second_target_but_never_the_initiator_or_an_unrelated_route(self):
        from disktest.simulation.host_fixture import page, descriptor, NAA, PORT
        from .test_sas_link import HBA, SECOND
        with private_station() as (host,root,image,opened):
            for ports,eligible in (((PORT,HBA),False),((SECOND,),False),((PORT,SECOND),True)):
                with self.subTest(ports=ports):
                    raw = descriptor(NAA)+b"".join(descriptor(p,port=True) for p in ports)
                    (root/"dev/block/8:0/device/vpd_pg83").write_bytes(page(0x83,raw))
                    view = host.refresh()
                    self.assertEqual(len(view.rows),int(eligible))
                    self.assertFalse(opened)
                    self.assertFalse(any(image.read_bytes()))

    def test_vendor_needs_a_confirmed_sata_peer_and_cannot_change_after_picker(self):
        with disk() as (host,root,image,protocol,data,issued):
            for marker in ("ssp","smp","", "sata, ssp", "unknown"):
                protocol.write_text(marker+"\n")
                self.assertFalse(host.refresh().rows)
            protocol.write_text("sata\n")
            view = host.refresh()
            row, = view.rows
            self.assertEqual(row.drive.transport,"SATA")
            protocol.write_text("ssp\n")
            with self.assertRaises(PermissionError):
                host.select(view,1)
            self.assertFalse(issued)
            self.assertFalse(any(image.read_bytes()))

    def test_missing_sas_port_is_allowed_only_with_physical_sata_peer(self):
        from disktest.simulation.host_fixture import page, descriptor, NAA
        with disk() as (host,root,image,protocol,data,issued):
            (root/"dev/block/8:0/device/vpd_pg83").write_bytes(page(0x83, descriptor(NAA)))
            row, = host.refresh().rows
            self.assertEqual(row.drive.transport,"SATA")
            (root/"dev/block/8:0/device/vendor").write_text("HPE\n")
            self.assertFalse(host.refresh().rows)


class HeldOrder(TestCase):
    def test_statistics_are_bracketed_in_issue_order_before_any_offer(self):
        sequence = ["identify","smart","status","log-1","log-3","log-4","log-6","identify"]
        for changed in (False,True):
            with self.subTest(changed=changed), disk() as (host,root,image,_,data,issued):
                initial = data["identify"]
                def closing(commands):
                    if changed and commands[-2:-1] == ["log-6"]:
                        return identify(32,serial="OTHER")
                    return initial
                data["identify"] = closing
                if changed:
                    with self.assertRaises((ValueError,PermissionError)):
                        with open_order(host,root):
                            self.fail("closing identity changed before intake")
                else:
                    with open_order(host,root):
                        pass
                begin = issued.index("status")-2
                self.assertEqual(issued[begin:begin+len(sequence)],sequence)
                self.assertFalse(any(image.read_bytes()))

    def test_ata_hdds_share_approval_native_verify_and_checked_export(self):
        for unit,model,revision in ((512,"MB014000GWRTN","HPG2"),(4096,"MB008000GYDPE","HPG4")):
            with self.subTest(unit=unit), disk(unit=unit,model=model,revision=revision) as state:
                host,root,image,protocol,data,issued = state
                with open_order(host,root) as order:
                    ui = prepare(order,"verify",tail=True)
                    self.assertFalse(any(image.read_bytes()))
                    session = run(order,ui)
                    self.assertEqual(session.decision().grade,"PASS")
                    self.assertTrue(any(image.read_bytes()))
                    self.assertGreaterEqual(issued.count("status"),3)
                    control(session,Command.EXIT)
                    output = StringIO()
                    export_prefix(host.records,session.journal_witness,output,native=order.recorder)
                    verify_saved_report(host.records,BytesIO(output.getvalue().encode()))

    def test_foreign_busy_unreadable_or_partial_initial_response_never_reaches_intake(self):
        for name,body in (("identify",identify(32,serial="OTHER")),("smart",smart(0xf5)),
                          ("status",GOOD[:-1]),("log-1",pages()[0][:-1])):
            with self.subTest(name=name), disk() as (host,root,image,protocol,data,issued):
                data[name] = body
                with self.assertRaises((ValueError,PermissionError)):
                    with open_order(host,root):
                        self.fail("presented an unverified attachment")
                self.assertIn(name,issued)
                self.assertFalse(any(image.read_bytes()))


def threshold():
    body = bytearray(GOOD)
    body[17],body[19] = 0xf4,0x2c
    return bytes(body)


class Contradictions(TestCase):
    def test_lost_smart_cannot_hide_foreign_or_incomplete_identify_during_reopen(self):
        from disktest import workflow
        from .test_direct_order import step

        for kind in ("same","changed","short","malformed"):
            with self.subTest(kind=kind), disk() as (host,root,image,_,data,issued), \
                    open_order(host,root) as order:
                ui = prepare(order,"verify",tail=True)
                s = order.start(ui,ui.preview)
                self.assertEqual(step(order,s),"baseline")
                self.assertTrue(control(s,Command.END))
                self.assertEqual([step(order,s),step(order,s)],["verify","post"])
                binding = type(s.binding)
                observe = binding.observe_reopen
                observed = []
                raw = {"same":data["identify"], "changed":identify(32,serial="Other"),
                       "short":data["identify"][:-1], "malformed":bytes(512)}[kind]

                def lost(calls):
                    raise OSError(5,"lost SMART response")

                def interrupted(owner,session):
                    start = len(issued)
                    try:
                        with patch.dict(data,identify=raw,smart=lost):
                            observe(owner,session)
                    finally:
                        observed.extend(issued[start:])

                with patch.object(workflow,"show_panel"), patch.object(workflow,"say"), \
                        patch.object(workflow,"confirmation",return_value="approve"):
                    with patch.object(binding,"observe_reopen",interrupted):
                        self.assertFalse(workflow.retry(s,"reopen"))
                    retry = workflow.retry(s,"reopen")
                    self.assertEqual(retry,kind=="same")
                    self.assertEqual(s.lost,kind!="same")
                    self.assertEqual(observed,["identify","smart"] if retry else ["identify"])
                if retry:
                    while s.choose(s.clock).method != "review":
                        step(order,s)
                    self.assertEqual(s.decision().grade,"PASS")
                    self.assertTrue(control(s,Command.EXIT))
                else:
                    self.assertFalse(order.owner._active)
                    self.assertFalse(any(image.read_bytes()))
                    self.assertNotEqual(s.decision().grade,"PASS")
                    with self.assertRaises(PermissionError):
                        control(s,Command.EXIT)
                report = StringIO()
                export_prefix(host.records,s.journal_witness,report,native=order.recorder)
                verify_saved_report(host.records,BytesIO(report.getvalue().encode()),incomplete=not retry)

    def test_identity_change_withdraws_before_either_diagnostic_callback(self):
        from disktest.evidence import observer
        from unittest.mock import Mock

        for hook in ("commands", "event"):
            with self.subTest(hook=hook), disk() as (host,root,image,_,data,issued), \
                    open_order(host,root) as order:
                data["identify"] = identify(32,logical=512,model="Changed HDD",firmware="E007")
                trace = Mock()
                failed = trace.event if hook == "event" else trace.commands.observe
                failed.side_effect = OSError("observer failed")
                token = observer.set(trace)
                try:
                    with self.assertRaises(OSError):
                        order.owner.inspect_idle(order.recorder.session)
                finally:
                    observer.reset(token)
                failed.assert_called_once()
                self.assertFalse(order.owner._active)
                self.assertFalse(any(image.read_bytes()))

    def test_prebaseline_change_or_disappearing_warning_is_never_a_clean_start(self):
        for name,before,after in (("log-3",pages()[1],pages(remapped=1)[1]),
                                  ("log-3",pages(remapped=7)[1],pages()[1]),
                                  ("log-3",pages(pending=1)[1],pages()[1]),
                                  ("status",threshold(),GOOD)):
            with self.subTest(name=name,before=before[32:36]), disk() as (host,root,image,_,data,issued):
                data[name] = lambda calls: before if calls.count(name) <= 2 else after
                with open_order(host,root) as order:
                    s = run(order,prepare(order,"verify",tail=True))
                    self.assertGreaterEqual(issued.count(name),3)
                    self.assertNotEqual(s.decision().grade,"PASS")
                    self.assertTrue(s.concerns)
                    self.assertFalse(any(image.read_bytes()))

    def test_stable_old_remaps_are_distinct_from_new_damage(self):
        with disk() as (host,root,image,_,data,issued):
            data["log-3"] = pages(remapped=2)[1]
            with open_order(host,root) as order:
                s = run(order,prepare(order,"verify",tail=True))
                self.assertEqual(s.decision().grade,"PASS")
                self.assertEqual(s.trend.original.remapped,2)
                self.assertTrue(any(image.read_bytes()))

    def test_late_fault_or_counter_reset_cannot_close_a_verify(self):
        for name,changed in (("log-1",pages(resets=7)[0]), ("log-1",pages(written=1000)[0]),
                             ("log-3",pages(pending=1)[1]), ("log-3",pages(remapped=1)[1]),
                             ("log-4",pages(errors=1)[2]), ("status",threshold())):
            with self.subTest(name=name), disk() as (host,root,image,_,data,issued):
                original = data[name]
                data[name] = lambda calls: original if calls.count(name) < 4 else changed
                with open_order(host,root) as order:
                    s = run(order,prepare(order,"verify",tail=True))
                    self.assertTrue(any(image.read_bytes()))
                    self.assertGreaterEqual(issued.count(name),4)
                    self.assertNotEqual(s.decision().grade,"PASS")
                    self.assertTrue(s.lost or s.concerns)


class Projection(TestCase):
    model = "Example HDD ABCD"
    raw = identify(32,model=model+"-V123",firmware="AB12E007")

    def test_scsi_projection_uses_full_ata_model_in_approval_policy_and_report(self):
        with disk(model=self.model) as (host,root,image,_,data,issued):
            data["identify"] = self.raw
            with open_order(host,root) as order:
                ui = prepare(order,"verify",tail=True)
                self.assertEqual(ui.preview.target.model,self.model+"-V123")
                s = run(order,ui)
                self.assertEqual(s.decision().grade,"PASS")
                control(s,Command.EXIT)
                output = StringIO()
                export_prefix(host.records,s.journal_witness,output,native=order.recorder)
                report = output.getvalue().encode()
                verify_saved_report(host.records,BytesIO(report))
                for label in (b"Native SAT SHA-256",b"AB12E007",b"Example HDD ABCD-V123"):
                    self.assertIn(label,report)
                self.assertNotIn(b"Native SAS",report)
                self.assertNotIn(b"Device VERIFY counter",report)

    def test_recheck_rejects_changed_hidden_suffix_before_smart(self):
        with disk(model=self.model) as (host,root,image,_,data,issued):
            data["identify"] = self.raw
            with open_order(host,root) as order:
                before = len(issued)
                data["identify"] = identify(32,model=self.model+"-X999",firmware="AB12E007")
                with self.assertRaises(PermissionError):
                    order.owner.recheck_device()
                self.assertEqual(issued[before:],["identify"])
                self.assertFalse(order.owner._active)
                self.assertFalse(any(image.read_bytes()))

    def test_replaced_full_identity_sharing_projection_is_not_authority(self):
        for after in (identify(32,model=self.model+"-X999",firmware="AB12E007"),
                      identify(32,model=self.model+"-V123",firmware="CD34E007")):
            with disk(model=self.model) as (host,root,image,_,data,issued):
                data["identify"] = self.raw
                with open_order(host,root) as order:
                    ui = prepare(order,"verify",tail=True)
                    data["identify"] = after
                    with self.assertRaises(PermissionError):
                        order.start(ui,ui.preview)
                    self.assertIsNone(order.session)
                    self.assertFalse(any(image.read_bytes()))

    def test_hidden_array_marker_or_unrelated_model_is_not_a_projection(self):
        for extra in (self.model+" DACSTORE",self.model[:12]+"-other"):
            with disk(model=self.model) as (host,root,image,_,data,issued):
                data["identify"] = identify(32,model=extra)
                with self.assertRaises(PermissionError):
                    with open_order(host,root):
                        self.fail("unverified projection")
                self.assertFalse(any(image.read_bytes()))

    def test_ata_return_registers_are_not_transport_failures(self):
        from disktest.echo import CommandStats
        from dataclasses import replace
        stats = CommandStats()
        reply = sas_wire.Reply(sat.COMMANDS["status"][0],b"",GOOD,2,1,0,0,8,1,0,len(GOOD),1,0)
        stats.observe((reply,))
        self.assertEqual(stats.errors,0)
        self.assertEqual(stats.names["SMART RETURN STATUS"],1)
        stats.observe((replace(reply,sense=GOOD[:-1]),replace(reply,host_status=1)))
        self.assertEqual(stats.errors,2)


class Readiness(TestCase):
    def test_incomplete_or_locked_identity_never_receives_writes_but_frozen_is_not_locked(self):
        from .test_sat import checked
        for offset,mask in ((0,4),(256,7),(256,9)):
            with self.subTest(offset=offset,mask=mask), disk() as (host,root,image,_,data,issued):
                raw = bytearray(data["identify"])
                raw[offset] |= mask
                data["identify"] = checked(raw)
                if mask == 9:
                    with open_order(host,root) as order:
                        self.assertEqual(run(order,prepare(order,"verify")).decision().grade,"PASS")
                else:
                    with self.assertRaises((ValueError,PermissionError)):
                        with open_order(host,root):
                            self.fail("incomplete or locked IDENTIFY reached intake")
                    self.assertEqual(issued,["identify"])
                    self.assertFalse(any(image.read_bytes()))

    def test_a_new_counter_revision_after_writes_is_incomparable(self):
        with disk() as (host,root,image,_,data,issued):
            initial = data["log-3"]
            data["log-3"] = lambda names: initial if names.count("log-3") < 4 else b"\x02\x00"+initial[2:]
            with open_order(host,root) as order:
                s = run(order,prepare(order,"verify"))
                self.assertTrue(any(image.read_bytes()))
                self.assertNotEqual(s.decision().grade,"PASS")


class PeerProtocols(TestCase):
    def test_explicit_malformed_or_conflicting_peer_cannot_fall_back_to_sas(self):
        with private_station() as (host,root,image,opened):
            protocol = root/"class/sas_device/end_device-0:3/target_port_protocols"
            for name in ("smp","sata, ssp","ssp, stp","sata","","n/a","ssp\nsata"):
                with self.subTest(name=name):
                    protocol.write_text(name+"\n")
                    self.assertFalse(host.refresh().rows)
            self.assertFalse(opened)
            protocol.write_text("ssp\n")
            with open_order(host,root) as order:
                self.assertEqual(run(order,prepare(order,"verify")).decision().grade,"PASS")
                self.assertTrue(any(image.read_bytes()))
