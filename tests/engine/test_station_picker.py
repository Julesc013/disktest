"""W14-01/03/04/06. Selection with no model catalogue and no physical disk."""
from contextlib import contextmanager
import os
from unittest import TestCase
from unittest.mock import patch

from disktest import sas_order
from disktest.model import LayoutObservation, LayoutState, Order
from disktest.policy import plan
from disktest.simulation.host_fixture import rig
from .test_linux_station import ALL, connect, peer_node


@contextmanager
def bench(**kwargs):
    from disktest.workshop import Workshop
    with rig(**kwargs) as (_, _, _, root, disk, image, peer):
        phy = connect(root)
        with patch.object(sas_order,"SYSFS",root), patch.object(sas_order,"PROC",root/"proc"):
            yield Workshop(root/"records"), root, disk, image, phy


class Selection(TestCase):
    def test_an_unrelated_partitioned_virtual_device_does_not_exclude_the_host(self):
        from disktest.simulation.host_fixture import node, depend
        with bench() as (host, root, disk, *_):
            virtual = node(root, "loop0", "7:0", None, 7)
            node(root, "loop0p1", "259:7", None, 7, parent=virtual)
            row, = host.refresh().rows
            self.assertEqual(row.drive.path, "/dev/sda")
            depend(virtual, disk)
            view = host.refresh()
            self.assertFalse(view.rows)
            self.assertIn("holder", dict(view.excluded)["/dev/sda"])

    def test_fresh_profile_and_preflight_without_a_firmware_catalogue(self):
        for logical in (512, 1024, 2048, 4096, 8192, 65536):
            with self.subTest(logical=logical), bench(logical=logical, model="New model") as (host, *_):
                view = host.refresh()
                row, = view.rows
                self.assertEqual(row.drive.target.logical,logical)
                selected, station = host.select(view,1)
                self.assertIs(selected,row)
                self.assertEqual(station.profile.model,"New model")
                later = host.refresh()
                with self.assertRaises(PermissionError):
                    host.select(view,1)
                self.assertIs(host.select(later,1)[0],later.rows[0])

    def test_unknown_foreign_or_busy_devices_have_a_reason_but_no_number(self):
        for issue in ("zoned","no-link","pi","array","ssd","unusual","occupied"):
            with self.subTest(issue=issue), bench(ssd=issue=="ssd") as (host,root,disk,image,phy):
                if issue == "no-link":
                    (phy/"port").unlink()
                elif issue == "occupied":
                    (disk/"ro").write_text("1\n")
                else:
                    updates = {"zoned":("queue/zoned","host-aware"), "pi":("device/protection_type","2"),
                               "array":("device/vendor","EMC"), "unusual":("queue/logical_block_size","114")}
                    if issue in updates:
                        key, value = updates[issue]
                        (disk/key).write_text(value+"\n")
                view = host.refresh()
                self.assertEqual(view.rows,())
                self.assertTrue(dict(view.excluded)["/dev/sda"])
                with self.assertRaises(PermissionError):
                    host.select(view,"/dev/sda")

    def test_large_verify_reservation_is_based_on_coverage_not_request_count(self):
        from disktest.evidence import new_journal
        from tempfile import TemporaryDirectory
        with bench() as (host,root,disk,image,phy):
            size = 14*10**12
            (disk/"size").write_text(str(size//512)+"\n")
            row, setup = host.select(host.refresh(),1)
            self.assertEqual(setup.checkpoint,13<<30)
            target = row.drive.target
            layout = LayoutObservation(target, LayoutState.BLANK)
            candidate = plan(target, Order(None,"HPE",True,long_step="verify",tail_sample=True),
                             setup.rules,layout=layout)
            self.assertIsNone(candidate.transfer)
            count = candidate.procedure.evidence_records(target.blocks,candidate.surface,setup.checkpoint//512)
            original = candidate.procedure.evidence_records(target.blocks,candidate.surface,(1<<30)//512)
            self.assertGreater(original,52000)
            self.assertEqual(count,4028)
            self.assertLess(count,original//12)
            self.assertLess(setup.evidence_bytes,100<<20)
            with TemporaryDirectory() as tmp, new_journal(tmp,limit=setup.evidence_bytes,reserve=True,grow=True) as journal:
                journal.check_capacity(count)

    def test_new_initiator_after_display_cannot_replace_the_selected_peer(self):
        with bench() as (host,root,disk,image,phy):
            view = host.refresh()
            (phy/"sas_phy"/phy.name/"sas_address").write_text("0x5000aabbcc110000\n")
            with self.assertRaises(PermissionError):
                host.select(view,1)
            self.assertFalse(any(image.read_bytes()))

@contextmanager
def private_station(blocks=32, unit=512, *, image_blocks=None, wire_pi=0, physical=None,
                    model=None, revision="E007"):
    """Keep the picker, class data and native owner. Substitute only the host and drive."""
    import ctypes
    from dataclasses import replace
    from disktest import linux_station, linux_owner, linux_view, sas_wire, workshop
    from disktest.simulation.direct_fixture import fixture, page as history, reply
    from .test_sas_link import port, page, QUIET
    values = fixture()
    values.update({name:reply(name,value) for name,value in (
        ("supported",ALL),("diagnostics",history()),("ports",page(port())),("request-sense",QUIET))})
    inquiry = bytearray(values["inquiry"].payload)
    if wire_pi:
        inquiry[5] |= 1
    if model:
        inquiry[16:36] = ("%-16s%-4s" % (model, revision)).encode("ascii")
    values["inquiry"] = reply("inquiry", bytes(inquiry))
    flags = (0, 1, 3, 5)[wire_pi]
    exponent = ((physical or unit)//unit).bit_length()-1
    values["capacity"] = reply("capacity", (blocks-1).to_bytes(8,"big") + unit.to_bytes(4,"big")
                               + bytes([flags, exponent]) + bytes(18))
    bodies = {value.command:value.payload for value in values.values()}
    from disktest.simulation import host_fixture
    with patch.object(host_fixture,"_probe",wraps=host_fixture._probe) as probe, \
            bench(blocks=image_blocks or blocks, logical=unit, physical=physical, model=model,
                  revision=revision, direct=True) as (host,root,disk,image,phy):
        # A two-ended surrogate translates high addresses in the test harness.
        # The opened descriptor must still match the original private file.
        geometry = linux_view.opened_disk
        if image_blocks is not None:
            (disk/"size").write_text(str(blocks*unit//512)+"\n")
        def represented(fd,path):
            real = geometry(fd,path)
            return replace(real,size=blocks*unit)
        generic = root/"generic"
        generic.touch()
        opened = []
        def submit(fd, header):
            data = bodies[ctypes.string_at(header.cmdp,header.cmd_len)]
            assert os.path.samestat(os.fstat(fd),image.stat())
            ctypes.memmove(header.dxferp,data,len(data))
            header.resid = header.dxfer_len-len(data)
            return 0
        def open_disk(drive, flags):
            assert flags == os.O_RDWR|os.O_DIRECT
            assert probe.called and probe.call_args[0]==(root,drive.target.logical), "unproven image alignment"
            opened.append(drive.path)
            return os.open(image,flags)
        with patch.object(workshop,"LEASES",root/"leases"), patch.object(linux_owner,"require_host"), \
                patch.object(linux_view,"opened_disk",represented if image_blocks is not None else geometry), \
                patch.object(linux_station,"_peer_node", peer_node), \
            patch.object(linux_station,"_open_generic", lambda *_:os.open(generic,os.O_RDWR)), \
                patch.object(linux_station,"_named_generic",lambda fd,*_:os.path.samestat(os.fstat(fd),generic.stat())), \
                patch.object(linux_owner,"_open_node",open_disk),patch.object(sas_wire,"_submit",submit):
            yield host,root,image,opened


_MANAGED = ("managed-sat-read","managed-pi2-write","recovery-verify")
_SEPARATE = ("separate-verify","sat-verify","lost-report","lost-log",*_MANAGED)
_FINISHED = ("verify","replace-verify","site-read","pi2-verify","replace-pi2-verify",*_SEPARATE)


def _operator(branch):
    """The interface is real. The fake kernel never sees a physical device."""
    from pathlib import Path
    from disktest import workshop
    from disktest.diagnostics import recording
    from disktest.preferences import Preferences
    folder = Path.cwd()
    defaults = Preferences(debug_directory=str(folder/"debug"), state_directory=str(folder/"orders"),
                           recording="verbose",log_directory=str(folder),
                           long_step="smart" if branch.startswith("replace") else "verify")
    if branch.startswith("site-"):
        import json
        template = json.loads(workshop._TEMPLATE)
        template["rules"] = [dict(id="no-sweep-write", enabled=True, when={"drive.media":["hdd"]},
                                  forbid=["principal_write"])]
        # The launcher runs one isolated program per scenario.
        workshop._TEMPLATE = json.dumps(template).encode()
    if branch in _SEPARATE:
        from .test_sat_order import disk
        from .test_diagnostics import entries
        from disktest import preferences
        from disktest.operator_io import verify_saved_report
        model = "Example HDD ABCD-001"
        mode = branch.rsplit("-",1)[-1] if branch in _MANAGED else "verify"
        defaults = Preferences(debug_directory=str(folder/"debug"), state_directory=str(folder/"user-state"),
                               log_directory=str(folder/"logs"),report_directory=str(folder/"reports"),
                               recording="verbose",long_step=mode)
        provider = (disk(model=model) if "sat-" in branch
                    else private_station(wire_pi=2 if "pi2" in branch else 0))
        # All program inputs and control are real terminal keystrokes.
        with patch.object(preferences,"current",return_value=defaults), \
                patch.object(workshop,"HOST_RECORDS",folder/"host"), provider as (_,root,image,*_):
            if branch in _MANAGED:
                import errno
                from disktest import linux_station, sas_wire
                from .test_sas_link import HBA
                from .test_sas_protection import kernel_mode
                if branch == "recovery-verify":
                    from .test_station_recovery import service
                    peer = service(root,"ns2")
                    (folder/"peer-table").symlink_to(peer/"mountinfo")
                if "pi2" in branch:
                    kernel_mode(root,2,"dif2")
                workshop.LEASES.mkdir(mode=0o700,exist_ok=True)
                scope = workshop.LEASES/"initiators"
                scope.write_text("naa."+HBA+"\n")
                scope.chmod(0o600)
                observe = sas_wire._observe
                def probe(owner,name,*args,**kw):
                    if name=="diagnostic-support":
                        raise OSError(errno.EOPNOTSUPP,"unsupported optional command")
                    return observe(owner,name,*args,**kw)
                with patch.object(linux_station,"_protect_devices") as guard, \
                        patch.object(sas_wire,"_observe",probe):
                    assert workshop.supervised(dedicated=True) == 0
                    guard.assert_called_once()
                if mode == "verify":
                    locator = image.read_bytes()[512:540]
                else:
                    assert image.read_bytes() == (b"\xa5"*512+bytes(31*512) if mode=="read" else bytes(32*512))
            else:
                assert workshop.supervised() == 0
                assert any(image.read_bytes())
        assert not (folder/"user-state").exists()
        job, = (folder/"host").iterdir()
        assert (job/"sas.jsonl").is_file()
        if branch=="recovery-verify":
            assert locator == b"DiskTest-v2\0"+bytes.fromhex(job.name)
        log, = (folder/"logs").glob("*.log.txt")
        if branch == "lost-log":
            assert log.read_text() == "unrelated"
        else:
            activity = {"verify":"Compare surface","read":"Read surface","write":"Write zeros"}[mode]
            assert activity in log.read_text() and job.name in log.name
            if "pi2" in branch:
                assert "PI type 2" in log.read_text()
        if "sat-" in branch:
            assert "Example-HDD-ABCD-001" in log.name
            assert "Device Statistics" in log.read_text() and "SMART RETURN STATUS" in log.read_text()
        if branch == "lost-report":
            assert not list((folder/"reports").iterdir()) and not list((folder/"old").iterdir())
        else:
            report, = (folder/"reports").glob("*.report.txt")
            with report.open("rb") as source:
                verify_saved_report(job,source)
        debug, = (folder/"debug").glob("session-*")
        rows = entries(debug)
        events = [r["event"] for r in rows]
        if branch == "recovery-verify":
            refusal, = (r for r in rows if r["event"]=="picker-refused")
            assert refusal["attempt"]==1 and refusal["reason"]=="scan-incomplete"
            milestones = ("scan-failed","picker-refused","scan-complete","selected","acquired","saved-report","close")
            assert [event for event in events if event in milestones] == list(milestones), events
        assert ("recording-unavailable" in events) == (branch == "lost-log")
        assert ("saved-report" in events) == (branch != "lost-report")
        assert ("report-unavailable" in events) == (branch == "lost-report")
        assert rows[0]["id"] == job.name
        assert rows[-1]["event"] == "close" and rows[-1]["code"] == 0
        assert rows[-1]["dropped"] == 0 and any(r["event"]=="activity" for r in rows)
        print("Closed and checked",flush=True)
        return
    protected = "pi2" in branch
    with private_station(wire_pi=2 if protected else 0) as (_,root,image,opened), recording(defaults,"guided") as trace:
        if protected:
            from .test_sas_protection import kernel_mode
            kernel_mode(root,2,"dif2")
        result = workshop.foreground(defaults,trace)
        assert result == 0
        assert len(opened) == int(branch not in ("exit","replace-exit"))
        for saved in (any(image.read_bytes()),bool(list(folder.glob("*.log.txt")))):
            assert saved == (branch in _FINISHED)
        if branch in _FINISHED:
            log, = folder.glob("*.log.txt")
            if protected:
                assert "PI type 2" in log.read_text()
                assert "Compare surface" in log.read_text()
            if branch == "site-read":
                assert "no-sweep-write" in log.read_text()
                assert "Read surface" in log.read_text()
                assert "Write pattern" not in log.read_text()
                assert defaults.long_step == "verify"
            identifier = log.name[:-len(".log.txt")].rsplit("-",1)[1]
            assert trace.path.name.startswith("session-"+identifier+".")
            assert (folder/"orders"/identifier/"sas.jsonl").is_file()
        if branch.startswith("replace"):
            assert defaults.long_step == "smart"
        trace.code = result
    print("Closed and checked",flush=True)


class Operator(TestCase):
    def test_real_picker_refresh_hidden_drives_decline_and_complete_verify(self):
        self.exercise(branch for branch in ("exit","decline","replace-exit","site-exit",*_FINISHED)
                      if branch not in _MANAGED)

    def test_managed_sat_read_and_sas_protected_write(self):
        self.exercise(_MANAGED)

    def exercise(self,branches):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from . import measure_terminals
        for branch in branches:
            with self.subTest(branch=branch), TemporaryDirectory() as tmp:
                program = Path(tmp,"run_station.py")
                program.write_text("import sys\nsys.path.insert(0,%r)\n"
                    "from tests.engine.test_station_picker import _operator\n_operator(%r)\n" %
                    (str(Path(__file__).resolve().parents[2]),branch))
                with patch.object(measure_terminals,"SCRIPT",program), patch.dict(os.environ, TERM="xterm-256color"):
                    t = measure_terminals.Terminal(tmp,1)
                try:
                    t.resize(80)
                    before = t.expect(b"Select drive")
                    if branch == "recovery-verify":
                        from disktest.simulation.host_fixture import ROOT
                        self.assertIn(b"empty file",before)
                        t.send(b"sda\n")
                        t.expect(b"Select drive")
                        Path(tmp,"peer-table").write_text(ROOT)
                    else:
                        t.send(b"hidden\n")
                        self.assertNotIn(b"/dev/sdb",before)
                        details = t.expect(b"Select drive")
                        self.assertIn(b"Unavailable drives",details)
                        self.assertNotIn(b"/dev/sdb",details)
                    t.send(b"refresh\n")
                    t.expect(b"Select drive")
                    t.send(b"exit\n" if branch=="exit" else b"1\n")
                    if branch.startswith("replace"):
                        t.expect(b"Unavailable")
                        t.expect(b"Use instead")
                        t.expect(b"Exit")
                        t.send(b"\n" if branch=="replace-exit" else b"verify\n")
                    if branch not in ("exit","replace-exit"):
                        if "pi2" in branch:
                            t.expect(b"Linux dif2")
                        self.assertNotIn(b"Use instead", t.expect(b"Quality Order"))
                        t.send(b"\n")
                        t.expect(b"Brand on order")
                        t.send(b"\n")
                        if branch.startswith("site-"):
                            t.expect(b"no-sweep-write")
                            t.expect(b"Use instead")
                            t.expect(b"Exit")
                            t.send(b"read\n" if branch=="site-read" else b"\n")
                    if branch not in ("exit","replace-exit","site-exit"):
                        t.expect(b"Start or change")
                        t.expect(b"Exit")
                        if branch in _SEPARATE:
                            t.send(b"c\n")
                            t.expect(b"Apply")
                            t.send(b"\x1b[B"*4 + b"\x1b[C\x1b[B\n")
                            t.expect(b"Start or change")
                            t.expect(b"Exit")
                        t.send(b"exit\n" if branch=="decline" else b"\x1b[D\n")
                    if branch in _FINISHED:
                        t.expect(b"Review action")
                        if branch == "lost-log":
                            log, = Path(tmp,"logs").glob("*.log.txt")
                            log.rename(Path(tmp,"old-log"))
                            log.write_text("unrelated")
                        if branch == "lost-report":
                            Path(tmp,"reports").rename(Path(tmp,"old"))
                            Path(tmp,"reports").mkdir(mode=0o700)
                        t.send(b"\x04")
                        if branch == "lost-report":
                            self.assertNotIn(b"Saved report", t.expect(b"Report unavailable"))
                    t.expect(b"Closed and checked")
                except (OSError,AssertionError) as error:
                    self.fail((error,t.pending[-800:]))
                finally:
                    t.close()

class Neighbours(TestCase):
    def test_optical_drive_missing_vpd_is_not_a_second_unknown_disk(self):
        import errno
        from disktest import linux_view
        from disktest.simulation.host_fixture import node
        for kind in (5,0):
            with self.subTest(kind=kind),bench() as (host,root,*_):
                other = node(root,"sr0" if kind==5 else "sdc","11:0",None,57)
                source = other/"device"
                source.mkdir()
                (source/"type").write_text(str(kind)+"\n")
                endpoint = root/"class/scsi_device/1:0:0:0"
                endpoint.mkdir()
                (endpoint/"device").symlink_to(source)
                read = linux_view._read
                def no_vpd(path,*a):
                    if path.name=="wwid" and path.parent.resolve()==source:
                        raise OSError(errno.ENXIO,"no identifier")
                    return read(path,*a)
                with patch.object(linux_view,"_read",no_vpd):
                    result = host.refresh()
                    self.assertEqual(len(result.rows),int(kind==5))
                    if kind == 0:
                        self.assertTrue(dict(result.excluded)["/dev/sda"])

    def test_desktop_mount_types_and_unresolved_backing_are_distinguished(self):
        from disktest.simulation.host_fixture import ROOT
        for fs,dev in (("fuse.portal","0:43"),("fuse.gvfsd-fuse","0:43"),("nfs4","0:43"),
                       ("fuseblk","8:0"),("fuse.portal","8:0"),("btrfs","0:43"),("overlay","0:43")):
            with self.subTest(fs=fs,dev=dev),bench() as (host,root,*_):
                table = root/"proc/101/task/101/mountinfo"
                table.write_text(ROOT+"49 31 "+dev+" / /mnt/other rw - "+fs+" test rw\n")
                if dev=="0:43" and fs.startswith(("fuse.","nfs")):
                    self.assertEqual(len(host.refresh().rows),1)
                else:
                    with self.assertRaises(PermissionError) as raised:
                        host.refresh()
                    self.assertIn(fs,str(raised.exception))
                    self.assertIn("/mnt/other",str(raised.exception))

    def test_uid_zero_must_see_the_host_users_and_processes(self):
        from pathlib import Path
        from types import SimpleNamespace
        from disktest import workshop
        for changed in ("self/ns/pid","self/ns/user","1/ns/pid","1/ns/user","missing","uid",None):
            with self.subTest(changed=changed):
                def namespace(path):
                    name = str(path.relative_to(sas_order.PROC))
                    self.assertIn(name,("self/ns/pid","self/ns/user","1/ns/pid","1/ns/user"))
                    if changed=="missing":
                        raise FileNotFoundError
                    inode = 4026531836 if path.name=="pid" else 4026531837
                    return SimpleNamespace(st_ino=inode+int(changed==name),st_dev=4)
                with patch.object(os,"geteuid",return_value=int(changed=="uid")), \
                        patch.object(Path,"stat",namespace):
                    if changed is None:
                        workshop._require_host()
                    else:
                        with self.assertRaises(OSError):
                            workshop._require_host()
