"""W14-01/03/04/06. Selection with no model catalogue and no physical disk."""
from contextlib import contextmanager
from dataclasses import replace
from unittest import TestCase
from unittest.mock import patch

from disktest import sas_order, linux_view
from disktest.model import LayoutObservation, LayoutState, Order
from disktest.policy import plan
from disktest.simulation.host_fixture import rig
from .test_linux_station import connect


@contextmanager
def bench(**kwargs):
    from disktest.workshop import Workshop
    with rig(**kwargs) as (_, _, _, root, disk, image, peer):
        phy = connect(root)
        with patch.object(sas_order,"SYSFS",root), patch.object(sas_order,"PROC",root/"proc"):
            yield Workshop(root/"records"), root, disk, image, phy


class Selection(TestCase):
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
            self.assertEqual(setup.checkpoint,1<<30)
            target = row.drive.target
            layout = LayoutObservation(target, LayoutState.BLANK)
            candidate = plan(target, Order(None,"HPE",True,long_step="verify",tail_sample=True),
                             setup.rules,layout=layout)
            self.assertIsNone(candidate.transfer)
            count = candidate.procedure.evidence_records(target.blocks,candidate.surface,setup.checkpoint//512)
            self.assertGreater(count,52000)
            self.assertLess(setup.segments,100)
            with TemporaryDirectory() as tmp, new_journal(tmp,segments=setup.segments) as journal:
                journal.check_capacity(count)

    def test_new_initiator_after_display_cannot_replace_the_selected_peer(self):
        with bench() as (host,root,disk,image,phy):
            view = host.refresh()
            (phy/"sas_phy"/phy.name/"sas_address").write_text("0x5000aabbcc110000\n")
            with self.assertRaises(PermissionError):
                host.select(view,1)
            self.assertFalse(any(image.read_bytes()))
