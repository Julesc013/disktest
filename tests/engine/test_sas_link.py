"""W14-03/04 · A04/A09/A12/A18. Independent SAS link and sense bytes."""
from unittest import TestCase

from disktest.simulation.host_fixture import PORT

HBA = "5000aabbcc11eeee"
SECOND = "5000aabbcc112235"
QUIET = bytes.fromhex("700000000000000a") + bytes(10)
BUSY = bytes.fromhex("700002000000000a00000000040900804000")


def port(number=1, target=PORT, host=HBA, *, attached=1, rate=10, phy=3, events=0):
    # SAS protocol specific port parameter. One phy, 52 + 12n bytes.
    data = bytearray(52 + events*12)
    data[1] = number-1
    data[3:8] = bytes((len(data)-4, attached << 4, rate, 8 if host else 0, 0))
    data[8:16] = bytes.fromhex(target)
    if host:
        data[16:24] = bytes.fromhex(host)
        data[24] = phy
    data[50:52] = bytes((12,events))
    return bytes((0,number,3,len(data)+4,6,0,9,1)) + bytes(data)


def page(*params):
    body = b"".join(params)
    return bytes((0x18, 0))+len(body).to_bytes(2, "big")+body


class LinkEvidence(TestCase):
    def test_port_requires_one_local_peer_and_no_ambiguous_second_link(self):
        from disktest.sas_link import peer
        live = port(events=2)
        vacant = port(2, SECOND, None, attached=0, rate=1)
        expected = ("naa."+PORT, "naa."+HBA, 3)
        for body in (page(live), page(live,vacant), page(vacant,live)):
            self.assertEqual(peer(body), expected)
        for body in (page(), page(vacant), page(live,port(2,SECOND)), page(live,live),
                     page(port(attached=2)), page(port(rate=5)), page(port(host=PORT)),
                     page(live,port(2, SECOND, attached=0)), page(live,port(2,SECOND,None,attached=0,rate=10)),
                     page(live,port(2,PORT,None,attached=0,rate=1))):
            with self.subTest(body=body.hex()), self.assertRaises(ValueError):
                peer(body)

    def test_reconstruct_reported_two_port_fields_without_importing_drive_identifiers(self):
        from disktest.sas_link import peer
        # First and second port (attached reason, reason) plus second rate.
        # Sanitised printed field combinations, synthetic framing and addresses.
        shapes = ((4,1,0,0,0), (0,4,0,0,0), (4,0,0,1,0), (0,0,0,0,0),
                  (4,1,0,0,8), (0,4,0,0,8), (4,1,0,1,0), (4,4,0,0,0))
        for active,reason,attached,reset,rate in shapes:
            live = bytearray(port())
            live[12:15] = bytes((16+active,16*reason+10,14))
            other = bytearray(port(2, SECOND, None, attached=0, rate=rate))
            other[12:14] = bytes((attached,16*reset+rate))
            for reverse in (True, False):
                def log():
                    return page(other,live) if reverse else page(live,other)
                other[13] = 16*reset+rate
                if rate:
                    with self.assertRaisesRegex(ValueError,"no device but a 1.5 Gbit/s link"):
                        peer(log())
                other[13] = 16*reset
                self.assertEqual(peer(log()),("naa."+PORT,"naa."+HBA,3))

    def test_torn_or_unrelated_port_descriptors_cannot_establish_exclusion(self):
        from disktest.sas_link import peer
        body = page(port())
        for bad in (body[:-1], body+b"x", page(port()[:-1]), page(port()+b"x"),
                    page(port()[:7]+bytes([2])+port()[8:]), page(port()[:-1]+b"\x01"),
                    page(port()[:4]+b"\x05"+port()[5:]), b"\x19"+body[1:]):
            with self.assertRaises(ValueError):
                peer(bad)

    def test_only_unambiguous_current_sense_can_confirm_quiescence(self):
        from disktest.sas_link import quiet
        for value in (QUIET, b"\x72"+bytes(7)):
            self.assertTrue(quiet(value))
        for value in (None, BUSY, b"", QUIET[:-1], QUIET+b"x", b"\x71"+QUIET[1:],
                      QUIET[:-3]+b"\x80\x00\x00", bytes.fromhex("72000000000000080a06000000001234")):
            self.assertFalse(quiet(value))

    def test_reserved_and_inconsistent_phy_fields_do_not_prove_a_local_peer(self):
        from disktest.sas_link import peer
        for offset, bad in ((4,0xf6), (8+4,0x90), (8+50,255), (8+50,0)):
            live = bytearray(port(events=1))
            live[offset] = bad
            with self.subTest(offset=offset,bad=bad), self.assertRaises(ValueError):
                peer(page(bytes(live)))
        vacant = bytearray(port(2, SECOND, None, attached=0, rate=1))
        vacant[8+24] = 7
        with self.assertRaises(ValueError):
            peer(page(port(),bytes(vacant)))

    def test_binary_port_controls_and_reserved_fields_are_checked(self):
        from disktest.sas_link import peer
        for control in (3, 0x23):
            live = bytearray(port())
            live[2] = control
            self.assertEqual(peer(page(bytes(live)))[1],"naa."+HBA)
        for pos, value in ((2,0),(2,0x83),(5,255),(8,1),(10,1),(14,0x88),(15,0x80),
                           (8+31,1),(8+48,1)):
            live = bytearray(port())
            live[pos] = value
            with self.subTest(pos=pos,value=value), self.assertRaises(ValueError):
                peer(page(bytes(live)))
