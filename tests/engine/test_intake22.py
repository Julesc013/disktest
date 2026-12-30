"""W14-01/03/06 · A04–A06/A24. Passive listing before eligibility."""
from unittest import TestCase
from unittest.mock import Mock, patch
from disktest import workshop
from .test_station_picker import private_station
from .test_installed_orders import InstalledOrders as _Entry
from disktest.simulation.host_fixture import ROOT
Entry = _Entry.invoke
del _Entry


class Intake(TestCase):
    def test_missing_designation_lists_drive_and_choice_offers_setup(self):
        with private_station() as (_,root,image,opens):
            host = workshop.Workshop(root/"records", dedicated=True)
            with patch.object(workshop,"ask",side_effect=["1","1","exit"]), patch.object(workshop,"say") as out, \
                    patch.object(workshop.workflow,"confirmation",return_value="1") as confirm:
                chosen = workshop._pick(host,Mock())
            self.assertIn("/dev/sda",str(out.call_args_list[0]))
            self.assertEqual(chosen[0].drive.path,"/dev/sda")
            confirm.assert_called_once()
            self.assertFalse(opens or any(image.read_bytes()))

    def test_show_system_and_mounted_disk_without_eligibility(self):
        with private_station() as (host,root,image,opens):
            (root/"proc/self/mountinfo").write_text(ROOT+"90 31 8:0 / /media/sample rw - ext4 /dev/sda rw\n")
            with patch.object(workshop,"ask",side_effect=["h","exit"]), patch.object(workshop,"say") as out:
                self.assertIsNone(workshop._pick(host,Mock()))
            first,second = [str(c) for c in out.call_args_list[:2]]
            self.assertIn("/dev/sda",first)
            self.assertIn("/media/sample",first)
            self.assertNotIn("/dev/sdb",first)
            self.assertIn("/dev/sdb",second)
            self.assertIn("System",second)
            self.assertFalse(opens or any(image.read_bytes()))

    def test_device_argument_is_only_a_nomination(self):
        for args in [("/dev/sda",),("--device","sda"),("--device=/Dev/SDA",)]:
            code,begin,_,offline,msg = Entry(self,*args)
            begin.assert_called_once_with(dedicated=True,requested="/dev/sda")
            offline.assert_not_called()
        for args in [("--device","../sda"),("--device","sda","--yes"),("--device","/dev/sda1")]:
            _,begin,_,_,_=Entry(self,*args)
            begin.assert_not_called()

    def test_read_only_check_accounts_for_short_read_without_a_grade(self):
        from disktest.drive_list import read_surface
        with patch("os.pread",side_effect=[b"1234",b"5678"]) as read:
            self.assertEqual(read_surface(9,8,lambda *_:None),8)
            self.assertEqual(read.call_args.args,(9,4,4))
        for bad in (b"",OSError("read failed")):
            with patch("os.pread",side_effect=[b"1234",bad]), self.assertRaises(OSError):
                read_surface(9,8,lambda *_:None)


class HiddenPreview(TestCase):
    def test_typed_hidden_drive_does_not_index_the_visible_menu(self):
        from contextlib import nullcontext
        import os
        from disktest import menu

        def commands(*args, preview, **kw):
            preview("sdc")
            yield "sdc"

        with patch.object(menu, "_input", return_value=nullcontext((0,None))), \
                patch.object(menu, "_commands", commands), \
                patch("os.get_terminal_size", return_value=os.terminal_size((80,24))), \
                patch.object(menu, "_redraw"):
            word, panel, _ = menu.drive_panel(lambda *args: [], {"sda":1,"sdb":2,"sdc":3}, 1)
        self.assertEqual(word, "sdc")
        self.assertNotIn("Exit", str(panel))
