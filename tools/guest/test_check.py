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


class GuestSchedule(TestCase):
    def test_default_and_hosted_batches_cover_the_same_boots_once(self):
        from subprocess import run

        def listing(*args):
            result = run(["bash",str(HERE/"boot.sh"),"--list",*args],capture_output=True,
                         text=True,timeout=5)
            self.assertEqual(result.returncode,0,result.stderr)
            return result.stdout.split()

        batches = [listing(name) for name in ("orders","recovery","transport")]
        all_modes = listing()
        self.assertEqual(len(all_modes),38)
        self.assertTrue({"ordersat","ordersatbad"}.issubset(batches[0]))
        self.assertEqual(len(set(all_modes)),len(all_modes))
        self.assertEqual(all_modes,sum(batches,[]))
        self.assertEqual(set(batches[0]),{name for name in all_modes if name.startswith("order")})
        self.assertTrue({"writer","issuer","media","verify"}.issubset(batches[1]))
        self.assertTrue({"history","delayed","terminal","sas","virtio"}.issubset(batches[2]))
        for args in (("unknown",),("orders","extra")):
            self.assertNotEqual(run(["bash",str(HERE/"boot.sh"),"--list",*args],
                                     capture_output=True,timeout=5).returncode,0)


class AtaTranslation(TestCase):
    def test_only_the_status_register_pair_changes_before_intake(self):
        from controller import ata_responses
        from disktest import sat

        clean = ata_responses(False)
        broken = ata_responses(True)
        self.assertEqual(set(clean),{command for command,_ in sat.COMMANDS.values()})
        status = sat.COMMANDS["status"][0]
        self.assertEqual([cdb for cdb in clean if broken[cdb]!=clean[cdb]],[status])
        self.assertFalse(sat.threshold_met(clean[status]))
        with self.assertRaisesRegex(ValueError,"return registers"):
            sat.threshold_met(broken[status])
        for cdb,size in sat.COMMANDS.values():
            if size:
                self.assertEqual(len(clean[cdb]),size)
        drive = SimpleNamespace(transport="SATA",serial="DTGUEST01",model="Example HDD ABCD",
                 target=SimpleNamespace(brand="ATA",identity="naa.5000000000000031",
                                        blocks=65536,logical=512,physical=512))
        ident = sat.identity(drive,"E007",clean[sat.COMMANDS["identify"][0]])
        self.assertEqual(ident.model,"Example HDD ABCD-V123")
        self.assertEqual(sat.self_test(clean[sat.COMMANDS["smart"][0]]),0)
        stats = sat.statistics(tuple(clean[sat.COMMANDS["log-%d"%p][0]] for p in sat.PAGES))
        self.assertEqual((stats.resets,stats.written,stats.pending),(5,123,0))


class RecoveryStation(TestCase):
    def test_interrupted_order_uses_the_managed_station_and_real_capability_discovery(self):
        from unittest.mock import patch
        import verify
        from disktest import workshop

        def inspect(host,leases,mode,**_):
            self.assertEqual(host.dedicated,mode!="transient")
            path = leases/"initiators"
            if host.dedicated:
                self.assertEqual(path.read_bytes(),b"naa.5000000000000011\n")
                self.assertEqual(path.stat().st_mode & 0o777,0o600)
            else:
                self.assertFalse(path.exists())

        for mode in (*verify.FIRMWARE,"writer","transient"):
            with self.subTest(mode=mode),TemporaryDirectory() as folder, \
                    patch.object(workshop,"HOST_RECORDS",Path(folder)/"records"), \
                    patch.object(workshop,"LEASES",Path(folder)/"leases"), \
                    patch.object(verify,"run",inspect):
                verify._exercise(mode)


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
