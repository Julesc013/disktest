"""A04/A09/A12. A short-lived writer need not leave an open descriptor."""
from contextlib import contextmanager, ExitStack
import os
from unittest import TestCase
from unittest.mock import patch

from disktest import linux_station
from .test_linux_station import connected, inject_media_change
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
        order, image, *_ = stack.enter_context(connected(**options))
        yield order, with_stat.file, image


class BlockAccounting(TestCase):
    def test_writer_watch_stays_revoked_and_unavailable_watch_never_submits(self):
        with connected() as (order, image, lease, state, requests):
            watch = lease.watch
            with open(state["generic"], "r+b"):
                pass
            for _ in range(2):
                with self.assertRaises(PermissionError):
                    watch.check()
        with patch.object(linux_station, "_WriterWatch", side_effect=OSError("no watch slots")), \
                patch.object(os, "pwritev") as write:
            with self.assertRaises(OSError), connected():
                self.fail("opened a station after losing its writer watch")
            write.assert_not_called()

    def test_brief_writer_cannot_hide_behind_balanced_host_counters(self):
        from disktest import sas_order
        from .test_write_overlap import peer_write
        unit = 4096
        for case in ("clean", "reader", "balanced", "undercount", "link", "generic"):
            with self.subTest(case=case), patch.object(sas_order._Owned, "_file_version", return_value=None), \
                    observed(unit=unit) as (order, stat, image):
                ui = prepare(order, "write")
                writes, issue = [], os.pwritev
                def submit(fd, parts, offset):
                    count = issue(fd, parts, offset)
                    writes.append(count)
                    if len(writes) == 2:
                        if case in ("balanced", "undercount", "link"):
                            path = image
                            if case == "link":
                                path = image.with_name("other-name")
                                os.link(image, path)
                            peer_write(path, 48*unit)
                        elif case == "generic":
                            # A transient independent writable description, invisible at both surveys.
                            with open("/proc/self/fd/%d" % order.owner.command_pins[0], "r+b"):
                                pass
                        elif case == "reader":
                            with image.open("rb"):
                                pass
                    stats(stat, 100+sum(writes)//512-int(case == "undercount" and len(writes) >= 2), 9)
                    return count
                with patch.object(os, "pwritev", submit):
                    session = run(order, ui)
                if case in ("clean", "reader"):
                    self.assertEqual(session.decision().grade, "PASS")
                else:
                    self.assertIsNone(session.decision().grade)
                    self.assertTrue(session.lost)
                    self.assertEqual(len(writes), 2)
                    if case != "generic":
                        self.assertEqual(image.read_bytes()[48*unit], ord("X"))

    def test_excess_during_write_and_discard_after_last_check_cost_custody(self):
        for unit in (512, 4096):
            for event in ("ordinary", "foreign", "discard", "reset", "gone", "invalid"):
                with self.subTest(unit=unit, event=event), observed(unit=unit) as (order, stat, _):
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
            with self.subTest(foreign=foreign), observed(unit=4096) as (order, stat, _):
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

    def test_failed_write_has_to_prove_previously_written_content_even_with_silent_counters(self):
        import errno
        from disktest.evidence import replay
        unit = 4096
        for partial,foreign in ((0,True),(1,True),(15,True),(1,False),(0,False),(0,"silent")):
            with self.subTest(partial=partial,foreign=foreign), observed(
                    unit=unit,blocks=64,window=64*unit,request_bytes=16*unit) as (order,stat,image):
                ui = prepare(order,"write")
                write, read = os.pwritev, os.preadv
                seen, checks = [], []
                sectors = 100

                def interfere(fd, data, offset):
                    nonlocal sectors
                    ticket = ui.session.active
                    if ticket.action.method=="zero" and offset==48*unit and not seen:
                        seen.append(offset)
                        self.assertEqual(sum(map(len,data)),16*unit)
                        if partial:
                            with memoryview(data[0]) as view:
                                self.assertEqual(write(fd,[view[:partial*unit]],offset),partial*unit)
                        if foreign:
                            inject_media_change(write, fd, 30*unit, unit)
                        sectors += (partial+int(foreign is True))*unit//512
                        stats(stat,sectors,9)
                        raise OSError(errno.EIO,"partial completion")
                    size = write(fd,data,offset)
                    sectors += size//512
                    stats(stat,sectors,9)
                    return size

                def observe(fd, data, offset):
                    size = read(fd,data,offset)
                    if ui.session and ui.session.active and ui.session.active.action.method=="readback":
                        checks.append((offset,size))
                    return size

                with patch.object(os, "pwritev", interfere), patch.object(os, "preadv", observe):
                    s = run(order,ui)
                self.assertEqual(seen,[48*unit])
                self.assertFalse(s.lost)
                self.assertTrue(replay(order.owner._records,s.journal_witness).verified)
                if foreign:
                    self.assertNotEqual(s.decision().grade,"PASS")
                    self.assertIn("readback",s.decision().missing)
                    self.assertTrue(any(lo<=30*unit<lo+n for lo,n in checks))
                else:
                    self.assertTrue(s.decision().complete)
                    self.assertEqual(sum(size for _,size in checks),64*unit)

    def test_counter_sampling_follows_admission_and_completion_not_descriptor_poll_count(self):
        from .test_direct_order import step, launch
        for conflict in (False, True):
            with self.subTest(conflict=conflict), observed(unit=4096) as (order,stat,image):
                ui = prepare(order,"write")
                s = order.start(ui,ui.preview)
                step(order,s)
                ticket = launch(s)
                with order.transfer(ticket,lambda:False) as job:
                    owner = order.owner
                    dispatch = owner.check_dispatch
                    def gate():
                        if conflict:
                            stats(stat,108,9)
                        dispatch()
                    with patch.object(owner,"check_dispatch",gate), \
                            patch.object(linux_station,"_changes",wraps=linux_station._changes) as calls, \
                            patch.object(owner.binding,"observe",wraps=owner.binding.observe) as views:
                        job.poll(s.clock)
                    self.assertEqual(any(image.read_bytes()),not conflict)
                    if not conflict:
                        # One per complete binding, final gate and write return.
                        self.assertLessEqual(calls.call_count,views.call_count+2)
                        self.assertGreaterEqual(calls.call_count,2)
