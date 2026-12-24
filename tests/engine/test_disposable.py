"""W14-03. Test opened identity, ownership and receipts on disposable files."""
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch
import errno
import fcntl
import os
import stat
import unittest

from disktest.disposable import BindingChanged, UncertainWrite, disposable_file


@contextmanager
def replace_name(path, replacement):
    original = path.with_name("moved-original")
    path.rename(original)
    try:
        replacement(path)
        yield
    finally:
        if path.exists() or path.is_symlink():
            path.unlink()
        original.rename(path)


class DisposableBinding(unittest.TestCase):
    def test_private_creation_single_lease_and_exit(self):
        with disposable_file(32) as target:
            path = target.path
            self.assertEqual(stat.S_IMODE(path.parent.stat().st_mode), 0o700)
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
            self.assertTrue(stat.S_ISREG(path.stat().st_mode))
            fd = os.open(path, os.O_RDWR)
            try:
                with self.assertRaises(BlockingIOError):
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            finally:
                os.close(fd)
            self.assertEqual(target.read(0, 32), bytes(32))
            self.assertEqual(target.write(0, b"abcd").span, (0, 4))
        self.assertFalse(path.parent.exists())
        with self.assertRaises(BindingChanged):
            target.write(0, b"new")

    def test_exact_range_and_malformed_requests(self):
        for size in (False, 0, -1, 16 * 1024 * 1024 + 1):
            with self.subTest(size=size), self.assertRaises(ValueError), disposable_file(size):
                self.fail("invalid target was created")
        with disposable_file(16) as target:
            for bad_offset, data in ((True, b"a"), (-1, b"a"), (16, b"a"), (15, b"ab"),
                                     (0, b""), (0, "a"), (0, bytearray(b"a"))):
                with self.subTest(offset=bad_offset, data=data), self.assertRaises(ValueError):
                    target.write(bad_offset, data)
            for offset, length in ((0, True), (0, 0), (14, 3), (16, 1)):
                with self.subTest(offset=offset, length=length), self.assertRaises(ValueError):
                    target.read(offset, length)
            self.assertEqual(target.read(0, 16), bytes(16))
            self.assertEqual(target.write(14, b"en").span, (14, 16))
            self.assertEqual(target.read(14, 2), b"en")

    def test_same_size_substitute_and_symbolic_alias_receive_no_effect(self):
        for symlink in (False, True):
            with self.subTest(symlink=symlink), disposable_file(16) as target:
                path = target.path
                original = path.with_name("moved-original")
                def replacement(name):
                    if symlink:
                        name.symlink_to(original)
                    else:
                        name.write_bytes(b"x" * 16)
                with replace_name(path, replacement):
                    before = path.read_bytes()
                    with self.assertRaises(BindingChanged):
                        target.write(0, b"never")
                    with self.assertRaises(BindingChanged):
                        target.read(0, 1)
                    self.assertEqual(path.read_bytes(), before)
                    self.assertEqual(original.read_bytes(), bytes(16))
                with self.assertRaises(BindingChanged):
                    target.write(0, b"never")
                self.assertEqual(path.read_bytes(), bytes(16))

    def test_hard_link_and_geometry_change_refuse_dispatch(self):
        for alias in (True, False):
            with self.subTest(alias=alias), disposable_file(16) as target:
                name = target.path.with_name("alias")
                if alias:
                    os.link(target.path, name)
                else:
                    with target.path.open("r+b") as other:
                        other.truncate(15)
                try:
                    with self.assertRaises(BindingChanged):
                        target.write(0, b"never")
                    self.assertEqual(target.path.read_bytes(), bytes(16 if alias else 15))
                finally:
                    if alias:
                        name.unlink()

    def test_workspace_name_replacement_refuses_and_preserves_replacement(self):
        folder = None
        detached = None
        try:
            with disposable_file(16) as target:
                folder = target.path.parent
                detached = folder.with_name(folder.name + "-detached")
                folder.rename(detached)
                folder.mkdir(mode=0o700)
                target.path.write_bytes(b"x" * 16)
                with self.assertRaises(BindingChanged):
                    target.write(0, b"never")
                self.assertEqual((detached / target.path.name).read_bytes(), bytes(16))
            self.assertEqual((folder / target.path.name).read_bytes(), b"x" * 16)
            self.assertEqual(list(detached.iterdir()), [])
        finally:
            if folder is not None and folder.is_dir():
                if target.path.exists():
                    target.path.unlink()
                folder.rmdir()
            if detached is not None and detached.is_dir():
                (detached / target.path.name).unlink(missing_ok=True)
                detached.rmdir()

    def test_receipt_absent_after_interrupt_at_sync(self):
        with disposable_file(16) as target:
            with patch("os.fsync", side_effect=KeyboardInterrupt):
                with self.assertRaises(KeyboardInterrupt):
                    target.write(1, b"abc")
            self.assertEqual(target.read(1, 3), b"abc")
            with self.assertRaises(UncertainWrite) as pending:
                target.write(4, b"def")
            self.assertEqual(pending.exception.span, (1, 4))

    def test_short_write_advances_only_by_observed_prefix(self):
        native = os.pwrite
        native_sync = os.fsync
        writes = []
        sync = []
        with disposable_file(16) as target:
            def short(fd, span, offset):
                writes.append((offset, bytes(span)))
                return native(fd, span[:2], offset)
            def sync_file(fd):
                sync.append(os.pread(fd, 5, 3))
                native_sync(fd)
            with patch("os.fsync", side_effect=sync_file), patch("os.pwrite", side_effect=short):
                receipt = target.write(3, b"abcde")
            self.assertEqual(writes, [(3, b"abcde"), (5, b"cde"), (7, b"e")])
            self.assertEqual(sync, [b"abcde"])
            self.assertEqual(receipt.span, (3, 8))
            self.assertEqual(target.path.read_bytes(), bytes(3) + b"abcde" + bytes(8))

    def test_malformed_short_progress_never_advances_to_another_offset(self):
        for amount in (True, 1.0, None, "1", 0, -1, 4):
            with self.subTest(amount=amount), disposable_file(16) as image, \
                    patch("os.pwrite", return_value=amount) as submit:
                with self.assertRaises(UncertainWrite) as error:
                    image.write(3, b"abc")
                self.assertEqual(error.exception.span, (3, 6))
                submit.assert_called_once()
                with self.assertRaises(UncertainWrite):
                    image.barrier()

    def test_sync_error_records_possible_interval_and_prevents_retry(self):
        with disposable_file(16) as target:
            with patch("os.fsync", side_effect=OSError(errno.EIO, "sync failed")):
                with self.assertRaises(UncertainWrite) as failure:
                    target.write(3, b"abc")
            self.assertEqual(failure.exception.span, (3, 6))
            self.assertEqual(failure.exception.__cause__.errno, errno.EIO)
            self.assertEqual(target.read(3, 3), b"abc")
            with patch("os.pwrite", side_effect=AssertionError("write retried")):
                with self.assertRaises(UncertainWrite):
                    target.write(3, b"abc")

    def test_path_replacement_during_write_cannot_earn_receipt(self):
        pwrite = os.pwrite
        with disposable_file(16) as target:
            original = target.path.with_name("moved-original")
            def replace_after_prefix(fd, span, offset):
                result = pwrite(fd, span[:2], offset)
                target.path.rename(original)
                target.path.write_bytes(b"x" * 16)
                return result
            try:
                with patch("os.pwrite", side_effect=replace_after_prefix) as writer:
                    with self.assertRaises(UncertainWrite) as failure:
                        target.write(3, b"abcd")
                self.assertEqual(writer.call_count, 1)
                self.assertEqual(failure.exception.span, (3, 7))
                self.assertIsInstance(failure.exception.__cause__, BindingChanged)
                self.assertEqual(target.path.read_bytes(), b"x" * 16)
                self.assertEqual(original.read_bytes(), bytes(3) + b"ab" + bytes(11))
            finally:
                if original.exists():
                    target.path.unlink()
                    original.rename(target.path)


if __name__ == "__main__":
    unittest.main()
