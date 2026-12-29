"""W14-03/04 · A04/A05/A11/A14/A20/A28. The closing sweep can block."""
import os
from unittest import TestCase
from unittest.mock import patch

from disktest import direct_io, linux_owner, linux_view
from disktest.evidence import replay
from disktest.simulation.host_fixture import ROOT, station, task
from .test_direct_order import prepare, run
from .test_received_partitions import incoming, mbr


def change(root, fault):
    disk = (root/"dev/block/8:0").resolve()
    if fault == "mount":
        (root/"proc/101/task/101/mountinfo").write_text(
            ROOT+"67 31 8:1 / /new rw - ext4 /dev/sda1 rw\n")
    elif fault == "extent":
        (disk/"sda1/size").write_text("1\n")
    elif fault == "child":
        child = disk/"sda1"
        child.rename(root/"old-child")
        child.mkdir()
        for entry in (root/"old-child").iterdir():
            entry.rename(child/entry.name)
    elif fault == "backing":
        (root/"dev/block/8:16/diskseq").write_text("113\n")
    elif fault == "parent":
        (disk/"diskseq").write_text("99\n")
    elif fault != "clean":
        raise AssertionError(fault)


class ClosingInventory(TestCase):
    def test_late_change_revokes_the_inspection(self):
        for fault in ("clean", "mount", "extent", "child", "backing", "parent"):
            with self.subTest(fault=fault), station() as (acquire, root, *_), acquire() as lease:
                original, calls = lease._inventory, []
                def closing():
                    value = original()
                    calls.append(1)
                    if len(calls) == 2:
                        change(root, fault)
                    return value
                with patch.object(lease, "_inventory", closing):
                    if fault == "clean":
                        lease.check()
                    else:
                        with self.assertRaises(PermissionError):
                            lease.check()
                self.assertEqual(len(calls), 2)
                if fault != "clean":
                    with self.assertRaises(PermissionError):
                        lease.check()

    def test_confirming_mount_read_cannot_hide_a_new_user(self):
        for at in (1, 2):
            for fault in ("clean", "descriptor", "namespace", "new-mount"):
                with self.subTest(at=at, fault=fault), station() as (acquire, root, _, peer, *_), acquire() as lease:
                    read, calls = linux_view._uses, []
                    def use(*args):
                        calls.append(1)
                        if len(calls) == at:
                            if fault == "descriptor":
                                (peer/"fd/14").touch()
                            elif fault == "new-mount":
                                late = task(root/"proc", 301, root/"ns")
                                (late/"mountinfo").write_text(ROOT+"67 31 8:1 / /late rw - ext4 /dev/sda1 rw\n")
                            elif fault == "namespace":
                                current = root/"proc/self/ns/mnt"
                                current.unlink()
                                os.link(root/"ns2", current)
                        return read(*args)
                    with patch.object(linux_view, "_uses", use), \
                            patch.object(linux_owner, "_raw_device", return_value=("block", (8, 1))):
                        if fault == "clean":
                            lease.check()
                            self.assertEqual(len(calls), 3)
                        else:
                            with self.assertRaises(PermissionError):
                                lease.check()
                            self.assertFalse(lease._active)
                    self.assertGreaterEqual(len(calls), at)

    def test_closing_inventory_precedes_first_write_and_child_removal(self):
        for when in ("sample", "cleanup"):
            for fault in ("clean", "mount", "child", "backing"):
                with self.subTest(when=when, fault=fault):
                    self.order(when, fault)

    def test_departure_during_final_mount_read_discards_even_matching_walks(self):
        for finish in (1.999, 2.0, 7.999, 8.0, 8.01):
            with self.subTest(finish=finish), station() as (acquire, root, *_), acquire() as lease:
                read, calls = linux_view._uses, []
                def retire(*args):
                    calls.append(1)
                    if len(calls) == 3:
                        (root/"proc/101").rename(root/"departed")
                    return read(*args)
                with patch.object(linux_view, "_uses", retire), \
                        patch.object(linux_owner, "monotonic", side_effect=[0.0, min(7.9, finish-0.01), finish]):
                    if finish < 8.0:
                        lease.check()
                    else:
                        with self.assertRaisesRegex(PermissionError, "consistent task"):
                            lease.check()
                        self.assertFalse(lease._active)
                self.assertEqual(len(calls), 6)

    def test_last_task_walk_cannot_hide_a_replacement_or_mount(self):
        for when in ("sample", "cleanup"):
            for fault in ("clean", "mount", "extent", "child", "backing"):
                with self.subTest(when=when, fault=fault):
                    self.order(when, fault, "_tasks", 3)

    def order(self, when, fault, observe="_inventory", sweep=2):
        data = mbr(4096)
        with incoming(data) as (order, image, removals):
            ui = prepare(order, "write")
            owner = order.owner
            call, inventory = direct_io.call, getattr(owner, observe)
            chosen = os.pwritev if when == "sample" else direct_io._remove_child
            seen, issued = [], []
            def closing(*args):
                value = inventory(*args)
                seen.append(1)
                if len(seen) == sweep:
                    change(owner._sysfs, fault)
                return value
            def submit(function, *args, **options):
                if function is not chosen or seen:
                    return call(function, *args, **options)
                def record(*values):
                    issued.append(1)
                    return function(*values)
                with patch.object(owner, observe, closing):
                    return call(record, *args, **options)
            with patch.object(direct_io, "call", submit):
                s = run(order, ui)
            self.assertGreaterEqual(len(seen), sweep)
            clean = fault == "clean"
            state = replay(order.recorder.directory, s.journal_witness)
            self.assertTrue(state.verified)
            self.assertEqual(len(issued), int(clean), (s.decision(), state.history.review))
            self.assertEqual(len(removals), int(clean))
            if not clean and when == "sample":
                self.assertEqual(image.read_bytes(), data)
            self.assertEqual(s.decision().grade, "PASS" if clean else None)
            self.assertEqual(s.decision().complete, clean)
            self.assertEqual(state.history.review.decision, s.decision())
