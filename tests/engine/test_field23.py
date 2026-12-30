"""W14-03/04 A04 A09. Reconstruct the RC22 inspection without site identifiers."""
from types import SimpleNamespace as NS
from unittest import TestCase
from disktest import sas_link
from disktest.linux_station import LinuxLease
from .test_sas_link import page, port, PORT, SECOND, BUSY

HOST = "5000111122223331"
LIVE = "5000111122223332"


class Field(TestCase):
    def test_fixed_sense_tail_and_idle_power(self):
        for raw in ("70000000000000280000000000000000000000008009010600000001bdc7000000000020380000000101000000000000",
                    "7000000000000018000000005e01310000000000183100000000000000000000"):
            frame = bytes.fromhex(raw)
            self.assertTrue(sas_link.quiet(frame))
            for bad in (frame[:-1], BUSY, frame[:15]+b"\x80"+frame[16:], frame[:12]+b"\x04\x09"+frame[14:]):
                self.assertFalse(sas_link.quiet(bad))

    def test_single_attached_cable_and_pinned_live_peer(self):
        lease = LinuxLease(dedicated=True)
        lease.route = NS(peer=("naa."+PORT, "naa."+HOST, 3))
        lease.drive = NS(controller="mpt2sas")
        lease.owner = NS(initial=NS(identity=NS(unit_id="naa.5000000000004444")))
        def sample(host=LIVE,second=None,phy=2):
            data = page(port(host=host,phy=phy),port(2,SECOND,second,attached=int(bool(second)),rate=10 if second else 0))
            return lease._link(lambda name:NS(clean=True,payload=data))[1]
        with self.assertRaises((PermissionError,ValueError)):
            sample()
        lease.confirm_cable = lambda *args: True
        lease.port_map = sample()
        self.assertEqual(sample(),lease.port_map)
        for kwargs in (dict(host=HOST),dict(phy=1),dict(second=HOST)):
            with self.assertRaises((PermissionError,ValueError)):
                sample(**kwargs)
