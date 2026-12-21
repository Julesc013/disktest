"""W14-04. Independent LOG SENSE fixtures using two documented SAS pages."""
import unittest

from disktest.sas_logs import non_medium_count, percentage_used


def parameter(code, control, payload):
    return code.to_bytes(2, "big") + bytes((control, len(payload))) + payload


def page(code, body=b"", *, spf=False, subpage=0, disable_save=False, size=None):
    first = code | (0x40 if spf else 0) | (0x80 if disable_save else 0)
    declared = len(body) if size is None else size
    return bytes((first, subpage)) + declared.to_bytes(2, "big") + body


class SASLogs(unittest.TestCase):
    def test_non_medium_counter_is_unsigned_and_vendor_parameters_are_distinct(self):
        samples = ((bytes(4), 0), (b"\x00\x00\x01\x00", 256),
                   (b"\x01\x02\x03\x04\x05\x06\x07\x08", 0x0102030405060708))
        for raw, value in samples:
            for control in (0x00, 0x02, 0x20, 0x22):
                with self.subTest(raw=raw, control=control):
                    body = parameter(0x0000, control, raw) + parameter(0x8000, 2, b"\xff")
                    reading = non_medium_count(page(0x06, body, disable_save=True))
                    self.assertEqual(reading.status, "value")
                    self.assertEqual(reading.value, value)
                    self.assertEqual(reading.value_bytes, len(raw))
                    self.assertEqual(reading.control, control)
                    self.assertEqual((reading.page, reading.parameter), (0x06, 0x0000))
                    self.assertFalse(reading.saturated)

    def test_non_medium_stopped_and_saturated_counters_preserve_observed_value(self):
        reading = non_medium_count(page(0x06, parameter(0, 0x82, b"\x2a")))
        self.assertEqual((reading.status, reading.value, reading.saturated), ("frozen", 42, False))
        for control in (0x00, 0x80):
            reading = non_medium_count(page(0x06, parameter(0, control, bytes([255] * 4))))
            self.assertEqual((reading.status, reading.value, reading.saturated),
                             ("frozen", 2**32 - 1, True))

    def test_exact_endurance_layout_read_last_byte_and_preserve_saturation(self):
        for used in (0, 49, 50, 80, 90, 100, 101, 254, 255):
            with self.subTest(used=used):
                body = parameter(1, 0x23, bytes((0, 0, 0, used)))
                result = percentage_used(page(0x11, body))
                self.assertEqual((result.status, result.value), ("value", used))
                self.assertEqual(result.value_bytes, 1)
                self.assertEqual((result.page, result.parameter), (0x11, 1))
                self.assertEqual(result.saturated, used == 255)

    def test_absent_unavailable_unsupported_and_known_zero_are_distinct(self):
        for decode, code, code_parameter, control, zero in (
            (non_medium_count, 0x06, 0, 0, bytes(8)), (percentage_used, 0x11, 1, 3, bytes(4)),
        ):
            input_with_value = page(code, parameter(code_parameter, control, zero))
            with self.subTest(code=code):
                self.assertEqual(decode(None).status, "unavailable")
                self.assertEqual(decode(None, unsupported=True).status, "unsupported")
                self.assertEqual(decode(page(code)).status, "absent")
                self.assertEqual(decode(page(code, parameter(0x8000, 0, zero))).status, "absent")
                self.assertEqual(decode(input_with_value).value, 0)
                self.assertEqual(decode(input_with_value, unsupported=True).status, "malformed")
                for unavailable in (decode(None), decode(None, unsupported=True), decode(page(code)),
                                    decode(b""), decode(input_with_value, unsupported=True)):
                    self.assertIsNone(unavailable.value)

    def test_parameters_in_other_pages_do_not_substitute_for_either_metric(self):
        counter = page(0x06, parameter(0, 0, bytes(4)))
        wear = page(0x11, parameter(1, 3, b"\x00\x00\x00\x51"))
        for data, decode in ((counter, percentage_used), (wear, non_medium_count),
                             (page(3, parameter(0, 0, bytes(4))), non_medium_count)):
            with self.subTest(data=data):
                self.assertEqual(decode(data).status, "malformed")
                self.assertIsNone(decode(data).value)
        self.assertEqual(non_medium_count(counter).value, 0)
        self.assertEqual(percentage_used(wear).value, 81)

    def test_truncation_trailing_and_duplicate_frames_cannot_supply_readings(self):
        for decode, code, item in ((non_medium_count, 0x06, parameter(0, 0, bytes(4))),
                                   (percentage_used, 0x11, parameter(1, 3, bytes(4)))):
            raw = page(code, item)
            duplicate_vendor = parameter(0x8000, 0, b"\x01") * 2
            broken = ([raw[:i] for i in range(len(raw))]
                      + [raw + b"\x00", raw + raw, page(code, item * 2),
                         page(code, item + duplicate_vendor),
                         page(code, item + b"\x80"), page(code, item + b"\x80\x00\x00\x0f"),
                         page(code, item, size=len(item) - 1),
                         page(code, item, spf=True), page(code, item, subpage=1),
                         bytearray(raw), True])
            for data in broken:
                with self.subTest(code=code, data=data):
                    self.assertEqual(decode(data).status, "malformed")
                    self.assertIsNone(decode(data).value)

    def test_only_documented_parameter_payload_and_format_qualify(self):
        for body in (parameter(0, 0, b""), parameter(0, 1, bytes(4)),
                     parameter(0, 3, bytes(4)), parameter(0, 0, bytes(253))):
            self.assertEqual(non_medium_count(page(0x06, body)).status, "malformed")
        for body in (parameter(1, 3, b"\x33"), parameter(1, 3, bytes(5)),
                     parameter(1, 0, bytes(4)), parameter(1, 1, bytes(4)),
                     parameter(1, 0x83, bytes(4)), parameter(1, 3, b"\x00\x01\x00\x51")):
            self.assertEqual(percentage_used(page(0x11, body)).status, "malformed")
