"""Do not confuse logical block bytes with an additional protection tuple."""
from dataclasses import replace
from io import BytesIO, StringIO
from unittest import TestCase
from unittest.mock import patch
import os

from disktest.controls import Command
from disktest.evidence import replay
from disktest.execution import control
from disktest.sas_wire import identify
from disktest.simulation.direct_fixture import trial
from disktest.simulation.host_fixture import PAGES, SELECTED, rig
from disktest.operator_io import export_prefix, verify_saved_report
from .test_direct_order import launch, prepare, run, step
from .test_workshop_drives import CASES


class Protection(TestCase):
    def test_independent_capacity_inquiry_and_provider_agreement(self):
        inquiry = bytearray(PAGES[0])
        inquiry[5] |= 1
        capacity = bytearray(PAGES[-1])
        for kind, code in ((1,1),(2,3),(3,5)):
            capacity[12] = code
            pages = (bytes(inquiry),)+PAGES[1:-1]+(bytes(capacity),)
            drive = replace(SELECTED,target=replace(SELECTED.target,pi=kind,io_pi=kind))
            self.assertEqual(identify(drive,pages).protection,kind)
            for pi, io in ((0,0),(kind,0),(0,kind),(kind,True)):
                with self.assertRaises((PermissionError, ValueError)):
                    identify(replace(drive,target=replace(drive.target,pi=pi,io_pi=io)),pages)
            for at, value in ((12,7),(12,2),(12,0x80),(13,0x10)):
                wrong = bytearray(capacity)
                wrong[at] = value
                with self.assertRaises((ValueError, PermissionError)):
                    identify(drive, pages[:-1]+(bytes(wrong),))
            with self.assertRaises(ValueError):
                identify(drive,(PAGES[0],)+pages[1:])

    def test_captured_model_and_512e_geometry_run_through_direct_evidence(self):
        # The byte image is scaled. The model, firmware, PI and queue units are retained.
        row = CASES[0]
        with trial(unit=row["logical"],physical=row["physical"],pi=row["pi_type"],io_pi=2,
                   model=row["model"],revision=row["firmware"]) as (order, image, root, *_):
            self.assertEqual(order.drive.target.pi,2)
            self.assertEqual(order.drive.target.io_pi,2)
            self.assertEqual(order.drive.model,row["model"])
            self.assertEqual(order.owner.initial.identity.revision,row["firmware"])
            session = run(order,prepare(order,"verify",tail=True))
            self.assertEqual(session.decision().grade,"PASS")
            self.assertEqual(image.stat().st_size,128*512)
            self.assertTrue(control(session,Command.EXIT))
            report = StringIO()
            export_prefix(root,session.journal_witness,report,native=order.recorder)
            verify_saved_report(root,BytesIO(report.getvalue().encode()))

    def test_partial_write_closes_with_a_verified_incomplete_report(self):
        # A20/A24/A28. Scale each 16 GiB interval to 16 logical blocks.
        # Only the principal workload and closeout are reproduced here.
        for row, command, end in ((CASES[0], Command.SKIP, 64), (CASES[1], Command.FINISH, 80)):
            unit = row["logical"]
            with self.subTest(command=command), trial(
                    unit=unit, physical=row["physical"], blocks=128, window=16*unit,
                    request_bytes=8*unit, pi=row["pi_type"], io_pi=2, model=row["model"],
                    revision=row["firmware"]) as (order, image, root, *_):
                ui = prepare(order, "write")
                s = order.start(ui, ui.preview)
                for name in ("baseline", "write", "flush", "compare") + ("zero",)*4:
                    self.assertEqual(step(order, s), name)
                if command is Command.FINISH:
                    ticket = launch(s)
                    self.assertEqual(ticket.action.span, (64, 80))
                    with order.transfer(ticket, lambda: False) as job:
                        job.poll(s.clock)
                        self.assertFalse(job.settled)
                        self.assertTrue(control(s, Command.INTERRUPT))
                        self.assertTrue(control(s, command))
                        job.poll(s.clock)
                        # Both requests have reported progress. Settlement
                        # still needs the terminal reply on the same ticket.
                        self.assertIs(s.active, ticket)
                        self.assertEqual(s.gaps(), ((64, 128),))
                        job.poll(s.clock)
                        self.assertTrue(job.settled)
                else:
                    self.assertTrue(control(s, Command.INTERRUPT))
                    self.assertTrue(control(s, command, "zero"))
                for name in ("flush", "verify", "post"):
                    self.assertEqual(step(order, s), name)
                self.assertEqual(s.gaps(), ((end, 128),))
                self.assertIsNone(s.decision().grade)
                self.assertTrue(control(s, Command.EXIT))
                check = replay(root, s.journal_witness)
                self.assertTrue(check.verified)
                self.assertEqual(check.history.review.decision, s.decision())
                self.assertEqual(check.history.principal_bytes, end*unit)
                output = StringIO()
                export_prefix(root, s.journal_witness, output, native=order.recorder)
                report = output.getvalue()
                self.assertIn("Written principal  %d bytes" % (end*unit), report)
                self.assertIn("Procedure  incomplete", report)
                self.assertIn("Result  No grade", report)
                self.assertEqual(verify_saved_report(root, BytesIO(report.encode())), "offline")
                inflated = report.replace("Written principal  %d bytes" % (end*unit),
                                          "Written principal  %d bytes" % image.stat().st_size)
                with self.assertRaises(ValueError):
                    verify_saved_report(root, BytesIO(inflated.encode()))

    def test_queue_protection_drift_or_disappearance_removes_existing_choice(self):
        with rig() as (scan, picker, profile, root, disk, *_):
            snapshot = scan()
            path = disk/"device"/"protection_type"
            for new in ("2","4","",None):
                if new is None:
                    path.unlink()
                else:
                    path.write_text(new+"\n")
                self.assertFalse(scan().rows)
                with self.assertRaises(PermissionError):
                    picker.select(snapshot,1)

    def test_mismatched_file_provider_never_submits_data(self):
        for pi, path in ((2,0),(2,1),(0,2),(1,True),(4,4)):
            with self.subTest(pi=pi,path=path), patch.object(os,"pwritev") as write:
                with self.assertRaises((PermissionError, ValueError)):
                    with trial(pi=pi,io_pi=path):
                        self.fail("missing or mismatched protection was accepted")
                write.assert_not_called()


def kernel_mode(root, pi, mode):
    """Match the scsi_disk class link to the selected logical unit."""
    unit = (root/"dev/block/8:0/device").resolve(strict=True)
    (unit/"protection_type").unlink()
    bus = root/"bus/scsi"
    bus.mkdir(parents=True)
    (unit/"subsystem").symlink_to(bus)
    info = unit/"scsi_disk"/unit.name
    info.mkdir(parents=True)
    group = root/"class/scsi_disk"
    group.mkdir()
    (group/unit.name).symlink_to(info)
    (info/"protection_type").write_text("%d\n" % pi)
    if mode is not None:
        (info/"protection_mode").write_text(mode+"\n")
    return info


class HostProtection(TestCase):
    """A08. Linux owns integrity tuples. Real direct calls touch only private files."""

    def test_scsi_disk_mode_and_wire_agree_through_verify_and_final_review(self):
        from disktest import sas_order
        from disktest.evidence import replay
        from .test_station_picker import private_station
        case = CASES[0]
        for kind in (1, 2, 3):
            for prefix in ("dif", "dix"):
                mode = prefix+str(kind)
                with self.subTest(mode=mode), private_station(
                        128, case["logical"], physical=case["physical"], model=case["model"],
                        revision=case["firmware"], wire_pi=kind) as (host,root,image,opened):
                    info = kernel_mode(root, kind, mode)
                    row, station = host.select(host.refresh(), 1)
                    target = row.drive.target
                    self.assertEqual((target.pi,target.io_pi,target.logical,target.physical),
                                     (kind,kind,512,4096))
                    with sas_order.acquire_native(row,root/"leases",host.records,station=station) as order:
                        s = run(order,prepare(order,"verify",tail=True))
                        self.assertEqual((s.decision().grade, opened), ("PASS",["/dev/sda"]))
                        self.assertEqual(image.stat().st_size, 128*512)
                        saved = replay(host.records, s.journal_witness).history
                        self.assertEqual(saved.preview.pi, kind)
                        self.assertEqual(saved.principal_bytes, 128*512)
                        self.assertEqual(saved.review.decision, s.decision())
                        # Even another capable mode is a material change.
                        other = "dif" if prefix == "dix" else "dix"
                        (info/"protection_mode").write_text(other+str(kind)+"\n")
                        self.assertFalse(s.review_binding(s.clock))
                        self.assertIsNone(s.decision().grade)

    def test_type_alone_and_a_route_for_a_different_unit_are_insufficient(self):
        from .test_station_picker import private_station
        for mode in (None, "none", "dix0", "dif1", "dix3", "DIF2", "dif02", "dif2 ", "dif2"):
            with self.subTest(mode=mode), private_station(wire_pi=2) as (host,root,image,opened):
                info = kernel_mode(root, 2, mode)
                if mode == "dif2":
                    link = root/"class/scsi_disk"/info.name
                    link.unlink()
                    info.rename(root/"foreign")
                    link.symlink_to(root/"foreign")
                self.assertFalse(host.refresh().rows)
                self.assertFalse(opened)
                self.assertFalse(any(image.read_bytes()))

    def test_changed_mode_after_selection_or_unrelated_wire_blocks_the_first_request(self):
        from disktest import sas_order
        from .test_station_picker import private_station
        for wire in (0,1,2,3):
            with self.subTest(wire=wire), private_station(wire_pi=wire) as (host,root,image,opened):
                info = kernel_mode(root,2,"dif2")
                row, station = host.select(host.refresh(), 1)
                if wire == 2:
                    (info/"protection_mode").unlink()
                with patch("os.pwritev") as write, patch("os.preadv") as read, \
                        self.assertRaises((ValueError,OSError)), sas_order.acquire_native(
                            row,root/"leases",host.records,station=station):
                    self.fail("unconfirmed integrity path entered order")
                write.assert_not_called()
                read.assert_not_called()
                self.assertEqual(opened, [] if wire == 2 else ["/dev/sda"])
                self.assertFalse(any(image.read_bytes()))

    def test_unprotected_class_is_checked_too_and_must_belong_to_the_unit(self):
        from .test_station_picker import private_station
        for mode in ("none", "dix0", "dif2", "dix3", "bad", None, "foreign", "direct"):
            with self.subTest(mode=mode), private_station() as (host,root,image,opened):
                info = kernel_mode(root, 0, "none" if mode in ("foreign","direct") else mode)
                if mode == "foreign":
                    link = root/"class/scsi_disk"/info.name
                    link.unlink()
                    info.rename(root/"foreign")
                    link.symlink_to(root/"foreign")
                if mode == "direct":
                    (info.parent.parent/"protection_type").write_text("bad\n")
                self.assertEqual(bool(host.refresh().rows), mode in ("none","dix0"))
                self.assertFalse(opened)

    def test_changed_host_attributes_stop_further_writes_and_remove_grade(self):
        from disktest import sas_order
        from .test_station_picker import private_station
        for pi, change in ((0,None),(0,"dif2"),(0,"dix0"),(2,"link"),(2,"type"),(2,"restore")):
            with self.subTest(change=change), private_station(wire_pi=pi) as (host,root,image,opened):
                info = kernel_mode(root, pi, "dif2" if pi else "none")
                row, station = host.select(host.refresh(),1)
                with sas_order.acquire_native(row,root/"leases",host.records,station=station) as order:
                    writes, issue = [], os.pwritev
                    def submit(*args):
                        writes.append(issue(*args))
                        if len(writes) == 1 and change:
                            attr = info/"protection_mode"
                            if change in ("link","type"):
                                if change == "type":
                                    attr = info/"protection_type"
                                attr.rename(root/"foreign")
                                attr.symlink_to(root/"foreign")
                            elif change == "restore":
                                # This regular file retains a changed timestamp. sysfs need not.
                                attr.write_text("none\n")
                                attr.write_text("dif2\n")
                            else:
                                attr.write_text(change+"\n")
                        return writes[-1]
                    with patch.object(os,"pwritev",submit):
                        s = run(order,prepare(order,"verify",tail=True))
                    self.assertIs(s.lost, change is not None)
                    self.assertEqual(s.decision().grade,None if change else "PASS")
                    self.assertEqual(writes,[512] if change else [512,512,len(image.read_bytes())])

    def test_historical_shapes_distinguish_picker_support_from_simulated_grades(self):
        from disktest import workshop
        from .test_ocp_spare import SUPPORTED
        from .test_sas_link import HBA
        from .test_station_picker import bench
        for case in CASES:
            with self.subTest(order=case["case"]), bench(
                    logical=case["logical"],physical=case["physical"],model=case["model"],
                    revision=case["firmware"],ssd=case["media"]=="ssd") as (host,root,disk,image,_):
                # Size is inventory only. No terabyte file or physical target.
                (disk/"size").write_text("%d\n" % (case["size"]//512))
                if case["protocol"] == "ata":
                    (disk/"device/vendor").write_text("ATA\n")
                pi = case["pi_type"]
                if pi is None:
                    # Explicit synthetic control. Even with PI0 established,
                    # the ATA path and independent SSD spare source are absent.
                    kernel_mode(root,0,"none")
                    snapshot = host.refresh()
                    self.assertFalse(snapshot.rows)
                    reason = "SAS SSD spare" if case["media"]=="ssd" else "SAS disk profile"
                    self.assertIn(reason,dict(snapshot.excluded)["/dev/sda"])
                else:
                    info = kernel_mode(root,pi,"dif2")
                    row, _ = host.select(host.refresh(),1)
                    t = row.drive.target
                    self.assertEqual((t.model,t.blocks*t.logical,t.io_pi),(case["model"],case["size"],pi))
                    (info/"protection_mode").write_text("dix0\n")
                    self.assertFalse(host.refresh().rows)
                    (info/"protection_mode").write_text("dif2\n")

                # Explicitly supplied single-path attachment and support hints.
                # Neither the archive nor the picker proves a live spare count.
                if case["protocol"] == "ata":
                    path = root/"class/sas_device/end_device-0:3/target_port_protocols"
                    path.write_text("sata\n")
                if case["media"] == "ssd":
                    (disk/"device/vpd_pg0").write_bytes(SUPPORTED)
                with patch.object(workshop,"LEASES",root/"leases"):
                    managed = workshop.Workshop(root/"records",dedicated=True)
                    self.assertFalse(managed.refresh().rows)
                    workshop.LEASES.mkdir(mode=0o700,exist_ok=True)
                    scope = workshop.LEASES/"initiators"
                    scope.write_text("naa."+HBA+"\n")
                    scope.chmod(0o600)
                    view = managed.refresh()
                    self.assertEqual(len(view.rows),1,view.excluded)
                    row, station = managed.select(view,1)
                    target = row.drive.target
                    self.assertEqual((target.model,target.blocks*target.logical,target.physical,target.io_pi),
                                     (case["model"],case["size"],case["physical"],pi or 0))
                    self.assertEqual(row.drive.transport,"SATA" if case["protocol"]=="ata" else "SAS")
                    self.assertEqual(station.profile.revision,case["firmware"])
                    self.assertIn("read",station.profile.workloads)
                    self.assertEqual("write" in station.profile.workloads,case["media"]=="hdd")
                self.assertFalse(any(image.read_bytes()))
