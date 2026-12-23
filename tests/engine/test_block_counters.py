"""A04/A09/A12. A short-lived writer need not leave an open descriptor."""
from contextlib import contextmanager, ExitStack
import os
from unittest import TestCase
from unittest.mock import patch

from disktest import linux_station
from .test_linux_station import connected
from .test_direct_order import prepare, run


def stats(path, written, discarded=0, reads=0):
    fields = [0] * 17
    fields[2], fields[6], fields[13] = reads, written, discarded
    path.write_text(" ".join(map(str, fields)) + "\n")


@contextmanager
def observed(**options):
    original = linux_station.attachment

    def with_stat(root, device):
        stat = root/"dev"/"block"/("%d:%d" % device)/"stat"
        if not hasattr(with_stat, "file"):
            with_stat.file = stat
            stats(stat, 100, 9)
        return original(root, device)

    with ExitStack() as stack:
        stack.enter_context(patch.object(linux_station, "attachment", with_stat))
        order, *_ = stack.enter_context(connected(**options))
        yield order, with_stat.file


class BlockAccounting(TestCase):
    def test_excess_during_write_and_discard_after_last_check_cost_custody(self):
        for unit in (512, 4096):
            for event in ("ordinary", "foreign", "discard", "reset", "gone", "invalid"):
                with self.subTest(unit=unit, event=event), observed(unit=unit) as (order, stat):
                    ui = prepare(order, "verify")
                    direct = os.pwritev
                    writes = []

                    def write(*args):
                        size = direct(*args)
                        writes.append(size)
                        count = 100 + sum(writes)//512
                        if event == "gone":
                            stat.unlink(missing_ok=True)
                        elif event == "invalid":
                            stat.write_text("0 1 2\n")
                        else:
                            stats(stat, 0 if event == "reset" else count + int(event == "foreign"),
                                  9 + int(event == "discard"), reads=173)
                        return size

                    with patch.object(os, "pwritev", write):
                        s = run(order, ui)
                    if event == "ordinary":
                        self.assertGreater(len(writes), 1)
                        self.assertTrue(s.decision().complete)
                        self.assertEqual(s.decision().grade, "PASS")
                    else:
                        self.assertEqual(writes, [unit])
                        self.assertTrue(s.lost)
                        self.assertIsNone(s.decision().grade)

    def test_unused_allowance_cannot_hide_a_later_write(self):
        for foreign in (False, True):
            with self.subTest(foreign=foreign), observed(unit=4096) as (order, stat):
                ui = prepare(order, "read")
                read, write = os.preadv, os.pwritev
                writes = []

                def record(*args):
                    writes.append(write(*args))
                    return writes[-1]

                def compete(*args):
                    size = read(*args)
                    if writes:
                        stats(stat, 100+int(foreign), 9, reads=1234)
                    return size

                with patch.object(os, "pwritev", record), patch.object(os, "preadv", compete):
                    s = run(order, ui)
                self.assertIs(s.lost, foreign)
                self.assertEqual(s.decision().grade, None if foreign else "PASS")
