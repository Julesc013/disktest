"""W14-01/04 · A04/A09/A12. Exercise native acquisition, transfer and closure."""
from contextlib import contextmanager
import ctypes
import mmap
import os
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from disktest import direct_io, linux_station
from disktest.evidence import replay
from disktest.execution import run_session
from disktest.simulation.direct_fixture import SolidStation, trial
from .test_direct_order import prepare, run
from .test_linux_station import connected, ALL


def address(value):
    return ctypes.addressof(ctypes.c_char.from_buffer(value))


@contextmanager
def page_aligned(fd, length):
    """Return a legal page-aligned base that misses a larger logical boundary."""
    unit = 65536
    with mmap.mmap(fd, length+unit) as area:
        off = (mmap.PAGESIZE-address(area)) % unit
        with memoryview(area)[off:off+length] as view:
            yield view


class StationGeometry(TestCase):
    def test_logical_alignment_of_every_submitted_vector(self):
        for unit, mode in ((4096, "write"), (8192, "verify"), (65536, "write")):
            calls = []
            def checked(issue):
                def submit(fd, parts, offset):
                    if offset % unit or any(address(p) % unit or len(p) % unit for p in parts):
                        raise OSError(22, "misaligned direct submission")
                    calls.append((issue.__name__, len(parts)))
                    return issue(fd, parts, offset)
                return submit
            maps = SimpleNamespace(mmap=page_aligned, PAGESIZE=mmap.PAGESIZE)
            with self.subTest(unit=unit), patch.object(direct_io, "mmap", maps), \
                    patch.object(os, "preadv", checked(os.preadv)), \
                    patch.object(os, "pwritev", checked(os.pwritev)), trial(unit=unit, blocks=129) as row:
                session = run(row[0], prepare(row[0], mode, tail=True))
                self.assertEqual(session.decision().grade, "PASS")
                self.assertEqual({name for name, _ in calls}, {"preadv", "pwritev"})
                self.assertEqual(replay(row[2], session.journal_witness).history.review.decision, session.decision())

    def test_ssd_directory_and_wear_are_distinct_measurements(self):
        with patch.object(linux_station.LinuxLease, "observe_spare", SolidStation.observe_spare, create=True):
            for directory, verify in (("000000080002030506101118", True), ("0000000700020306101118", False)):
                with self.subTest(verify=verify), connected(unit=4096, ssd=True,
                        issue={"supported":bytes.fromhex(directory)}) as (order, _, _, _, requests):
                    ui = prepare(order, "read")
                    # A bad baseline can otherwise wait indefinitely for new evidence.
                    run_session(lambda: order.start(ui, ui.preview), submit=order.submit,
                                transfer=order.transfer, show=None, prompt=None, repaint=None,
                                interactive=False, suspend=lambda s: bool(s.sequence and not s.scsi_counters)
                                or s.lost or s.sequence > 16)
                    session = ui.session
                    self.assertEqual(session.decision().grade, "PASS")
                    self.assertEqual(len(session.scsi_counters), 3 + int(verify))
                    self.assertEqual("verify-errors" in requests, verify)
                    self.assertEqual(session.plan.target.media, "ssd")
            with self.assertRaises((PermissionError, ValueError)), connected(unit=4096, ssd=True,
                    issue={"supported":ALL}):
                self.fail("absent advertised endurance capability accepted")
