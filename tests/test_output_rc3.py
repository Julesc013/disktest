"""RC3 output contracts, with independent semantic and counted-work controls."""
import json
import random
import textwrap
import unittest
from unittest import mock

from test_foundation import dc


class IncrementalFramingRC3Tests(unittest.TestCase):
    def test_partition_invariance_and_exact_unicode_byte_limit(self):
        expected = {'jobs': [{'name': 'wide 界 and escaped \\" } [', 'read': {'io_bytes': 4096}}]}
        document = json.dumps(expected, ensure_ascii=False)
        raw_size = len(document.encode('utf-8'))
        rng = random.Random(903)
        for trial in range(60):
            parser = dc.FioJSONStream(limit=raw_size)
            at = 0
            while at < len(document):
                end = min(len(document), at + rng.randrange(1, 15))
                parser.feed(document[at:end])
                at = end
            self.assertEqual(parser.finish(), expected)
            self.assertEqual(parser.frames, 1)
        parser = dc.FioJSONStream(limit=raw_size - 1)
        parser.feed(document)
        with self.assertRaises(dc.CheckError):
            parser.finish()

    def test_framing_and_depth_work_is_linear_for_small_fragments(self):
        document = json.dumps({'jobs': [{'padding': 'x' * (64 * 1024)}]})
        original = dc.bounded_json_text
        scanned = []
        def counted(text):
            scanned.append(len(text))
            return original(text)
        for width in (1, 17, 1024, len(document)):
            with self.subTest(width=width), mock.patch.object(dc, 'bounded_json_text', counted):
                scanned.clear()
                parser = dc.FioJSONStream()
                for at in range(0, len(document), width):
                    parser.feed(document[at:at + width])
                self.assertEqual(parser.finish(), json.loads(document))
                work = sum(scanned) + getattr(parser, 'framing_character_visits', 0)
                self.assertLessEqual(work, 4 * len(document))

    def test_failure_is_sticky_and_terminal_partial_is_not_progress(self):
        valid = '{"jobs":[{"error":0}]}'
        invalid = ('{"jobs":[{"a":1,"a":2}]}', '{"jobs":[{"a":NaN}]}',
                   '{"jobs":[' + '[' * 128, '{"jobs":["' + 'x' * 300)
        for document in invalid:
            parser = dc.FioJSONStream(limit=256)
            parser.feed(document)
            parser.feed(valid)
            with self.subTest(document=document), self.assertRaises(dc.CheckError):
                parser.finish()
        parser = dc.FioJSONStream()
        parser.feed(valid + '{"jobs":[')
        self.assertEqual(parser.frames, 1)
        with self.assertRaises(dc.CheckError):
            parser.finish()


class LinearWrappingRC3Tests(unittest.TestCase):
    def test_ascii_matches_independent_normalized_prose_oracle(self):
        text = '  one  two\t\n and three four five six end '
        normalized = ' '.join(text.split())
        for width in (5, 9, 18, 40, 80, 160):
            with self.subTest(width=width):
                expected = textwrap.wrap(normalized, width=width, break_on_hyphens=False)
                self.assertEqual(dc.wrap_cells(text, width), expected)

    def test_long_token_character_work_is_linear(self):
        original = dc.unicodedata.combining
        for width in (1, 20, 80, 160):
            token = 'x' * (64 * 1024)
            calls = [0]
            def counted(char):
                calls[0] += 1
                return original(char)
            with mock.patch.object(dc.unicodedata, 'combining', counted):
                rows = dc.wrap_cells(token, width)
            self.assertEqual(''.join(rows), token)
            self.assertTrue(all(len(row) <= width for row in rows))
            self.assertLessEqual(calls[0], 2 * len(token) + 64)

    def test_combining_wide_and_narrow_rows_preserve_order(self):
        token = ('界e\u0301Ω' * 30)
        for width in (1, 2, 3, 8, 40):
            rows = dc.wrap_cells(token, width)
            self.assertEqual(''.join(rows), token)
            self.assertTrue(all(dc.display_cells(row) <= max(2, width) for row in rows))
        rows = dc.wrap_cells('abcd' * 30, 10, '> ', '  ')
        self.assertEqual(rows[0][:2], '> ')
        self.assertTrue(all(row.startswith('  ') for row in rows[1:]))
        self.assertEqual(''.join(row[2:] for row in rows), 'abcd' * 30)


if __name__ == '__main__':
    unittest.main()
