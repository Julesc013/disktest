"""A01–04/A09/A12–20. Exercise the Linux entry with every device call substituted."""
from contextlib import contextmanager
from dataclasses import replace
import os
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from disktest import linux_owner, linux_view, sas_order, sas_wire
from disktest.evidence import replay
from disktest.simulation.direct_fixture import External, trial
from .test_direct_order import prepare, run


class Lease(External):
    held = False
    busy = False

    @contextmanager
    def hold(self, drive):
        if self.held:
            raise BlockingIOError("occupied")
        self.held = True
        try:
            yield self
        finally:
            self.held = False

    def check(self, drive):
        if not self.held:
            raise AssertionError("operation outside independent custody")
        return super().check(drive)

    def observe_activity(self, *args):
        event = super().observe_activity(*args)
        return replace(event, idle=False) if self.busy else event


@contextmanager
def kernel(row, leases, records, *, proc, sysfs, station, transport):
    """No real /sys, /proc, block node, disk ioctl or SCSI submission."""
    def opened(drive, flags):
        if drive is not row.drive or flags != os.O_RDWR | os.O_DIRECT:
            raise AssertionError("wrong access")
        if not station.exclusion.held:
            raise AssertionError("opened before the lease")
        return transport.open(drive)

    with patch.object(linux_owner, "require_host"), \
            patch.object(linux_owner, "_open_node", side_effect=opened), \
            patch.object(linux_view, "opened_disk", transport.opened_disk), \
            patch.object(linux_view, "backing_device", transport.backing_device), \
            patch.object(sas_wire, "_submit", transport.submit), \
            patch.object(sas_order, "SYSFS", sysfs, create=True), \
            patch.object(sas_order, "PROC", proc, create=True):
        with sas_order.acquire_native(row, leases, records, station=station) as order:
            yield order


class LinuxEntry(TestCase):
    def test_real_descriptor_interfaces_share_the_image_order_without_image_authority(self):
        for mode in ("read", "write", "verify"):
            with self.subTest(mode=mode), patch.object(sas_order, "acquire", kernel):
                domain = Lease()
                with trial(external=domain, unit=4096, request_bytes=8192) as (order, image, records, *rest):
                    self.assertIsNone(order.owner.host_access)
                    self.assertTrue(domain.held)
                    with TemporaryDirectory() as d:
                        fd = os.open(d, os.O_DIRECTORY)
                        try:
                            order.pin_outputs((fd,))
                            ui = prepare(order, mode, tail=True)
                            self.assertFalse(any(image.read_bytes()))
                            session = run(order, ui)
                            self.assertTrue(session.decision().complete)
                            self.assertEqual(session.decision().grade, "PASS")
                            result = replay(records, session.journal_witness)
                            self.assertEqual(result.history.review.decision, session.decision())
                            self.assertEqual(result.history.principal_bytes, 0 if mode=="read" else image.stat().st_size)
                            self.assertEqual(result.history.sample_bytes, 8192)
                        finally:
                            os.close(fd)
                self.assertFalse(domain.held)
                self.assertFalse(order.owner._active)

    def test_no_live_exclusion_or_unverified_protection_cannot_even_open(self):
        with patch.object(sas_order, "acquire", kernel):
            for observer, pi in ((External(), 0), (Lease(), 2)):
                with self.subTest(protection=pi), self.assertRaises(PermissionError), \
                        trial(external=observer, pi=pi, io_pi=pi):
                    self.fail("a synthetic assertion or unverified protection reached an order")

    def test_lease_loss_before_start_cannot_reuse_a_witnessed_preview(self):
        lease = Lease()
        with patch.object(sas_order, "acquire", kernel), trial(external=lease) as (order, image, *_):
            ui = prepare(order)
            lease.live = False
            with self.assertRaises(PermissionError):
                order.start(ui, ui.preview)
            self.assertFalse(any(image.read_bytes()))
            self.assertIsNone(ui.session)
        self.assertFalse(lease.held)

    def test_firmware_conflict_after_inspection_prevents_the_write(self):
        lease = Lease()
        with patch.object(sas_order, "acquire", kernel), trial(external=lease) as (order, image, *_):
            ui = prepare(order)
            lease.busy = True
            s = run(order, ui)
            self.assertTrue(s.lost)
            self.assertIsNone(s.decision().grade)
            self.assertFalse(any(image.read_bytes()))
