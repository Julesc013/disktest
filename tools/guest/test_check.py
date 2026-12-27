"""A04/A08/A11. Exercise the guest's access monitor with ordinary files only."""
from contextlib import ExitStack
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase, main

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1]/"source")]
import check


class AccessMonitor(TestCase):
    def test_guest_monitors_the_partition_command_peer_and_records(self):
        for change in ("clean", "child", "bsg", "directory"):
            with self.subTest(change=change), TemporaryDirectory() as d, ExitStack() as held:
                root = Path(d)
                disk, sg, child, bsg = (root/name for name in ("disk","sg","part","bsg"))
                for node in (disk,sg,child,bsg):
                    node.touch()
                folder = root/"records"
                folder.mkdir()
                block, generic = (held.enter_context(path.open("rb")).fileno() for path in (disk,sg))
                scope = SimpleNamespace(dependants=((8,1),))
                watch, owned = check.monitor(held, block, generic, scope, child, bsg, folder)
                self.assertEqual(owned[:2], (block,generic))
                self.assertEqual(len(owned), 4)
                for fd, path in zip(owned[2:], (child,bsg)):
                    self.assertTrue(os.path.samestat(os.fstat(fd),path.stat()))
                    self.assertFalse(os.get_inheritable(fd))
                child.read_bytes()
                (folder/"receipt").write_bytes(b"kept")
                watch.check()
                if change == "clean":
                    continue
                if change == "child":
                    child.write_bytes(b"changed")
                elif change == "bsg":
                    bsg.read_bytes()
                else:
                    folder.rename(root/"away")
                    (root/"away").rename(folder)
                with self.assertRaises(PermissionError):
                    watch.check()


if __name__ == "__main__":
    main()
