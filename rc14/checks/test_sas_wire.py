"""A05/A08/A12/A17. Binary SAS over a substituted read-only SG_IO boundary."""
import ctypes
from dataclasses import replace
from unittest import TestCase
from unittest.mock import patch

from .test_linux_owner import station
from .test_linux_view import DRIVE


def page(number, payload):
    return bytes([0, number])+len(payload).to_bytes(2, "big")+payload


def descriptor(ident, *, port=False):
    raw = bytes.fromhex(ident)
    return (b"\x61\x93" if port else b"\x01\x03")+bytes([0,len(raw)])+raw


NAA = "5000aabbcc112233"
PORT = "5000aabbcc112234"
SELECTED = replace(DRIVE, target=replace(DRIVE.target, identity="naa."+NAA), path="/dev/sda",
                   model="Example HDD", serial="FICTION-0001")
INQUIRY = bytes.fromhex("000006021f000000")+b"HPE     Example HDD     E007"
PAGES = (INQUIRY, page(0x80, b"FICTION-0001  "), page(0x83, descriptor(NAA)+descriptor(PORT, port=True)),
         page(0xb1, bytes.fromhex("1c20")+bytes(58)), bytes.fromhex("000000000000001f00000200")+bytes(20))


class Identity(TestCase):
    def test_cross_check_lun_not_port_and_actual_capacity(self):
        from ..sas_wire import identify
        answer = identify(SELECTED, PAGES)
        self.assertEqual((answer.unit_id,answer.ports,answer.revision), ("naa."+NAA, ("naa."+PORT,), "E007"))
        self.assertEqual((answer.blocks,answer.logical,answer.rotation), (32,512,7200))
        for attr in ("serial", "model", "transport"):
            with self.subTest(attr=attr), self.assertRaises(PermissionError):
                identify(replace(SELECTED, **{attr:"OTHER"}), PAGES)
        for name, value in (("identity", "naa."+PORT), ("blocks",33), ("logical",4096), ("pi",1),
                            ("media","ssd"), ("brand","3PAR")):
            with self.subTest(name=name), self.assertRaises(PermissionError):
                identify(replace(SELECTED, target=replace(SELECTED.target, **{name:value})), PAGES)

    def test_truncated_extra_or_conflicting_field_cannot_establish_a_route(self):
        from ..sas_wire import identify
        for i, original in enumerate(PAGES):
            for value in (original[:-1], original+b"\x00", b"", None):
                with self.subTest(field=i, length=value and len(value)), self.assertRaises(ValueError):
                    identify(SELECTED, PAGES[:i]+(value,)+PAGES[i+1:])
        for extra in (descriptor(NAA), descriptor(PORT, port=True), descriptor(NAA)*2+descriptor(PORT, port=True),
                      descriptor(NAA)+descriptor(PORT), descriptor(NAA)+b"\x01\x93\x00\x08"+bytes(8)):
            with self.assertRaises(ValueError):
                identify(SELECTED, PAGES[:2]+(page(0x83,extra),)+PAGES[3:])
        for i, bit in ((0, 1), (1, 128), (3, 2)):
            value = bytearray(INQUIRY)
            value[i] ^= bit
            with self.assertRaises(ValueError):
                identify(SELECTED, (bytes(value),)+PAGES[1:])
        for at, data in ((8,(520).to_bytes(4,"big")), (12,b"\x01"), (12,b"\x02")):
            value = bytearray(PAGES[-1])
            value[at:at+len(data)] = data
            with self.assertRaises(ValueError):
                identify(SELECTED, PAGES[:-1]+(bytes(value),))

    def test_4kn_ssd_and_extended_naa(self):
        from ..sas_wire import identify
        extended = "6000aabbcc1122330000000000000031"
        drive = replace(SELECTED, target=replace(SELECTED.target, media="ssd", logical=4096,
                                                identity="naa."+extended))
        values = PAGES[:2]+(page(0x83,descriptor(PORT, port=True)+descriptor(extended)),
                            page(0xb1,b"\x00\x01"+bytes(58)),
                            bytes.fromhex("000000000000001f00001000")+bytes(20))
        self.assertEqual(identify(drive,values).logical,4096)


class Transport(TestCase):
    def test_fixed_commands_exact_residual_and_no_output_request(self):
        from .. import sas_wire as wire
        expected = {"inquiry":"12000000ff00", "serial":"12018000ff00", "identity":"12018300ff00",
                    "characteristics":"1201b100ff00", "capacity":"9e100000000000000000000000200000",
                    "non-medium":"4d004600000000100000", "write-errors":"4d004200000000100000",
                    "read-errors":"4d004300000000100000", "verify-errors":"4d004500000000100000",
                    "diagnostics":"4d005000000000100000", "endurance":"4d005100000000100000"}
        self.assertEqual(set(wire.COMMANDS), set(expected))
        with station() as (acquire, *_), acquire() as lease:
            for name, encoded in expected.items():
                def respond(fd, header):
                    self.assertEqual(fd, lease.disk_fd)
                    self.assertEqual(ctypes.string_at(header.cmdp, header.cmd_len), bytes.fromhex(encoded))
                    self.assertEqual((header.interface_id, header.dxfer_direction), (83,-3))
                    self.assertEqual(header.dxfer_len, int(encoded[-6:-2],16) if name != "capacity" else 32)
                    self.assertEqual(header.timeout, 3210)
                    ctypes.memmove(header.dxferp, b"sample", 6)
                    header.resid = header.dxfer_len-6
                    return 0
                with patch.object(wire, "_submit", side_effect=respond):
                    value = wire.observe(lease, name, timeout_ms=3210)
                    self.assertEqual(value.payload,b"sample")
                    self.assertEqual(value.command,bytes.fromhex(encoded))
                    self.assertTrue(value.clean)
            with patch.object(wire, "_submit") as submit:
                for bad in ("format","write","read",None,b"\x00"):
                    with self.assertRaises(ValueError):
                        wire.observe(lease, bad, timeout_ms=10)
                submit.assert_not_called()

    def test_failure_evidence_is_retained_without_credit_or_blind_retry(self):
        from .. import sas_wire as wire
        with station() as (acquire, *_), acquire() as lease:
            for key,n in (("status",2),("host_status",1),("driver_status",8),("info",1),
                          ("resid",-1),("resid",4097),("sb_len_wr",255)):
                def bad(fd, hdr):
                    setattr(hdr,key,n)
                    return 0
                with self.subTest(field=key), patch.object(wire, "_submit", side_effect=bad) as submit:
                    result = wire.observe(lease, "read-errors", timeout_ms=7000)
                    self.assertFalse(result.clean)
                    self.assertEqual(submit.call_count,1)
                    self.assertEqual(getattr(result,key),n)
