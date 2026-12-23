"""W14-01/03/04 · A04/A11/A20. One already partitioned fake station."""
from contextlib import contextmanager
import errno
import os
import shutil
import struct
from unittest import TestCase
from unittest.mock import patch

from disktest import linux_station, sas_order
from disktest.evidence import replay
from disktest.model import LayoutState
from disktest.simulation.host_fixture import node
from .test_direct_order import prepare, run
from .test_layout_bytes import fixture
from .test_station_picker import private_station


def mbr(unit, kind=0x83, length=51):
    raw = bytearray(128*unit)
    raw[450] = kind
    raw[454:462] = struct.pack("<II", 40, length)
    raw[510:512] = b"\x55\xaa"
    return bytes(raw)


@contextmanager
def incoming(contents, *, children=True, number=1, size=51, response="ok"):
    unit = len(contents)//128
    with private_station(128, unit) as (host, root, image, opened):
        disk = (root/"dev"/"block"/"8:0").resolve()
        image.write_bytes(contents)
        if children:
            child = node(root, "sda1", "8:1", None, 3, parent=disk)
            for key, value in (("partition",number), ("start",40*unit//512), ("size",size*unit//512)):
                (child/key).write_text(str(value)+"\n")
        calls = []
        def rescan(fd):
            assert os.path.samestat(os.fstat(fd), image.stat())
            calls.append(image.read_bytes()[510:512])
            if response == "unchanged":
                return
            if response == "busy":
                raise OSError(errno.EBUSY, "still busy")
            (root/"dev"/"block"/"8:1").unlink()
            shutil.rmtree(child)
            if response == "different":
                node(root, "sda2", "8:2", None, 3, parent=disk)
        with patch.object(linux_station, "reread_partitions", rescan):
            view = host.refresh()
            if len(view.rows) != 1:
                raise AssertionError(view.excluded)
            row, station = host.select(view, 1)
            with sas_order.acquire_native(row, root/"leases", host.records, station=station) as order:
                yield order, image, calls


class ReceivedPartitions(TestCase):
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
        for condition in ("unchanged", "different", "busy"):
            with self.subTest(condition=condition), incoming(fixture(4096),response=condition) as (order, _, calls):
                ui = prepare(order,"write")
                s = run(order,ui)
                self.assertTrue(calls)
                self.assertNotEqual(s.decision().grade, "PASS")
                self.assertFalse(s.decision().complete)

    def test_removed_partition_descriptor_stays_forbidden_during_and_after_refresh(self):
        from disktest import linux_owner
        for when in ("during", "after", None):
            with self.subTest(when=when), incoming(fixture(4096)) as (order, _, calls):
                ui = prepare(order, "write")
                trigger = order.owner._proc/"101/task/101/fd/99"
                original, device = linux_station.reread_partitions, linux_owner._raw_device
                def refresh(fd):
                    original(fd)
                    if when == "during":
                        trigger.touch()
                def inspect(entry):
                    return ("block", (8,1)) if entry.name == "99" else device(entry)
                with patch.object(linux_station, "reread_partitions", refresh), \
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
