"""W14-04 sense fixtures. No command or attached drive participates."""
from dataclasses import replace
import unittest

from disktest.sas_sense import CommandScope, decode_sense, read_error_address


def fixed(code=0xF0, key=3, asc=0x11, ascq=0, info=7, flags=0, progress=None):
    sense = bytearray(18)
    sense[0] = code
    sense[2] = key | flags
    sense[3:7] = info.to_bytes(4, "big")
    sense[7] = 10
    sense[12:14] = bytes((asc, ascq))
    if progress is not None:
        sense[15:18] = b"\x80" + progress.to_bytes(2, "big")
    return bytes(sense)


def descriptor(code=0x72, key=3, asc=0x11, ascq=0, body=b""):
    return bytes((code, key, asc, ascq, 0, 0, 0, len(body))) + body


def information(info, valid=0x80):
    return bytes((0, 10, valid, 0)) + info.to_bytes(8, "big")


ISSUED = CommandScope("fictional-target", 0, 12, 15, 0, 0x28, (7, 17))


def address(frame, issued=ISSUED, returned=ISSUED, status=True):
    return read_error_address(decode_sense(frame), issued, returned, check_condition=status)


class SASCurrentSense(unittest.TestCase):
    def test_fixed_information_and_half_open_lba_scope(self):
        self.assertEqual(address(fixed(info=7)), 7)
        self.assertEqual(address(fixed(info=16)), 16)
        self.assertIsNone(address(fixed(info=6)))
        self.assertIsNone(address(fixed(info=17)))
        reading = decode_sense(fixed())
        self.assertEqual((reading.status, reading.format, reading.timing), ("ok", "fixed", "current"))
        self.assertEqual((reading.key, reading.asc, reading.ascq, reading.information_bytes), (3, 17, 0, 4))
        zero = replace(ISSUED, span=(0, 1))
        self.assertEqual(address(fixed(info=0), zero, zero), 0)

    def test_descriptor_information_is_64_bit_and_fixed_ambiguity_does_not_wrap(self):
        lba = 0x0001020304050607
        read16 = replace(ISSUED, opcode=0x88, span=(lba - 1, lba + 1))
        response = descriptor(body=information(lba))
        self.assertEqual(decode_sense(response).information_bytes, 8)
        self.assertEqual(address(response, read16, read16), lba)
        straddled = replace(read16, span=(2**32 - 1, 2**32 + 1))
        self.assertIsNone(address(fixed(info=2**32 - 1), straddled, straddled))
        self.assertEqual(address(descriptor(body=information(2**32)), straddled, straddled), 2**32)

    def test_old_task_generic_error_or_mismatched_command_never_gets_address(self):
        for frame in (
                fixed(code=0xF1), descriptor(code=0x73, body=information(7)),
                fixed(code=0x70), descriptor(), fixed(key=4), fixed(key=1),
                fixed(asc=0), fixed(ascq=3), fixed(ascq=0x14), fixed(flags=0x20),
        ):
            with self.subTest(frame=frame):
                self.assertIsNone(address(frame))
        self.assertEqual(decode_sense(fixed(code=0xF1)).timing, "deferred")
        self.assertEqual(decode_sense(descriptor(code=0x73)).timing, "deferred")
        self.assertEqual(decode_sense(fixed(code=0x70)).status, "ok")
        self.assertIsNone(decode_sense(fixed(code=0x70)).information)
        for arguments in (dict(returned=None), dict(status=1), dict(status=False),
                          dict(returned=replace(ISSUED, target="different")),
                          dict(returned=replace(ISSUED, target="fictional-target", lun=1)),
                          dict(returned=replace(ISSUED, generation=13)),
                          dict(returned=replace(ISSUED, ticket=16)),
                          dict(returned=replace(ISSUED, opcode=0x88)),
                          dict(returned=replace(ISSUED, span=(7, 18)))):
            with self.subTest(arguments=arguments):
                self.assertIsNone(address(fixed(), **arguments))
        for invalid in (replace(ISSUED, opcode=0x2A), replace(ISSUED, opcode=0x2F),
                        replace(ISSUED, peripheral_type=1), replace(ISSUED, peripheral_type=False),
                        replace(ISSUED, ticket=True), replace(ISSUED, span=(7, 7)),
                        replace(ISSUED, span=(True, 17)), replace(ISSUED, span=(0, 65536))):
            with self.subTest(invalid=invalid):
                self.assertIsNone(address(fixed(), invalid, invalid))

    def test_every_transfer_cut_and_trailing_padding(self):
        for full in (fixed(), descriptor(body=information(7))):
            for size in range(len(full)):
                with self.subTest(full=full, size=size):
                    result = decode_sense(full[:size])
                    self.assertEqual(result.status, "incomplete")
                    self.assertIsNone(result.information)
            self.assertEqual(decode_sense(full + bytes(1)).status, "malformed")
        short_fixed = fixed()[:7] + b"\x00"
        self.assertEqual(decode_sense(short_fixed).status, "incomplete")
        self.assertEqual(decode_sense(None).status, "unavailable")

    def test_malformed_descriptor_cannot_hide_behind_valid_earlier_information(self):
        for raw in (descriptor(body=information(7) * 2), descriptor(body=information(7, valid=0)),
                    descriptor(body=information(7)[:-1]), descriptor(body=information(7) + b"\x80"),
                    descriptor(body=information(7) + b"\x80\x02\x00"), descriptor(code=0xF2)):
            with self.subTest(raw=raw):
                self.assertEqual(decode_sense(raw).status, "malformed")
                self.assertIsNone(address(raw))
        unknown = b"\x80\x03\x12\x34\x56"
        self.assertEqual(address(descriptor(body=unknown + information(8))), 8)
        self.assertIsNone(address(descriptor(body=b"\x01\x0a\x00\x00" + (7).to_bytes(8, "big"))))

    def test_other_command_descriptor_cannot_confirm_direct_read_scope(self):
        for signals in (bytes.fromhex("05 02 00 20"), bytes.fromhex("05 02 00 10"),
                        bytes.fromhex("04 02 00 00"), bytes.fromhex("05 01 00")):
            with self.subTest(signals=signals):
                self.assertIsNone(address(descriptor(body=information(7) + signals)))
        neutral = bytes.fromhex("05 02 00 00")
        self.assertEqual(address(descriptor(body=information(7) + neutral)), 7)

    def test_progress_and_self_test_activity_are_separate_from_fault_address(self):
        # Table 17 sense-key-specific descriptor, SKSV at offset four.
        sksv = bytes.fromhex("02 06 00 00 80 80 00 00")
        active = descriptor(key=2, asc=4, ascq=9, body=sksv)
        observation = decode_sense(active)
        self.assertIs(observation.self_test_active, True)
        self.assertEqual(observation.progress_numerator, 32768)
        self.assertIsNone(address(active))
        zero = decode_sense(fixed(code=0x70, key=2, asc=4, ascq=9, progress=0))
        self.assertIs(zero.self_test_active, True)
        self.assertEqual(zero.progress_numerator, 0)
        generic = decode_sense(fixed(code=0x70, key=2, asc=4, ascq=7, progress=200))
        self.assertIsNone(generic.self_test_active)
        self.assertEqual(generic.progress_numerator, 200)
        retry = decode_sense(fixed(progress=3))
        self.assertIsNone(retry.progress_numerator)
        self.assertIsNone(retry.self_test_active)
        self.assertIsNone(decode_sense(descriptor(code=0x73, key=2, asc=4, ascq=9)).self_test_active)
