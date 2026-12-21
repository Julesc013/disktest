"""W14-03 · A04–A06. A second spelling or lost transport ID cannot create custody."""
from dataclasses import replace
from unittest import TestCase

from .test_linux_view import host, node, TARGET
from disktest.binding import guard
from disktest.topology import admit


class OpenedIdentity(TestCase):
    def test_a_second_sysfs_answer_cannot_disagree_with_the_selected_wwid(self):
        with host() as (observe, root, disk, *_):
            path = disk/"device"/"wwid"
            path.parent.mkdir()
            path.write_text(TARGET.identity+"\n")
            with guard(root, observe) as held:
                held.check(TARGET)
                path.write_text("naa.5000123456789abc\n")
                with self.assertRaises(PermissionError):
                    held.check(TARGET)

    def test_hex_alias_on_another_path_or_under_the_record_directory(self):
        with host() as (observe, root, disk, *_):
            alias = node(root, "sdc", "8:32", "naa.5000ABCD00000008", 100)
            (disk/"wwid").write_text("naa.5000abcd00000007\n")
            drive = replace(observe.drive, target=replace(TARGET, identity="naa.5000abcd00000007"))
            observe = replace(observe, drive=drive)
            with guard(root, observe) as held:
                held.check(drive.target)
                (alias/"wwid").write_text("naa.5000ABCD00000007\n")
                with self.assertRaises(PermissionError):
                    admit(observe().graph, drive.device)
                (alias/"wwid").write_text("naa.5000ABCD00000008\n")
                (root/"devices"/"sdb"/"wwid").write_text("naa.5000ABCD00000007\n")
                with self.assertRaises(PermissionError):
                    held.check(drive.target)

    def test_copying_an_observation_cannot_make_its_handle_an_executor(self):
        with host() as (observe, root, *_):
            with guard(root, lambda: replace(observe(), observation_only=False)) as held:
                held.check(TARGET)
                with self.assertRaises(PermissionError):
                    held.bind(object())
