"""W14-01/03/04 · A04/A11/A20. One already partitioned fake station."""
from contextlib import contextmanager
import errno
import os
import shutil
import struct
from unittest import TestCase
from unittest.mock import patch

from disktest import linux_station, sas_order
from disktest.controls import Command
from disktest.evidence import replay
from disktest.execution import control, run_session
from disktest.model import LayoutState
from disktest.simulation.host_fixture import node
from .test_direct_order import prepare, run, step
from .test_layout_bytes import fixture
from .test_station_picker import private_station


def mbr(unit, kind=0x83, length=51):
    raw = bytearray(128*unit)
    raw[450] = kind
    raw[454:462] = struct.pack("<II", 40, length)
    raw[510:512] = b"\x55\xaa"
    return bytes(raw)


@contextmanager
def incoming(contents, *, children=True, number=1, size=51, response="ok", slots=None, records=None):
    unit = len(contents)//128
    with private_station(128, unit) as (host, root, image, opened):
        if records is not None:
            host.records = records
        disk = (root/"dev"/"block"/"8:0").resolve()
        image.write_bytes(contents)
        if children:
            child = node(root, "sda1", "8:1", None, 3, parent=disk)
            for key, value in (("partition",number), ("start",40*unit//512), ("size",size*unit//512)):
                (child/key).write_text(str(value)+"\n")
        if slots is not None:
            second = node(root,"sda3","8:2",None,3,parent=disk)
            for key,value in (("partition",3),("start",98*unit//512),("size",25*unit//512)):
                (second/key).write_text(str(value)+"\n")
        calls = []
        def remove(fd,slot):
            assert os.path.samestat(os.fstat(fd), image.stat())
            calls.append(image.read_bytes()[510:512])
            if slots is not None:
                slots.append(slot)
                if slot == 3:
                    if response == "second-busy" and slots.count(3) == 1:
                        raise OSError(errno.EBUSY,"second still busy")
                    (root/"dev"/"block"/"8:2").unlink()
                    shutil.rmtree(second)
                    (root/"second-node").unlink()
                    return
            assert slot == number
            if response == "unchanged":
                return
            if response == "busy-changed":
                (child/"size").write_text("16\n")
                raise OSError(errno.EBUSY, "different kernel child")
            if response == "busy" or (response == "once" and len(calls) == 1):
                raise OSError(errno.EBUSY, "still busy")
            (root/"dev"/"block"/"8:1").unlink()
            shutil.rmtree(child)
            (root/"child-node").unlink(missing_ok=True)
            if response == "different":
                node(root, "sda2", "8:2", None, 3, parent=disk)
        with patch.object(linux_station, "remove_partition", remove):
            view = host.refresh()
            if len(view.rows) != 1:
                raise AssertionError(view.excluded)
            row, station = host.select(view, 1)
            with sas_order.acquire_native(row, root/"leases", host.records, station=station) as order:
                yield order, image, calls


class ReceivedPartitions(TestCase):
    def test_each_received_slot_is_confirmed_separately_and_only_the_busy_one_retried(self):
        data = bytearray(mbr(4096))
        struct.pack_into("<B3xII",data,450+2*16,0x83,98,25)
        slots = []
        with incoming(data,response="second-busy",slots=slots) as (order, image, calls):
            ui = prepare(order,"write")
            with patch.object(os,"pwritev",wraps=os.pwritev) as writes:
                s = run(order,ui)
            self.assertEqual(slots,[1,3,3])
            self.assertTrue(s.decision().complete)
            self.assertEqual(s.decision().grade,"PASS")
            self.assertEqual(writes.call_count,2)
            self.assertFalse(s.binding.scope[0].dependants)
            self.assertEqual(order.owner._claimed_scope.dependants,((8,1),(8,2)))

    def test_specific_kernel_request_uses_a_slot_not_a_minor_and_cannot_take_a_file(self):
        import ctypes
        from types import SimpleNamespace
        from stat import S_IFBLK
        from tempfile import TemporaryFile
        with TemporaryFile() as output, patch.object(linux_station.fcntl,"ioctl") as issue:
            with self.assertRaises(PermissionError):
                linux_station.remove_partition(output.fileno(),3)
            with patch.object(os,"fstat",return_value=SimpleNamespace(st_mode=S_IFBLK)):
                for bad in (True, 0, -1, 1<<31, 1.0):
                    with self.assertRaises((ValueError,PermissionError)):
                        linux_station.remove_partition(output.fileno(),bad)
                issue.assert_not_called()
                def inspect(fd,op,arg):
                    self.assertEqual((fd,op),(output.fileno(),0x1269))
                    self.assertEqual((arg.op,arg.flags,arg.datalen),(2,0,152))
                    self.assertEqual(ctypes.string_at(arg.data,152),struct.pack("@qqi",0,0,3)+bytes(132))
                    return 0
                issue.side_effect = inspect
                linux_station.remove_partition(output.fileno(),3)
                issue.assert_called_once()

    def test_whole_write_replaces_confirmed_layout_then_refreshes_only_the_held_disk(self):
        for unit, label, mode in ((512, "gpt", "write"), (4096, "mbr", "verify"),
                                  (4096, "gpt", "verify")):
            data = fixture(unit) if label == "gpt" else mbr(unit)
            with self.subTest(unit=unit, label=label), incoming(data) as (order, image, calls):
                self.assertEqual(order.layout.kind, label)
                self.assertEqual(order.layout.partitions, ((40,91),))
                self.assertNotIn("read", order.workloads)
                ui = prepare(order, mode)
                self.assertEqual(ui.preview.received_layout, LayoutState.LABELLED)
                self.assertTrue(ui.preview.received_fingerprint)
                self.assertEqual(image.read_bytes(), data)
                self.assertFalse(calls)
                session = run(order, ui)
                self.assertEqual(session.decision().grade, "PASS")
                self.assertTrue(session.decision().complete)
                self.assertEqual(len(calls), 1)
                self.assertNotIn(b"\x55\xaa", calls)
                self.assertFalse(session.binding.scope[0].dependants)
                self.assertEqual(replay(order.recorder.directory, session.journal_witness).history.review.decision,
                                 session.decision())

    def test_unrecognised_or_mismatched_maps_never_reach_consent(self):
        bad = bytearray(fixture(4096))
        bad[2*4096+10] ^= 1
        for data, opts in ((mbr(4096), {"number":2}), (fixture(4096), {"size":50}),
                           (fixture(4096), {"children":False}), (bytes(4096*128), {}),
                           (bytes(bad), {}), (mbr(4096,0x0f), {}), (mbr(4096,length=89), {})):
            with self.subTest(options=opts), self.assertRaises(PermissionError), incoming(data, **opts):
                self.fail("ambiguous layout reached consent")

    def test_successful_ioctl_alone_never_clears_child_ownership(self):
        for condition in ("unchanged", "different", "busy-changed"):
            with self.subTest(condition=condition), incoming(fixture(4096),response=condition) as (order, _, calls):
                ui = prepare(order,"write")
                s = run(order,ui)
                self.assertTrue(calls)
                self.assertNotEqual(s.decision().grade, "PASS")
                self.assertFalse(s.decision().complete)
                # A successful return alone cannot replace the last confirmed view.
                self.assertEqual(order.owner.row.scope,order.owner._claimed_scope)
                self.assertEqual(s.binding.scope[0],order.owner._claimed_scope)

    def test_busy_kernel_retries_only_the_confirmed_map_without_repeating_writes(self):
        for response in ("once", "busy"):
            with self.subTest(response=response), incoming(fixture(4096), response=response) as (order, _, calls):
                ui = prepare(order, "write")
                with patch.object(os, "pwritev", wraps=os.pwritev) as writes:
                    run_session(lambda: order.start(ui,ui.preview), submit=order.submit, transfer=order.transfer,
                                show=None, prompt=None, repaint=None, interactive=False,
                                suspend=lambda s: s.lost or len(calls) > 2 or s.sequence > 20)
                s = ui.session
                self.assertFalse(s.lost)
                self.assertEqual(writes.call_count, 2)
                self.assertEqual(len(calls), 2 if response=="once" else 3)
                self.assertEqual(s.decision().complete, response=="once")
                self.assertEqual(s.decision().grade, "PASS" if response=="once" else None)

    def test_short_lived_partition_and_bsg_writers_cannot_disappear_between_dispatches(self):
        for name, mode in (("bsg-node","r+b"), ("child-node","r+b"), ("child-node","rb")):
            with self.subTest(node=name, mode=mode), incoming(mbr(4096)) as (order, image, calls):
                node_path = order.owner._sysfs/name
                if not node_path.exists():
                    node_path.touch()
                ui = prepare(order, "write")
                write = os.pwritev
                def issue(*args):
                    count = write(*args)
                    with node_path.open(mode):
                        pass
                    return count
                with patch.object(os, "pwritev", side_effect=issue) as submitted:
                    result = run(order, ui)
                clean = mode == "rb"
                self.assertEqual(submitted.call_count, 2 if clean else 1)
                self.assertEqual(result.decision().complete, clean)
                self.assertEqual(result.decision().grade, "PASS" if clean else None)
                self.assertEqual(bool(calls), clean)

    def test_end_after_sample_never_rereads_a_half_replaced_layout(self):
        with incoming(fixture(4096)) as (order, image, calls):
            ui = prepare(order,"write")
            s = order.start(ui,ui.preview)
            self.assertEqual(step(order,s), "baseline")
            self.assertEqual(step(order,s), "write")
            self.assertTrue(control(s, Command.END))
            run_session(lambda: s, submit=order.submit, transfer=order.transfer, show=None,
                        prompt=None, repaint=None, interactive=False,
                        suspend=lambda s: s.lost or s.sequence > 15)
            self.assertFalse(calls)
            self.assertNotEqual(s.decision().grade,"PASS")
            self.assertFalse(s.decision().complete)
            self.assertEqual(image.read_bytes()[4096:4104], b"EFI PART")

    def test_removed_partition_descriptor_stays_forbidden_during_and_after_refresh(self):
        from disktest import linux_owner
        for when in ("during", "after", None):
            with self.subTest(when=when), incoming(fixture(4096)) as (order, _, calls):
                ui = prepare(order, "write")
                trigger = order.owner._proc/"101/task/101/fd/99"
                original, device = linux_station.remove_partition, linux_owner._raw_device
                def refresh(fd,slot):
                    original(fd,slot)
                    if when == "during":
                        trigger.touch()
                def inspect(entry):
                    return ("block", (8,1)) if entry.name == "99" else device(entry)
                with patch.object(linux_station, "remove_partition", refresh), \
                        patch.object(linux_owner, "_raw_device", inspect):
                    s = run(order, ui)
                    self.assertEqual(len(calls), 1)
                    if when == "after":
                        self.assertTrue(s.decision().complete)
                        trigger.touch()
                        self.assertFalse(s.review_binding(s.clock))
                    self.assertEqual(s.decision().grade, None if when else "PASS")
                    self.assertEqual(s.lost, bool(when))

    def test_header_changed_after_preview_with_same_geometry_is_never_approved(self):
        data = mbr(4096)
        with incoming(data) as (order, image, calls):
            ui = prepare(order,"write")
            # Simulate a device-side change, with no independent open or host stamp.
            read = os.preadv
            def changed(fd, views, offset):
                n = read(fd, views, offset)
                if fd == order.owner.disk_fd and offset == 0:
                    views[0][440] ^= 1
                return n
            with patch.object(os, "preadv", changed), self.assertRaises(PermissionError):
                order.start(ui, ui.preview)
            self.assertEqual(data, image.read_bytes())
            self.assertFalse(calls)

    def test_removal_confirms_the_child_after_the_journal_reservation(self):
        from disktest import direct_io
        from .test_closing_inventory import change

        for fault in ("clean", "child", "extent", "backing", "mount", "end"):
            with self.subTest(fault=fault), incoming(mbr(512)) as (order, image, removals):
                ui = prepare(order, "write")
                owner = order.owner
                send = direct_io.call
                reserve = owner.journal.require_reservation
                seen = []
                def last_check(*args, **kwargs):
                    result = reserve(*args, **kwargs)
                    if not seen:
                        seen.append(fault)
                        if fault == "end":
                            self.assertTrue(control(ui.session, Command.END))
                        else:
                            change(owner._sysfs, fault)
                    return result
                def issue(function, *args, **kwargs):
                    if function is not direct_io._remove_child:
                        return send(function, *args, **kwargs)
                    with patch.object(owner.journal, "require_reservation", last_check):
                        return send(function, *args, **kwargs)
                with patch.object(direct_io, "call", issue):
                    if fault == "end":
                        s = order.start(ui, ui.preview)
                        run_session(lambda: s, submit=order.submit, transfer=order.transfer, show=None,
                                    prompt=None, repaint=None, interactive=False,
                                    suspend=lambda session: seen or session.lost or session.sequence > 15)
                    else:
                        s = run(order, ui)
                self.assertEqual(seen, [fault])
                self.assertEqual(image.read_bytes(), bytes(128*512))
                clean = fault == "clean"
                state = replay(order.recorder.directory, s.journal_witness)
                self.assertTrue(state.verified)
                self.assertEqual(state.history.review.decision, s.decision())
                self.assertEqual(len(removals), int(clean), s.decision())
                self.assertEqual(s.decision().complete, clean)
                self.assertEqual(s.decision().grade, "PASS" if clean else None)
