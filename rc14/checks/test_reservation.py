"""A23/A28/A29. Exercise actual private allocation, rotation and refusal."""
from pathlib import Path
import errno
import os
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from .. import evidence
from .test_segments import dispatch


class Reservation(TestCase):
    def test_two_orders_cannot_both_rely_on_the_same_free_bytes(self):
        with TemporaryDirectory() as base:
            dirs = [Path(base)/str(i) for i in range(2)]
            for path in dirs:
                path.mkdir(mode=0o700)
            with evidence.new_journal(dirs[0], limit=8192, segments=3, reserve=True) as store:
                entries = list(dirs[0].iterdir())
                self.assertEqual(len(entries), 3)
                for path in entries:
                    self.assertEqual(path.stat().st_size, 0)
                    self.assertGreaterEqual(path.stat().st_blocks*512, 8192)
                with patch.object(evidence, "_allocate", side_effect=OSError(errno.ENOSPC, "full")):
                    with self.assertRaises(OSError), evidence.new_journal(dirs[1], reserve=True):
                        self.fail("second admission borrowed reserved space")
                with patch("os.fstatvfs", side_effect=AssertionError("must use the reservation")):
                    store.check_capacity(12)
                    with self.assertRaises(PermissionError):
                        store.check_capacity(13)
                    for i in range(1, 17):
                        tail = dispatch(store, i)
                self.assertTrue((dirs[0]/(evidence.EVIDENCE_NAME+".0001")).exists())
                self.assertEqual(evidence.replay(dirs[0], tail).history, store.history)
            self.assertTrue(all(p.stat().st_size > 0 for p in dirs[0].iterdir()))

    def test_lost_allocation_and_substitution_fail_before_intent(self):
        for replace in (True, False):
            with self.subTest(replace=replace), TemporaryDirectory() as base:
                with evidence.new_journal(base, limit=8192, segments=2, reserve=True) as store:
                    first = dispatch(store, 1)
                    future, = [p for p in Path(base).iterdir() if p.name != evidence.EVIDENCE_NAME]
                    if replace:
                        future.rename(Path(base)/"moved")
                        future.write_bytes(b"foreign")
                    else:
                        future.write_bytes(bytes(32))
                    with self.assertRaises((OSError, ValueError)):
                        store.check_capacity(3)
                    with self.assertRaises((OSError, ValueError)):
                        dispatch(store, 2)
                    self.assertEqual(evidence.replay(base, first).history.last.ticket, 1)
                if replace:
                    self.assertEqual(future.read_bytes(), b"foreign")

    def test_no_caller_can_pass_an_unreserved_or_foreign_store_as_reserved(self):
        with TemporaryDirectory() as directory:
            with evidence.new_journal(directory) as store:
                with self.assertRaises(PermissionError):
                    store.require_reservation(directory)
        with TemporaryDirectory() as directory, TemporaryDirectory() as other:
            with evidence.new_journal(directory, reserve=True) as store:
                store.require_reservation(directory)
                with self.assertRaises(PermissionError):
                    store.require_reservation(other)
