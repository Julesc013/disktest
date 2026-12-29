"""W14-01/03/06 · A04–A06/A24/A28. Mixed hosts, fallback and drive selection."""
from unittest import TestCase
from unittest.mock import Mock, patch

from disktest import discovery, linux_view, workshop
from disktest.simulation.host_fixture import ROOT, task, node
from .test_station_mounts import RPC, BUSY
from .test_station_picker import private_station


def service(root, namespace="ns"):
    proc = root/"proc"
    (proc/"self/mountinfo").write_text(ROOT+RPC)
    (proc/"self/root").symlink_to(root)
    task(proc,1,root/"ns")
    (proc/"1/root").symlink_to(root)
    jail = root/"empty"
    jail.mkdir()
    peer = task(proc, 102, root/namespace)
    (peer/"root").symlink_to(jail)
    (peer/"mountinfo").write_bytes(b"")
    return peer


class Observation(TestCase):
    def test_empty_restricted_root_with_full_peer_view_still_checks_every_mount_and_fd(self):
        with private_station() as (host, root, image, opens):
            peer = service(root)
            row, = host.refresh().rows
            self.assertEqual(row.drive.path, "/dev/sda")
            (peer/"fd/7").touch()
            with patch("disktest.linux_owner._raw_device",return_value=("block",(8,0))):
                self.assertFalse(host.refresh().rows)
            (peer/"fd/7").unlink()
            (root/"proc/101/task/101/mountinfo").write_text(ROOT+BUSY)
            self.assertFalse(host.refresh().rows)
            self.assertFalse(opens or any(image.read_bytes()))

    def test_other_namespace_same_root_and_incomplete_full_table_cannot_supply_clearance(self):
        for kind in ("foreign", "same", "self", "other-root"):
            with self.subTest(kind=kind), private_station() as (host,root,image,opens):
                peer = service(root,"ns2" if kind=="foreign" else "ns")
                if kind=="same":
                    (peer/"root").unlink()
                    (peer/"root").symlink_to(root)
                if kind=="self":
                    (root/"proc/self/mountinfo").write_bytes(b"")
                if kind=="other-root":
                    (root/"proc/1/root").unlink()
                    (root/"proc/1/root").symlink_to(root/"empty")
                with self.assertRaisesRegex(ValueError,"mountinfo.*empty"):
                    host.refresh()
                self.assertFalse(opens or any(image.read_bytes()))

    def test_show_source_size_and_specific_error_without_disclosing_input(self):
        with private_station() as (host, root, image, opens):
            table = root/"proc/101/task/101/mountinfo"
            for data,reason in ((b"","empty"),(b"private","newline"),(b"private\x00\n","NUL"),
                                (b"private\xff\n","UTF-8"),(b"x"*((8<<20)+1),"limit")):
                table.write_text(ROOT)
                previous = host.refresh()
                table.write_bytes(data)
                with self.subTest(reason=reason), self.assertRaises(ValueError) as stopped:
                    host.refresh()
                message = str(stopped.exception)
                for term in (str(table),reason,str(len(data)),str(8<<20)):
                    self.assertIn(term,message)
                self.assertNotIn("private",message)
                self.assertFalse(host.routes or host.adapters or host.benches)
                with self.assertRaises(PermissionError):
                    host.select(previous,1)
            self.assertFalse(opens or any(image.read_bytes()))

    def test_optional_empty_identifier_never_identifies_a_peer(self):
        with private_station() as (host,root,image,opens):
            other = node(root,"sdc","8:32",None,55)
            (other/"device").mkdir()
            (other/"device/wwid").write_bytes(b"")
            self.assertIsNone(linux_view._wwid(other))
            self.assertEqual(len(host.refresh().rows),1)
            (other/"device/type").write_text("0\n")
            scsi = root/"class/scsi_device/9:0:1:0"
            scsi.mkdir()
            (scsi/"device").symlink_to(other/"device")
            self.assertFalse(host.refresh().rows)
            self.assertFalse(opens or any(image.read_bytes()))

    def test_complete_three_second_pair_and_expired_pair(self):
        with private_station() as (host, root, image, opens):
            with patch.object(discovery,"monotonic",side_effect=[0,3.1]):
                self.assertEqual(len(host.refresh().rows),1)
            with patch.object(discovery,"monotonic",side_effect=[0,10]):
                with self.assertRaisesRegex(PermissionError,"consistent task"):
                    host.refresh()
            self.assertIsNone(host.picker.current)
            self.assertFalse(host.routes or host.adapters or host.benches)
            self.assertFalse(opens or any(image.read_bytes()))


class DriveChoice(TestCase):
    def test_known_drive_only(self):
        with private_station() as (host, root, image, opens):
            for word in ("SDA","/dev/sda","dev SDA","1",""):
                with self.subTest(word=word), patch.object(workshop,"ask",side_effect=[word,"exit"]), \
                        patch.object(workshop,"say"):
                    self.assertIsNotNone(workshop._pick(host,Mock()))
            for word in ("sd","sdb","/dev/../sda","-1","/tmp/other","/dev/sda1"):
                with self.subTest(word=word), patch.object(workshop,"ask",side_effect=[word,"exit"]), \
                        patch.object(workshop,"say"):
                    self.assertIsNone(workshop._pick(host,Mock()))
            self.assertFalse(opens or any(image.read_bytes()))

    def test_failed_scan_preserves_names_and_enter_retries_without_selecting(self):
        with private_station() as (host,root,image,opens):
            node(root,"nvme0n1","259:0",None,77)
            (root/"proc/101/task/101/mountinfo").write_bytes(b"")
            with patch.object(workshop,"ask",side_effect=["NV","","exit"]), patch.object(workshop,"say") as show, \
                    patch.object(workshop.workflow,"choose",return_value="exit"), patch.object(host,"select") as select:
                self.assertIsNone(workshop._pick(host,Mock()))
            for word in ("/dev/sda","/dev/nvme0n1","mountinfo","empty"):
                self.assertIn(word,str(show.call_args_list))
            select.assert_not_called()
            self.assertFalse(opens or any(image.read_bytes()))
