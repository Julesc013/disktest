"""Observe real coreutils and the independent file plus shared seek position."""
import io
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from disktest import media
from disktest.command import Commands
from disktest.model import OpenTarget, Unsafe
from disktest.output import Output
from .bench import Bench, LENGTH


class ByteEvidence(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        bench = Bench()
        bench.image = Path(temp.name) / "disk"
        bench.image.write_bytes(b"x" * LENGTH)
        self.fd = os.open(bench.image, os.O_RDWR)
        self.addCleanup(os.close, self.fd)
        log = Output(temp.name, io.StringIO())
        self.addCleanup(log.close)
        self.io = Commands(log)
        self.disk = OpenTarget(bench.resolve("fictional"), self.fd, -1, (0, LENGTH), frozenset({(42, 1)}))

    def test_short_success_is_not_a_complete_read(self):
        os.ftruncate(self.fd, LENGTH-512)
        end, reply = media.transfer(self.disk, (0, LENGTH), "read", self.io)
        self.assertEqual(reply.code, 0)
        self.assertEqual(end, LENGTH-512)

    def test_unaligned_and_failed_flush(self):
        with self.assertRaises(Unsafe):
            media.transfer(self.disk, (0, LENGTH+512), "zero", self.io)
        with self.assertRaises(Unsafe):
            media.transfer(self.disk, (1, LENGTH), "read", self.io)
        with patch("os.fsync", side_effect=OSError("storage flush failed")):
            with self.assertRaisesRegex(OSError, "flush failed"):
                media.transfer(self.disk, (512, LENGTH-512), "zero", self.io)
        self.assertEqual(os.pread(self.fd, 512, 0), b"x"*512)
        self.assertEqual(os.pread(self.fd, 512, LENGTH-512), b"x"*512)
        self.assertTrue(os.pread(self.fd, LENGTH-1024, 512) == bytes(LENGTH-1024))

    def test_sparse_tail_beyond_32_bit(self):
        start = 2**33
        end = start + media.BLOCK_BYTES + 512
        os.ftruncate(self.fd, end+512)
        os.pwrite(self.fd, b"A"*512, start-512)
        os.pwrite(self.fd, b"B"*512, end-512)
        os.pwrite(self.fd, b"C"*512, end)
        self.disk.allowed = (start, end)
        count, result = media.transfer(self.disk, (start, end), "zero", self.io)
        self.assertEqual((count, result.code), (end, 0))
        self.assertEqual(os.pread(self.fd, 512, start-512), b"A"*512)
        self.assertEqual(os.pread(self.fd, 1024, end-512), bytes(512)+b"C"*512)
