"""W14-01/03/06 · A04–A06/A24/A28. Anonymous RPC mounts in a dedicated station."""
from unittest import TestCase
from unittest.mock import Mock, patch

from disktest import workshop
from disktest.linux_view import _uses
from disktest.simulation.host_fixture import ROOT
from .test_station_picker import private_station


RPC = "41 31 0:43 / /run/rpc_pipefs rw,relatime - rpc_pipefs sunrpc rw\n"
NFSD = "42 32 0:51 / /proc/fs/nfsd rw,relatime - nfsd nfsd rw\n"
BUSY = "43 31 8:0 / /media/active rw - ext4 /dev/sda rw\n"


class ServiceMounts(TestCase):
    def test_rpc_services_allow_first_boot_setup_and_selection_without_open(self):
        for services in (RPC, NFSD, RPC+NFSD):
            with self.subTest(services=services), private_station() as (_, root, image, opens):
                for table in (root/"proc").rglob("mountinfo"):
                    table.write_text(ROOT+services)
                host = workshop.Workshop(root/"records", dedicated=True)
                self.assertFalse(host.refresh().rows)
                with patch.object(workshop.workflow, "confirmation", return_value="1"), \
                        patch.object(workshop, "say"):
                    workshop._setup(host, Mock())
                row, _ = host.select(host.refresh(), 1)
                self.assertEqual(row.drive.path, "/dev/sda")
                self.assertFalse(opens)
                self.assertFalse(any(image.read_bytes()))

    def test_later_task_mount_excludes_the_target_after_service_mounts(self):
        with private_station() as (host, root, image, opens):
            table = root/"proc/101/task/101/mountinfo"
            table.write_text(ROOT+RPC+NFSD)
            old = host.refresh()
            self.assertEqual(len(old.rows), 1)
            table.write_text(ROOT+RPC+NFSD+BUSY)
            self.assertFalse(host.refresh().rows)
            with self.assertRaises(PermissionError):
                host.select(old, 1)
            self.assertFalse(opens)
            self.assertFalse(any(image.read_bytes()))

    def test_service_names_are_neither_device_exceptions_nor_record_volumes(self):
        with private_station() as (_, root, *_):
            path = root/"mountinfo"
            for line in (RPC.replace("0:43", "8:0"), NFSD.replace("0:51", "8:0"),
                         RPC.replace(" rpc_pipefs ", " overlay "), RPC.replace(" rpc_pipefs ", " btrfs "),
                         RPC.replace(" rpc_pipefs ", " fuseblk "), RPC.replace(" rpc_pipefs ", " rpc_pipefs.old ")):
                path.write_text(ROOT+line)
                with self.subTest(line=line), self.assertRaisesRegex(PermissionError, "unresolved mounted"):
                    _uses((path,), root/"swaps", (253, 0), {(253, 0), (8, 0)})
            path.write_text(ROOT+RPC+NFSD)
            for dev in ((0, 43), (0, 51)):
                with self.assertRaisesRegex(PermissionError, "evidence directory"):
                    _uses((path,), root/"swaps", dev, {(253, 0)})

    def test_scan_retry_uses_navigation_with_exit_as_the_safe_default(self):
        host = Mock()
        host.refresh.side_effect = OSError("missing mount data")
        with patch.object(workshop.workflow, "choose", side_effect=["refresh", "exit"]) as choose, \
                patch.object(workshop, "ask", return_value="exit") as plain, patch.object(workshop, "say"):
            self.assertIsNone(workshop._pick(host, Mock()))
        plain.assert_not_called()
        choose.assert_called_with("Drive scan", ("refresh", "exit"), "exit", stay=False)
        self.assertEqual(host.refresh.call_count, 2)
        host.select.assert_not_called()
