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


class ReturnWitness(unittest.TestCase):
    def test_join_requires_one_descriptor_in_one_process_on_the_right_disk(self):
        from .guest.trace_guard import check_resume
        first = ("lseek(8</dev/sdx>, 0, SEEK_SET) = 0\n"
                 "lseek(8</dev/sdx>, 0, SEEK_CUR) = 4096\n")
        last = ("lseek(8</dev/sdx>, 4096, SEEK_SET) = 4096\n"
                "lseek(8</dev/sdx>, 0, SEEK_CUR) = 16384\n")
        check_resume([first + last], "/dev/sdx", 16384, 4096)
        for trace in ([first, last], [first + last.replace("8<", "7<")],
                      [first + last.replace("sdx", "sdy")],
                      [first + last.replace("4096", "0")],
                      [first + last.replace("4096", "8192")],
                      [first + last.replace("16384", "12288")]):
            with self.subTest(trace=trace), self.assertRaises(RuntimeError):
                check_resume(trace, "/dev/sdx", 16384, 4096)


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
