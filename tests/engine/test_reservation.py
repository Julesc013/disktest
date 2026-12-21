"""A23/A28/A29. Exercise actual private allocation, rotation and refusal."""
from dataclasses import replace
from pathlib import Path
import errno
import os
from time import sleep
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from disktest import evidence
from .test_segments import dispatch
from .test_evidence import INTENT


class Reservation(TestCase):
    def test_two_orders_cannot_both_rely_on_the_same_free_bytes(self):
        with TemporaryDirectory() as base:
            dirs = [Path(base)/str(i) for i in range(2)]
            for path in dirs:
                path.mkdir(mode=0o700)
            with evidence.new_journal(dirs[0], limit=8192, segments=3, reserve=True) as store:
                entries = list(dirs[0].iterdir())
                self.assertEqual(len(entries), 1)
                self.assertEqual(len(store._future), 2)
                for fd, _ in store._future.values():
                    self.assertEqual(os.fstat(fd).st_nlink, 0)
                    self.assertGreaterEqual(os.fstat(fd).st_blocks*512, 8192)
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

    def test_a_new_file_is_never_unlinked_at_rotation_or_release(self):
        with TemporaryDirectory() as base:
            foreign = Path(base)/".reserve-0001"
            with evidence.new_journal(base, limit=8192, segments=3, reserve=True) as store:
                self.assertFalse(foreign.exists())
                foreign.write_bytes(b"sibling")
                for n in range(1, 17):
                    dispatch(store, n)
            self.assertEqual(foreign.read_bytes(), b"sibling")

    def test_reserved_prefix_and_future_are_checked_again_at_dispatch(self):
        for loss in ("renamed", "rewritten", "future"):
            with self.subTest(loss=loss), TemporaryDirectory() as base:
                with evidence.new_journal(base, limit=8192, segments=4, reserve=True) as store:
                    for n in range(1, 17):
                        dispatch(store, n)
                    prefix = Path(base)/evidence.EVIDENCE_NAME
                    item = replace(INTENT, ticket=17)
                    tail = store.intent(item)
                    if loss == "renamed":
                        prefix.rename(Path(base)/"moved")
                        prefix.write_bytes(b"sibling")
                    elif loss == "rewritten":
                        with prefix.open("r+b") as f:
                            f.write(b"different")
                    else:
                        self.assertTrue(store._future)
                        for fd, _ in store._future.values():
                            os.ftruncate(fd, 128)
                    with self.assertRaises(OSError):
                        store.check_intent(item, tail)
                    store.settlement(evidence.Settlement(item, "unknown"))
                    self.assertTrue(store.history.unresolved)
                    with self.assertRaises(OSError):
                        store.require_reservation(base)
                if loss == "renamed":
                    self.assertEqual(prefix.read_bytes(), b"sibling")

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

    def test_exit_immediately_after_link_leaves_no_extra_name_or_unusable_prefix(self):
        with TemporaryDirectory() as base:
            pid = os.fork()
            if not pid:
                try:
                    link = os.link
                    def interrupt(*args, **kwargs):
                        link(*args, **kwargs)
                        os._exit(0)
                    with evidence.new_journal(base, limit=3650, segments=8, reserve=True) as store:
                        dispatch(store, 1)
                        with patch("os.link", side_effect=interrupt):
                            dispatch(store, 2)
                finally:
                    os._exit(1)
            self.assertEqual(os.waitpid(pid, 0)[1], 0)
            self.assertEqual(len(list(Path(base).iterdir())), 2)
            retained = evidence.replay(base)
            self.assertIsNone(retained.problem)
            self.assertEqual(len(retained.observed), 2)
            self.assertEqual(retained.observed[-1].effect, "complete")

    def test_settling_an_effect_cannot_make_a_modified_active_prefix_current(self):
        with TemporaryDirectory() as base, evidence.new_journal(base, reserve=True) as store:
            dispatch(store, 1)
            item = replace(INTENT, ticket=2)
            witness = store.intent(item)
            store.check_intent(item, witness)
            sleep(0.02)  # distinguish ctime on millisecond-resolution filesystems
            with (Path(base)/evidence.EVIDENCE_NAME).open("r+b") as edit:
                edit.write(b"JUNK")
                edit.flush()
                os.fsync(edit.fileno())
            with self.assertRaises(OSError):
                store.settlement(evidence.Settlement(item, "complete", item.span))
            self.assertTrue(store.history.outstanding)
            self.assertFalse(evidence.replay(base, witness).verified)

    def test_collision_after_allocation_invalidates_approval_and_dispatch(self):
        with TemporaryDirectory() as base, evidence.new_journal(base, segments=2, reserve=True) as store:
            witness = store.intent(INTENT)
            foreign = Path(base)/(evidence.EVIDENCE_NAME+".0001")
            foreign.write_bytes(b"foreign")
            with self.assertRaises(OSError):
                store.require_reservation(base)
            with self.assertRaises(OSError):
                store.check_capacity(12)
            with self.assertRaises(OSError):
                store.check_intent(INTENT, witness)
            store.settlement(evidence.Settlement(INTENT,"unknown"))
            self.assertEqual(foreign.read_bytes(), b"foreign")


class DirectReservation(TestCase):
    def test_combined_admission_precedes_disk_open_and_file_creation(self):
        from types import SimpleNamespace
        from disktest import sas_order
        from disktest.simulation.direct_fixture import trial, Station
        for tests, polls in ((0, 0), (2, 8), (2, 4096)):
            for unit in (4096, 65536):
                # Two independent one MiB segments, one eight MiB native
                # stream, plus twenty KiB per poll per approved diagnostic.
                amount = (2 << 20) + (8 << 20) + tests*polls*(20 << 10)
                fragments = (amount+unit-1)//unit
                for available in (fragments-1, fragments):
                    with self.subTest(tests=tests, polls=polls, unit=unit, available=available), \
                            TemporaryDirectory() as directory:
                        root = Path(directory)
                        stats = SimpleNamespace(f_frsize=unit, f_bavail=available, f_bfree=fragments*4)
                        firmware = Station() if tests else None
                        with patch.object(os, "fstatvfs", return_value=stats), \
                                patch.object(sas_order, "_hold", wraps=sas_order._hold) as held:
                            context = trial(records=root, firmware=firmware, polls=polls)
                            if available < fragments:
                                with self.assertRaisesRegex(PermissionError, "private evidence"), context:
                                    self.fail("admitted an underfunded evidence store")
                                held.assert_not_called()
                                self.assertEqual(list(root.iterdir()), [])
                            else:
                                with context as (order, image, *rest):
                                    held.assert_called_once()
                                    self.assertFalse(any(image.read_bytes()))
                                    self.assertEqual(order.recorder.limit, amount-(2 << 20))
                                    order.owner.journal.require_reservation(root)

    def test_a_free_space_estimate_never_substitutes_for_actual_allocation(self):
        from disktest.simulation.direct_fixture import trial
        from disktest import sas_record
        with patch.object(sas_record, "_allocate", side_effect=OSError(errno.ENOSPC, "racing allocation")), \
                patch.object(os, "pwritev") as write, self.assertRaises(OSError), trial():
            self.fail("accepted failed native allocation")
        write.assert_not_called()
