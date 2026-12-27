"""A04/A09/A12/A18. A whole fictional SAS host, including the generic endpoint."""
from contextlib import contextmanager
import ctypes
from dataclasses import replace
import mmap
import os
from unittest import TestCase
from unittest.mock import patch

from disktest import sas_order, sas_wire
from disktest.simulation.direct_fixture import page as history, trial
from disktest.simulation.host_fixture import rig
from .test_direct_order import prepare, run
from .test_native_order import kernel
from .test_sas_link import BUSY, HBA, PORT, QUIET, SECOND, page, port


ALL = bytes.fromhex("0000000700020305061018")
NO_VERIFY = bytes.fromhex("00000006000203061018")


def inject_media_change(write, fd, offset, unit):
    """Model a device-side change behind the held open description.

    Opening the image a second time would instead trigger immediate loss of
    the local lease. That independent process case lives in test_write_overlap.
    """
    with mmap.mmap(-1, unit) as block:
        block[:] = b"x"*unit
        if write(fd, [block], offset) != unit:
            raise AssertionError("failed to inject a complete changed block")


def connect(root):
    host = root/"devices"/"host0"
    path = host/"port-0:3"
    target = path/"end_device-0:3"
    unit = target/"target0:0:0"/"0:0:0:3"
    unit.parent.mkdir(parents=True)
    original = root/"devices"/unit.name
    original.rename(unit)
    original.symlink_to(unit)
    phy = host/"phy-0:3"
    phy.mkdir()
    (path/phy.name).symlink_to(phy)
    (phy/"port").symlink_to(path)
    for kind, node, values in (("sas_phy",phy,{"phy_identifier":"3","sas_address":"0x"+HBA}),
                               ("sas_port",path,{"num_phys":"1"}),
                               ("sas_device",target,{"sas_address":"0x"+PORT})):
        device = node/kind/node.name
        device.mkdir(parents=True)
        folder = root/"class"/kind
        folder.mkdir()
        (folder/node.name).symlink_to(device)
        for name, value in values.items():
            (device/name).write_text(value+"\n")
    return phy


def peer_node(root, name, number, block):
    # Only the device node and its initial type/number are substituted.
    # Linux still supplies real path-only descriptors and inode notifications.
    expected = {"/dev/bsg/0:0:0:3": ((244, 3), False), "/dev/sda1": ((8, 1), True),
                "/dev/sda3": ((8, 2), True)}
    if expected.get(name) != (number, block):
        raise AssertionError("unexpected peer node %r" % (name,))
    path = root/("second-node" if number==(8,2) else "child-node" if block else "bsg-node")
    path.touch()
    return path, path.lstat()


@contextmanager
def connected(*, issue=None, **options):
    from disktest import linux_station as station
    lease = station.LinuxLease()
    state = {"request-sense":QUIET, "ports":page(port()), "diagnostics":history(), "supported":ALL}
    if issue:
        state.update(issue)
    requests = []
    def claimed(row, leases, records, *, proc, sysfs, station, transport):
        state["phy"] = connect(sysfs)
        state["generic"] = sysfs/"generic"
        state["generic"].touch()
        def submit(fd, header):
            cdb = ctypes.string_at(header.cmdp, header.cmd_len)
            if cdb == bytes.fromhex("4d005900000000100000") and "statistics" in state:
                requests.append("statistics")
                data = state["statistics"]()
                ctypes.memmove(header.dxferp, data, len(data))
                header.resid = header.dxfer_len-len(data)
                return 0
            if cdb == bytes.fromhex("5a081901000000100000"):
                requests.append("phy-control")
                if "phy-control" not in state:
                    header.status, header.resid = 2, header.dxfer_len
                    return 0
                data = state["phy-control"]
                if callable(data):
                    data = data()
                if len(data)>header.dxfer_len or header.dxfer_direction!=-3:
                    raise AssertionError("unexpected MODE SENSE transfer")
                ctypes.memmove(header.dxferp,data,len(data))
                header.resid = header.dxfer_len-len(data)
                return 0
            if cdb == sas_wire.COMMANDS["verify-errors"][0]:
                requests.append("verify-errors")
            for name in ("ports", "request-sense", "diagnostics","supported"):
                if cdb == sas_wire.COMMANDS[name][0]:
                    requests.append(name)
                    data = state[name]
                    if callable(data):
                        data = data()
                    ctypes.memmove(header.dxferp, data, len(data))
                    header.resid = header.dxfer_len-len(data)
                    return 0
            return transport.submit(fd, header)
        return kernel(row, leases, records, proc=proc, sysfs=sysfs, station=station,
                      transport=replace(transport, submit=submit))
    def generic(path, number):
        if str(path) != "/dev/sg0" or number != (21,0):
            raise AssertionError("incorrect command endpoint")
        return os.open(state["generic"], os.O_RDWR)
    def valid(fd, path, number):
        return os.path.samestat(os.fstat(fd), state["generic"].stat())
    with patch.object(station, "_peer_node", peer_node), \
            patch.object(station, "_open_generic", generic), patch.object(station, "_named_generic", valid), \
            patch.object(sas_order, "acquire", claimed), trial(external=lease, **options) as values:
        yield values[0], values[1], lease, state, requests


class LocalStation(TestCase):
    def test_secondary_nodes_must_agree_with_both_device_type_and_host_number(self):
        from pathlib import Path
        import stat
        from tempfile import TemporaryDirectory
        from types import SimpleNamespace
        from disktest import linux_station
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            name = root/"0:0:0:3"
            name.touch()
            link = root/"dev"/"char"/"244:3"
            link.parent.mkdir(parents=True)
            link.symlink_to(name)
            real = os.lstat
            for kind, minor, valid in ((stat.S_IFCHR, 3, True), (stat.S_IFBLK, 3, False),
                                       (stat.S_IFCHR, 4, False)):
                node = SimpleNamespace(st_mode=kind, st_rdev=os.makedev(244, minor))
                def info(path, *args, **kwargs):
                    return node if path is name else real(path, *args, **kwargs)
                with self.subTest(kind=kind, minor=minor), patch.object(os, "lstat", info):
                    if valid:
                        self.assertEqual(linux_station._peer_node(root, name, (244, 3), False), (name, node))
                    else:
                        with self.assertRaises(PermissionError):
                            linux_station._peer_node(root, name, (244, 3), False)

    def test_secondary_command_name_must_survive_until_release(self):
        with connected() as (order, _, lease, state, _):
            path = state["generic"].with_name("bsg-node")
            self.assertTrue(lease.check(order.drive))
            path.unlink()
            path.touch()
            with self.assertRaises(PermissionError):
                lease.check(order.drive)

    def test_exclusive_generic_claim_only_on_the_selected_scsi_node(self):
        from disktest.linux_station import _open_generic
        from types import SimpleNamespace
        import stat
        node = SimpleNamespace(st_mode=stat.S_IFCHR, st_rdev=os.makedev(21, 0))
        with patch("os.lstat",return_value=node), patch("os.open",side_effect=BlockingIOError) as call:
            with self.assertRaises(PermissionError):
                _open_generic("/dev/sg0", (21, 1))
            call.assert_not_called()
            with self.assertRaises(BlockingIOError):
                _open_generic("/dev/sg0",(21, 0))
            flags = call.call_args[0][1]
            self.assertEqual(flags & os.O_ACCMODE, os.O_RDWR)
            for bit in (os.O_EXCL, os.O_NOFOLLOW, os.O_CLOEXEC, os.O_NONBLOCK):
                self.assertTrue(flags & bit)
            self.assertFalse(flags & (os.O_TRUNC | os.O_CREAT))

    def test_real_lease_lifetime_and_current_activity_around_a_complete_order(self):
        with connected(unit=4096) as (order, image, lease, state, requests):
            self.assertTrue(lease.held)
            with self.assertRaises(BlockingIOError), lease.hold(order.drive):
                self.fail("duplicate generic lease")
            self.assertIn("request-sense", requests)
            done = run(order, prepare(order,"verify"))
            self.assertEqual(done.decision().grade, "PASS")
            self.assertTrue(done.decision().complete)
            self.assertEqual(requests.count("request-sense"), requests.count("ports"))
            self.assertGreater(requests.count("ports"), 4)
        self.assertFalse(lease.held)
        with self.assertRaises(PermissionError):
            lease.check(order.drive)

    def test_review_rechecks_all_sas_port_generations_and_activity(self):
        # A returning second initiator can leave the current path intact.
        idle = port(2, SECOND, None, attached=0, rate=1)
        def changed_generation(data):
            return data[:6]+bytes([data[6]+1])+data[7:]
        initial = page(port(), idle)
        for change in ("active", "other", "new-peer", "activity", "history", "missing", "reordered"):
            with self.subTest(change=change), connected(issue={"ports":initial}) as (order, _, _, state, requests):
                s = run(order, prepare(order))
                self.assertTrue(s.decision().complete)
                requests.clear()
                if change == "activity":
                    state["request-sense"] = BUSY
                elif change == "history":
                    from disktest.simulation.direct_fixture import entry
                    state["diagnostics"] = history(entry(0,code=1))
                else:
                    state["ports"] = {
                        "active": page(changed_generation(port()),idle),
                        "other": page(port(),changed_generation(idle)),
                        "new-peer": page(port(),port(2, SECOND)),
                        "missing": page(port()), "reordered":page(idle,port()),
                    }[change]
                self.assertEqual(s.review_binding(s.clock), change == "reordered")
                self.assertIn("ports", requests)
                self.assertEqual(s.decision().grade, "PASS" if change == "reordered" else None)

    def test_second_port_conflict_is_named_before_layout_without_inventing_a_peer(self):
        from tempfile import TemporaryDirectory
        from disktest.diagnostics import recording
        from disktest.preferences import Preferences
        from .test_diagnostics import entries

        # One 6 Gbit/s peer advertising all three initiator protocols.
        live = bytearray(port())
        live[8+6] = 14
        vacant = port(2, SECOND, None, attached=0, rate=8)
        for other,reason in ((vacant,"SAS port 2 reports no device but a 1.5 Gbit/s link"),
                             (port(2, SECOND, "5000aabbcc11eeef"),"Multiple active SAS ports")):
            for pair in ((bytes(live),other),(other,bytes(live))):
                body = page(*pair)
                with self.subTest(reason=reason,order=body[5]), TemporaryDirectory() as root, \
                        patch("disktest.direct_io.initial_layout") as read:
                    with recording(Preferences(debug_directory=root),"station") as trace:
                        with self.assertRaises(PermissionError) as caught, connected(issue={"ports":body}):
                            self.fail("unconfirmed attachment admitted")
                        read.assert_not_called()
                    events = [r for r in entries(trace.path) if r["event"]=="sas-station"]
                    self.assertEqual(str(caught.exception),reason)
                    self.assertEqual([r["reason"] for r in events],[reason])
                    self.assertEqual(events[0]["replies"][1][1],body.hex())

    def test_ambiguous_link_revokes_before_observer_can_fail(self):
        from disktest.evidence import observer
        from unittest.mock import Mock

        with connected() as (order,image,lease,state,requests):
            state["ports"] = page(port(),port(2,SECOND,None,attached=0,rate=8))
            trace = Mock()
            trace.event.side_effect = OSError("diagnostic destination lost")
            token = observer.set(trace)
            try:
                with self.assertRaises(OSError):
                    order.owner.inspect_idle(order.recorder.session)
            finally:
                observer.reset(token)
            trace.event.assert_called_once()
            self.assertFalse(order.owner._active)
            self.assertFalse(any(image.read_bytes()))

    def test_no_layout_read_if_firmware_busy_or_remote_link_disagrees(self):
        from disktest.simulation.direct_fixture import entry
        for issue in ({"request-sense":BUSY},{"diagnostics":history(entry(15,hours=0))},
                      {"ports":page(port(),port(2,SECOND))}, {"ports":page(port(phy=1))},
                      {"ports":page(port(host=SECOND))}, {"ports":page(port(target=SECOND))}):
            with self.subTest(issue=list(issue)), patch("disktest.direct_io.initial_layout") as read:
                with self.assertRaises(PermissionError), connected(issue=issue):
                    self.fail("unconfirmed attachment accepted")
                read.assert_not_called()

    def test_lost_or_changed_command_endpoint_and_host_phy_withdraw_approval(self):
        for change in ("node", "phy", "fd"):
            with self.subTest(change=change), connected() as (order,image,lease,state,requests):
                ui = prepare(order)
                if change == "node":
                    state["generic"].rename(state["generic"].with_suffix(".old"))
                    state["generic"].touch()
                elif change == "phy":
                    phy = state["phy"]
                    (phy/"sas_phy"/phy.name/"sas_address").write_text("0x"+SECOND+"\n")
                else:
                    with state["generic"].open("r+b") as other:
                        os.dup2(other.fileno(),lease.fd,inheritable=False)
                with self.assertRaises(PermissionError):
                    order.begin(ui)
                self.assertFalse(any(image.read_bytes()))

    def test_a_competitor_holding_an_original_lease_file_blocks_all_submission(self):
        import fcntl
        with connected() as (order, image, *_):
            ui = prepare(order, "verify")
            guard = order.owner.binding
            name, fd = guard.locks[0]
            with open(guard.root/name, "r+b") as competitor:
                fcntl.flock(fd, fcntl.LOCK_UN)
                fcntl.flock(competitor, fcntl.LOCK_EX | fcntl.LOCK_NB)
                with self.assertRaises(PermissionError):
                    run(order,ui)
                self.assertFalse(any(image.read_bytes()))

    def test_conflict_during_last_intent_read_denies_bytes_and_firmware(self):
        from disktest.simulation.direct_fixture import Station
        from .test_direct_diagnostic import step, launch, start
        for diagnostic in (False, True):
            for late in (False, True):
                firmware = Station() if diagnostic else None
                with self.subTest(diagnostic=diagnostic,late=late), connected(
                        firmware=firmware) as (order, image, lease, state, requests):
                    if diagnostic:
                        session = start(order,firmware)
                    else:
                        ui = prepare(order)
                        session = order.start(ui,ui.preview)
                    self.assertEqual(step(order,session),"baseline")
                    ticket = launch(session)
                    requests.clear()
                    original = session.check_pending_intent
                    reads = []
                    def check(current):
                        original(current)
                        reads.append(current)
                        if late and ((not diagnostic and len(reads) >= 2) or session._diagnostic is not None):
                            state["ports"] = page(port(),port(2,SECOND))
                    with patch.object(session, "check_pending_intent", check):
                        if diagnostic:
                            poll = order.submit(ticket,session.clock)
                            self.assertEqual(len(firmware.commands), int(not late))
                            if poll:
                                self.assertFalse(late)
                        else:
                            with order.transfer(ticket,lambda:False) as job:
                                requests.clear()
                                reads.clear()
                                job.poll(session.clock)
                                self.assertGreaterEqual(len(reads),2)
                            self.assertEqual(any(image.read_bytes()), not late)
                    if late:
                        self.assertIsNone(session.decision().grade)

    def test_evidence_origin_survives_close_and_cannot_change_at_consent(self):
        from io import BytesIO, StringIO
        from disktest.controls import Command
        from disktest.execution import control
        from disktest.report import export_prefix, verify_saved_report
        from disktest.sas_order import _Owned
        with connected() as (order,image,*_):
            ui = prepare(order)
            with patch.object(_Owned,"physical_evidence",return_value=True):
                with self.assertRaises(PermissionError):
                    order.start(ui,ui.preview)
            self.assertFalse(any(image.read_bytes()))
        for physical in (False,True):
            with self.subTest(physical=physical), connected() as (order, image, *_):
                # Inject only the provenance decision. No device is opened.
                self.assertFalse(order.owner.physical_evidence())
                with patch.object(_Owned,"physical_evidence",return_value=physical):
                    s = run(order,prepare(order))
                self.assertTrue(control(s,Command.EXIT))
                folder = order.recorder.directory
                out = StringIO()
                export_prefix(folder,s.journal_witness,out,native=order.recorder)
                data = out.getvalue().encode()
                self.assertEqual(b"Fictional target" in data,not physical)
                self.assertEqual(b"OFFLINE" in data,not physical)
                self.assertEqual(b"Linux SAS" in data,physical)
                verify_saved_report(folder,BytesIO(data))
                from .test_retained_report import replay
                verified = replay(folder.parent,folder,data)
                self.assertEqual(verified.returncode,0,verified.stderr)
                self.assertIn(b"Linux SAS" if physical else b"offline",verified.stdout)
                self.assertEqual(b"offline" in verified.stdout,not physical)
                fake = data.replace(b"Linux SAS",b"OFFLINE") if physical else data.replace(b"OFFLINE",b"Linux SAS")
                with self.assertRaises(ValueError):
                    verify_saved_report(folder,BytesIO(fake))
                changed = replay(folder.parent,folder,fake)
                self.assertEqual(changed.returncode,3)
                self.assertIn(b"Report verification",changed.stderr)
                self.assertNotIn(b"Rehearsal",changed.stderr)
                if physical:
                    (folder/"sas.jsonl").rename(folder/"renamed")
                    with self.assertRaises(ValueError):
                        export_prefix(folder,s.journal_witness,StringIO())

    def test_one_dispatch_gate_and_a_closing_link_check_per_write_request(self):
        from disktest import linux_owner
        from .test_direct_order import launch, step
        for peer in ("remote","local",None):
            with self.subTest(peer=peer), connected() as (order, image, _, state, requests):
                ui = prepare(order)
                session = order.start(ui,ui.preview)
                step(order,session)
                ticket = launch(session)
                with order.transfer(ticket,lambda:False) as job:
                    requests.clear()
                    submit = sas_wire._submit
                    def change(fd, header):
                        result = submit(fd,header)
                        if requests[-1:] == ["request-sense"]:
                            if peer == "remote":
                                state["ports"] = page(port(),port(2,SECOND))
                            elif peer == "local":
                                (order.owner._proc/"101/task/101/fd/99").touch()
                        return result
                    def foreign(path):
                        return ("char",(21,0)) if path.name == "99" else None
                    with patch.object(linux_owner,"_visible",wraps=linux_owner._visible) as scans, \
                            patch.object(linux_owner,"_raw_device",side_effect=foreign), \
                            patch.object(order.owner,"check_dispatch",wraps=order.owner.check_dispatch) as gates, \
                            patch.object(session.binding,"observe",wraps=session.binding.observe) as views, \
                            patch.object(sas_wire,"_submit",change):
                        job.poll(session.clock)
                    self.assertEqual(any(image.read_bytes()),not peer)
                    observation = ["diagnostics","request-sense","ports"]
                    self.assertEqual(requests,observation if peer else observation*2)
                    if not peer:
                        # The short link and activity check after the last
                        # control poll must not add another host walk.
                        self.assertEqual(gates.call_count,1)
                        self.assertEqual(views.call_count,2)
                        self.assertEqual(scans.call_count,3*views.call_count)

    def test_only_declared_absence_can_remove_the_device_verify_counter(self):
        from io import StringIO
        from disktest.report import export_prefix
        for support in (ALL,NO_VERIFY):
            with self.subTest(support=support),connected(issue={"supported":support}) as (order,image,_,state,issued):
                s = run(order,prepare(order,"verify"))
                self.assertEqual(s.decision().grade,"PASS")
                self.assertEqual(s.surface.coverage.count("compared"),order.drive.target.blocks)
                # Three measurements (intake, baseline and post) plus
                # capability checks at approval and final PASS review.
                self.assertEqual(issued.count("supported"),5)
                self.assertEqual(issued.count("verify-errors"),3 if support==ALL else 0)
                output = StringIO()
                export_prefix(order.recorder.directory,s.journal_witness,output,native=order.recorder)
                self.assertIn("Device VERIFY counter  "+("available" if support==ALL else "unsupported"),output.getvalue())

    def test_lost_declared_page_or_bad_directory_never_earns_credit(self):
        for body in (ALL[:-1], ALL+b"x", bytes.fromhex("00000006000302061018"),
                     bytes.fromhex("00000006000202061018"),bytes.fromhex("000000050002061018"),
                     bytes.fromhex("000000050002030610")):
            with self.subTest(body=body), self.assertRaises((PermissionError,ValueError)), connected(
                    issue={"supported":body}):
                self.fail("accepted uncertain health scope")
        for first,last in ((ALL,NO_VERIFY),(NO_VERIFY,ALL)):
            with connected(issue={"supported":first}) as (order,image,_,state,issued):
                ui = prepare(order)
                state["supported"] = last
                try:
                    result = run(order,ui)
                except PermissionError:
                    self.assertIsNone(ui.session)
                else:
                    self.assertIsNone(result.decision().grade)
                self.assertFalse(any(image.read_bytes()))

    def test_idle_batch_is_recoverable_once_with_exact_repeats_and_changes(self):
        from tempfile import TemporaryDirectory
        from disktest.diagnostics import recording
        from disktest.preferences import Preferences
        from .test_diagnostics import entries
        with TemporaryDirectory() as root, connected() as (order,image,lease,state,issued):
            with recording(Preferences(debug_directory=root),"station") as trace:
                for _ in range(5):
                    order.owner.inspect_idle(order.recorder.session)
                state["request-sense"] = BUSY
                with self.assertRaises(PermissionError):
                    order.owner.inspect_idle(order.recorder.session)
                self.assertEqual(sum(trace.commands.names.values()),18)
                self.assertFalse(order.owner._active)
            rows = entries(trace.path)
        batches = [r for r in rows if r["event"]=="activity"]
        self.assertEqual([r["witness"]["idle"] for r in batches],[True,False])
        self.assertEqual([r["station"][0][1] for r in batches],[QUIET.hex(),BUSY.hex()])
        self.assertEqual(batches[0]["reply"][1],history().hex())
        self.assertEqual([(r["source"],r["additional"],r["last_ordinal"])
                          for r in rows if r["event"]=="activity-repeat"],[(2,4,6)])
        self.assertEqual(rows[-1]["dropped"],0)
        # Busy firmware withdrew the original claim. Use a separate order to
        # retain the independent port-disagreement and partial trace control.
        with TemporaryDirectory() as root, connected() as (order,_,_,state,_):
            with recording(Preferences(debug_directory=root),"station") as trace:
                state["ports"] = page(port(host=SECOND))
                with self.assertRaises(PermissionError):
                    order.owner.inspect_idle(order.recorder.session)
            rows = entries(trace.path)
        adverse, = [r for r in rows if r["event"]=="sas-station"]
        self.assertEqual(adverse["replies"][1][1],state["ports"].hex())
        self.assertEqual(adverse["history"][1],history().hex())
        self.assertEqual(rows[-1]["dropped"],0)

    def test_numbered_empty_history_does_not_hide_an_active_or_mixed_tail(self):
        from disktest.simulation.direct_fixture import entry
        from disktest.sas_activity import results
        empty = bytes(16)
        prior = entry(0)
        def indexed(*rows):
            return history(*rows,*([empty]*(20-len(rows))))
        for page10 in (indexed(),indexed(prior)):
            self.assertEqual(len(results(page10)),int(page10==indexed(prior)))
            with connected(issue={"diagnostics":page10}) as (order,image,*_):
                self.assertEqual(run(order,prepare(order,"read")).decision().grade,"PASS")
        for page10 in (indexed(empty,prior),indexed(empty,entry(15,hours=0)),
                       indexed(empty,empty[:-1]+b"X"), history(empty),
                       indexed()[:-20]+bytes(20),indexed()[:24]+indexed()[4:24]+indexed()[44:]):
            self.assertIsNone(results(page10))
            with self.assertRaises(PermissionError),connected(issue={"diagnostics":page10}):
                self.fail("malformed history was used for approval")

    def test_transient_namespaces_are_inspected_but_do_not_belong_to_the_drive(self):
        from disktest.simulation.host_fixture import task, ROOT
        from .test_direct_order import launch, step
        for change in ("join","leave","move","busy","hidden","own"):
            with self.subTest(change=change),connected() as (order,image,*_):
                ui = prepare(order)
                s = order.start(ui,ui.preview)
                step(order,s)
                ticket = launch(s)
                with order.transfer(ticket,lambda:False) as job:
                    proc = order.owner._proc
                    ns = proc.parent/"different"
                    ns.touch()
                    if change == "leave":
                        (proc/"101").rename(proc.parent/"exited")
                    elif change in ("move","own"):
                        link = (proc/"self" if change=="own" else proc/"101/task/101")/"ns/mnt"
                        link.unlink()
                        os.link(ns,link)
                    else:
                        other = task(proc,102,ns)
                        if change == "busy":
                            (other/"mountinfo").write_text(ROOT+"65 31 8:0 / /target rw - ext4 /dev/sda rw\n")
                        elif change == "hidden":
                            (other/"mountinfo").unlink()
                    job.poll(s.clock)
                self.assertEqual(any(image.read_bytes()),change in ("join","leave","move"))

    def test_reexport_cannot_witness_an_edited_or_missing_raw_acquisition(self):
        from io import BytesIO, StringIO
        import json
        from disktest.controls import Command
        from disktest.execution import control
        from disktest.report import export_prefix, verify_saved_report
        from disktest.sas_order import _Owned
        for physical in (True,False):
            with self.subTest(physical=physical),connected() as (order,image,*_):
                with patch.object(_Owned,"physical_evidence",return_value=physical):
                    s = run(order,prepare(order,"verify"))
                self.assertTrue(control(s,Command.EXIT))
                folder = order.recorder.directory
                original = StringIO()
                export_prefix(folder,s.journal_witness,original,native=order.recorder)
                output = StringIO()
                export_prefix(folder,s.journal_witness,output)
                self.assertEqual(original.getvalue(),output.getvalue())
                self.assertIn("Result  PASS",output.getvalue())
                path = folder/"sas.jsonl"
                source = path.read_bytes()
                for pos in (-1,0,1,None):
                    if pos is None:
                        path.unlink()
                    else:
                        lines = source.splitlines()
                        data = json.loads(lines[pos])
                        if pos == -1:
                            self.assertIs(data["event"]["idle"],True)
                            data["event"]["idle"] = False
                        else:
                            data["replies"][0][-2] += 1
                        lines[pos] = json.dumps(data,sort_keys=True,separators=(",",":")).encode()
                        path.write_bytes(b"\n".join(lines)+b"\n")
                    with self.assertRaises((ValueError,PermissionError)):
                        verify_saved_report(folder,BytesIO(original.getvalue().encode()))
                    rejected = StringIO()
                    with self.assertRaises((ValueError,PermissionError)):
                        export_prefix(folder,s.journal_witness,rejected)
                    self.assertEqual(rejected.getvalue(),"")


class LostAtLaunch(TestCase):
    """The durable denial and its assessment must reach the operator together."""
    def test_mount_before_or_after_the_launch_gate_closes_with_one_verified_loss(self):
        from io import BytesIO, StringIO
        from disktest import evidence, execution, workflow
        from disktest.report import verified_review, export_prefix, verify_saved_report
        from disktest.simulation.direct_fixture import Station
        from disktest.simulation.host_fixture import ROOT
        for mode,method in (("smart","short-self-test"),("write","write"),("read","read")):
            for point in ("before","after","stable"):
                station = Station()
                with self.subTest(mode=mode,point=point), connected(
                        firmware=station if mode=="smart" else None) as (order,image,*_):
                    ui = prepare(order,mode)
                    if mode=="smart":
                        ui.edit(short_self_test=True)
                        station.read_session = lambda:order.session
                    send = sas_wire._submit
                    def command(fd,header):
                        cmd = ctypes.string_at(header.cmdp,header.cmd_len)
                        if mode=="smart" and cmd==sas_wire.COMMANDS["diagnostics"][0]:
                            return station.submit(cmd,header)
                        return send(fd,header)

                    with patch.object(sas_wire,"_submit",command):
                        s = order.start(ui,ui.preview)
                        original = s._check_dispatch
                        records = order.recorder.directory
                        attempts = []
                        def gate(ticket,now):
                            if ticket.action.method!=method or attempts:
                                return original(ticket,now)
                            attempts.append(ticket.sequence)
                            if point!="before":
                                original(ticket,now)
                            if point!="stable":
                                (records.parent/"proc/101/task/101/mountinfo").write_text(
                                    ROOT+"34 31 8:0 / /mnt rw - ext4 /dev/sda rw\n")
                            if point=="before":
                                original(ticket,now)
                        with patch.object(s,"_check_dispatch",gate), patch.object(
                                os,"pwritev",wraps=os.pwritev) as writes:
                            self.assertTrue(workflow.run(ui,True,order))
                    self.assertEqual(len(attempts),1)
                    result = evidence.replay(records,s.journal_witness)
                    self.assertTrue(result.verified)
                    self.assertFalse(result.history.outstanding or result.history.unresolved)
                    self.assertIsNone(s.active)
                    self.assertIsNone(s._diagnostic)
                    reason,pending = verified_review(records,s)
                    self.assertIsNone(pending)
                    lost = point!="stable"
                    self.assertIs(s.lost,lost)
                    if lost:
                        self.assertTrue(reason)
                        self.assertIsNone(s.decision().grade)
                        self.assertFalse(writes.call_count or station.commands or any(image.read_bytes()))
                        self.assertEqual([r.effect for r in result.synced if isinstance(r,evidence.Settlement)],
                                         [] if mode=="read" else ["absent"])
                        self.assertEqual([r.method for r in result.synced if getattr(r,"method",None)=="custody"],
                                         ["custody"])
                    else:
                        self.assertIsNone(reason)
                        self.assertEqual(s.decision().grade,"PASS")
                        # Exit performs a fresh history observation. Keep the
                        # firmware that executed these self-tests attached.
                        with patch.object(sas_wire, "_submit", command):
                            self.assertTrue(execution.control(s,execution.Command.EXIT))
                        self.assertFalse(s.lost)
                    out = StringIO()
                    export_prefix(records,s.journal_witness,out,native=order.recorder)
                    verify_saved_report(records,BytesIO(out.getvalue().encode()),incomplete=lost)

    def test_unrelated_permission_error_is_not_an_orderly_withdrawal(self):
        from disktest import workflow
        with connected() as (order,*_):
            ui = prepare(order,"write")
            s = order.start(ui,ui.preview)
            with patch.object(s,"launch",side_effect=PermissionError("unrelated")):
                with self.assertRaisesRegex(PermissionError,"unrelated"):
                    workflow.run(ui,True,order)
