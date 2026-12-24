"""W14-04, A06/A17/A18. Device statistics, independent of vendor SMART IDs."""
from dataclasses import astuple
from unittest import TestCase


def pages(remapped=0, pending=0, errors=0, crc=0, written=123, resets=5):
    """Synthetic ACS pages. Layouts observed on both 8 and 14 TB ATA HDDs."""
    def page(number, revision, fields):
        data = bytearray(512)
        data[0] = revision
        data[2] = number
        for offset, count in fields:
            data[offset:offset+8] = (count | (3 << 62)).to_bytes(8,"little")
        return bytes(data)
    return (page(1,3,[(8,resets),(24,written)]),
            page(3,1,[(32,remapped),(56,pending)]), page(4,1,[(8,errors)]), page(6,1,[(24,crc)]))


class Statistics(TestCase):
    def test_different_vendor_attributes_same_acs_units(self):
        from disktest.sat import statistics
        # The 14 TB vendor table lacks the usual pending, offline and CRC IDs.
        # Both shapes report all four counters on the same standard log pages.
        for expected in ((0,0,0,0,123,5),(0,0,0,0,2**40+3,5),(1,2,3,4,123,5)):
            self.assertEqual(astuple(statistics(pages(*expected))),expected)

    def test_no_missing_invalid_normalised_or_shifted_counters(self):
        from disktest.sat import statistics
        original = pages()
        for index, offset, width in ((0,8,4),(0,24,6),(1,32,4),(1,56,4),(2,8,4),(3,24,4)):
            for at, bad in ((0,0),(2,0),(offset+width,1),(offset+7,0x40),(offset+7,0x80),
                            (offset+7,0xe0),(offset+7,0xc8),(offset+7,0xc1)):
                sample = list(original)
                altered = bytearray(sample[index])
                altered[at] = bad
                sample[index] = bytes(altered)
                with self.subTest(page=index,at=at,bad=bad),self.assertRaises(ValueError):
                    statistics(tuple(sample))
            for short in (b"",original[index][:-1],original[index]+b"\0"):
                with self.assertRaises(ValueError):
                    statistics(original[:index]+(short,)+original[index+1:])
        for wrong in (None, original[:-1], original+(original[0],), original[::-1]):
            with self.assertRaises(ValueError):
                statistics(wrong)


def checked(raw):
    raw = bytearray(raw)
    raw[511] = (-sum(raw[:511])) & 255
    return bytes(raw)


def swapped(raw):
    return b"".join(raw[i:i+2][::-1] for i in range(0,len(raw),2))


def identify(blocks, *, logical=512, physical=4096, model="Example HDD", firmware="E007",
             serial="FICTION-0001", wwn="5000aabbcc112233"):
    raw = bytearray(512)
    raw[20:40] = swapped(serial.ljust(20).encode())
    raw[46:54] = swapped(firmware.ljust(8).encode())
    raw[54:94] = swapped(model.ljust(40).encode())
    raw[164:166] = (1).to_bytes(2,"little")
    raw[166:168] = (0x4400).to_bytes(2,"little")
    raw[168:170] = (0x4120).to_bytes(2,"little")
    raw[170:172] = (1).to_bytes(2,"little")
    raw[200:208] = blocks.to_bytes(8,"little")
    exponent = (physical//logical).bit_length()-1
    geometry = 0x4000 | (0x2000+exponent if exponent else 0) | (0x1000 if logical!=512 else 0)
    raw[212:214] = geometry.to_bytes(2,"little")
    raw[216:224] = swapped(bytes.fromhex(wwn))
    raw[234:238] = (logical//2).to_bytes(4,"little")
    raw[434:436] = (7200).to_bytes(2,"little")
    raw[510] = 0xa5
    return checked(raw)


GOOD = bytes.fromhex("72 01 00 1d 00 00 00 0e 09 0c 00 00 00 00 00 00 00 4f 00 c2 00 50")


def smart(value=0):
    raw = bytearray(512)
    raw[0] = 16
    raw[363] = value
    return checked(raw)


class Wire(TestCase):
    def test_fixed_observations_no_pass_through_from_operator(self):
        from disktest.sat import COMMANDS
        self.assertEqual(set(COMMANDS),{"identify","smart","status","log-1","log-3","log-4","log-6"})
        for page in (1,3,4,6):
            command = bytes.fromhex("85 09 0e 00 00 00 01 00 04 00 %02x 00 00 00 2f 00" % page)
            self.assertEqual(COMMANDS["log-%d"%page], (command,512))
        self.assertEqual(COMMANDS["identify"], (bytes.fromhex("85080e0000000100000000000000ec00"),512))
        self.assertEqual(COMMANDS["smart"], (bytes.fromhex("85080e00d000010000004f00c200b000"),512))
        self.assertEqual(COMMANDS["status"], (bytes.fromhex("85062000da00000000004f00c200b000"),0))

    def test_lba48_512e_and_4kn_identity_no_silent_geometry_or_port_changes(self):
        from disktest.sat import identity
        from disktest.simulation.host_fixture import SELECTED
        from dataclasses import replace
        for unit in (512,4096):
            blocks = 14_000_519_643_136//unit
            target = replace(SELECTED.target,brand="ATA",blocks=blocks,logical=unit,physical=4096)
            drive = replace(SELECTED,transport="SATA",target=target)
            raw = identify(blocks,logical=unit)
            self.assertEqual(identity(drive,"E007",raw).serial,drive.serial)
            for offset in (20,46,54,164,166+1,168+1,170,200,212+1,216,434,510):
                bad = bytearray(raw)
                bad[offset] ^= {167:4,169:1,213:16,434:0x20}.get(offset,1)
                if offset==434:
                    bad[434:436] = b"\1\0"
                with self.subTest(offset=offset),self.assertRaises((ValueError,PermissionError)):
                    identity(drive,"E007",checked(bad))
            for altered in (raw[:-1],raw+bytes(1),raw[:511]+bytes([raw[511]^1])):
                with self.assertRaises(ValueError):
                    identity(drive,"E007",altered)

    def test_smart_activity_and_health_are_independent(self):
        from disktest.sat import self_test, threshold_met
        self.assertEqual(self_test(smart()),0)
        self.assertEqual(self_test(smart(0xf8)),0xf8)
        self.assertFalse(threshold_met(GOOD))
        bad = bytearray(GOOD)
        bad[17],bad[19] = 0xf4,0x2c
        self.assertTrue(threshold_met(bytes(bad)))
        for pos in (0,1,2,3,7,8,9,11,17,19,21):
            bad = bytearray(GOOD)
            bad[pos] = 0xff
            with self.assertRaises(ValueError):
                threshold_met(bytes(bad))
        for raw in (bytes(512),smart()[:511],smart()[:511]+bytes([1])):
            with self.assertRaises(ValueError):
                self_test(raw)
