"""A05/A08/A12/A17. Binary SAS over a substituted read-only SG_IO boundary."""
import ctypes
from dataclasses import replace
from unittest import TestCase
from unittest.mock import patch

from .test_linux_owner import station
from disktest.simulation.host_fixture import page, descriptor, NAA, PORT, SELECTED, INQUIRY, PAGES


class Identity(TestCase):
    def test_sas1068_returns_complete_allocations_with_zero_padded_inquiry_pages(self):
        # Captured by the two-file Debian guest, job 159190121041. No workshop data.
        from disktest.sas_wire import identify, _vpd
        target = replace(SELECTED.target,identity="naa.5000000000000031",brand="QEMU",blocks=65536)
        drive = replace(SELECTED,target=target,model="QEMU HARDDISK",serial="DTGUEST01")
        values = tuple(bytes.fromhex(data).ljust(255,b"\0") for data in (
            "00000512fa00001251454d552020202051454d5520484152444449534b202020322e352b",
            "00800009445447554553543031",
            "0083002502000009445447554553543031010300085000000000000031619300085000000000000041",
            "00b1003c1c20"))+(bytes.fromhex("000000000000ffff0000020000008000")+bytes(16),)
        exact = (values[0],values[1][:13],values[2][:41],values[3][:64],values[4])
        expected = identify(drive,exact)
        self.assertEqual(expected.ports,("naa.5000000000000041",))
        for i in (1,2,3):
            raw = values[i]
            # sysfs itself has no allocation residual. Its frames must stay exact.
            with self.assertRaises(ValueError):
                _vpd(raw,raw[1])
            end = len(exact[i])
            for bad in (raw[:-1],raw+b"\0",raw[:-1]+b"\x01",raw[:end]+b"\x01"+raw[end+1:],
                        raw[:2]+b"\x01\x00"+raw[4:],exact[i][:-1]):
                with self.subTest(page=i,length=len(bad)),self.assertRaises(ValueError):
                    identify(drive,exact[:i]+(bad,)+exact[i+1:])
        self.assertEqual(identify(drive,values),expected)
        with self.assertRaises(PermissionError):
            identify(replace(drive,serial="other"),values)

    def test_cross_check_lun_not_port_and_actual_capacity(self):
        from disktest.sas_wire import identify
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
        from disktest.sas_wire import identify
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
        from disktest.sas_wire import identify
        extended = "6000aabbcc1122330000000000000031"
        drive = replace(SELECTED, target=replace(SELECTED.target, media="ssd", logical=4096,
                                                identity="naa."+extended))
        values = PAGES[:2]+(page(0x83,descriptor(PORT, port=True)+descriptor(extended)),
                            page(0xb1,b"\x00\x01"+bytes(58)),
                            bytes.fromhex("000000000000001f00001000")+bytes(20))
        self.assertEqual(identify(drive,values).logical,4096)


class Transport(TestCase):
    def test_fixed_commands_exact_residual_and_no_output_request(self):
        from disktest import sas_wire as wire
        expected = {"inquiry":"12000000ff00", "serial":"12018000ff00", "identity":"12018300ff00",
                    "characteristics":"1201b100ff00", "capacity":"9e100000000000000000000000200000",
                    "non-medium":"4d004600000000100000", "write-errors":"4d004200000000100000",
                    "read-errors":"4d004300000000100000", "verify-errors":"4d004500000000100000",
                    "diagnostics":"4d005000000000100000", "endurance":"4d005100000000100000",
                    "request-sense":"03000000fc00", "ports":"4d005800000000100000",
                    "statistics":"4d005900000000100000", "phy-control":"5a081901000000100000",
                    "supported":"4d004000000000100000",
                    "self-test-control":"5a080a00000000001400",
                    "diagnostic-support":"a30c011d00000000000a0000"}
        dedicated = {"inquiry-pages":"12010000ff00","ocp-selector":"1201df004000",
                     "ocp-current":"3c1c1000000000820000"}
        self.assertEqual(set(wire.COMMANDS), set(expected) | set(dedicated))
        with station() as (acquire, *_), acquire() as lease:
            for name, encoded in dedicated.items():
                self.assertEqual(wire.COMMANDS[name][0],bytes.fromhex(encoded))
                with patch.object(wire,"_submit") as submit, self.assertRaises(PermissionError):
                    wire.observe(lease,name,timeout_ms=3210)
                submit.assert_not_called()
            for name, encoded in expected.items():
                def respond(fd, header):
                    self.assertEqual(fd, lease.disk_fd)
                    self.assertEqual(ctypes.string_at(header.cmdp, header.cmd_len), bytes.fromhex(encoded))
                    self.assertEqual((header.interface_id, header.dxfer_direction), (83,-3))
                    self.assertEqual(header.dxfer_len, {"capacity":32, "diagnostic-support":10}.get(name,int(encoded[-6:-2],16)))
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
        from disktest import sas_wire as wire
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


class PhysicalGeometry(TestCase):
    def test_exact_native_alignment_protection_and_provisioning_bits(self):
        from disktest.sas_wire import identify
        for index, mask in ((12, 0xff), (13, 0xff), (14, 0x3f), (15, 0xff)):
            for bit in range(8):
                data = bytearray(PAGES[-1])
                data[index] = 1 << bit
                replies = PAGES[:-1]+(bytes(data),)
                with self.subTest(index=index, bit=bit):
                    if mask & (1 << bit):
                        with self.assertRaises(ValueError):
                            identify(SELECTED, replies)
                    else:
                        self.assertEqual(identify(SELECTED, replies), identify(SELECTED, PAGES))

    def test_live_geometry_changed_after_preview_blocks_first_effect(self):
        from disktest.simulation.direct_fixture import trial, reply, SolidStation
        from .test_direct_order import prepare
        for ssd in (False, True):
            with self.subTest(ssd=ssd), trial(ssd=ssd, external=SolidStation()) as row:
                order, image, _, _, pages, *_ = row
                ui = prepare(order, "auto")
                geometry = bytearray(pages["capacity"].payload)
                geometry[13] = 3
                pages["capacity"] = reply("capacity", bytes(geometry))
                with self.assertRaises((ValueError, PermissionError)):
                    order.start(ui, ui.preview)
                self.assertIsNone(ui.session)
                self.assertFalse(any(image.read_bytes()))
