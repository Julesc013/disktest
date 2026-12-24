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
