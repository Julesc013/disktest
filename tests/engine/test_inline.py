"""B15. Drive the actual PTY reader without exposing a device to the test."""
from contextlib import contextmanager
from dataclasses import replace
import io
import os
from pathlib import Path
import sys
import termios
import unittest
from unittest.mock import patch

from disktest import picker, terminal, policy
from disktest.model import Order, Unsafe
from disktest.output import Output, size
from .bench import Bench


def rows(count):
    job = Bench()
    job.image = Path("/dev/sda")
    disk = job.resolve("fictional")
    return picker.arrange(
        [picker.row(replace(disk, path=Path("/dev", f"sd{i}"), controller="/pci/ata1"))
         for i in range(1, count+1)] + [picker.row(disk, restriction="System")])


@contextmanager
def tty_output():
    master, slave = os.openpty()
    try:
        termios.tcsetwinsize(slave, (16, 95))
        original = termios.tcgetattr(slave)
        with (os.fdopen(os.dup(slave), "r") as inp, os.fdopen(os.dup(slave), "w") as screen,
              patch.object(sys, "stdin", inp), patch.dict(os.environ, TERM="xterm")):
            log = Output(None, screen, defer=True)
            assert terminal.available(log)
            try:
                with terminal.Panel(log) as panel:
                    yield master, panel
            finally:
                assert termios.tcgetattr(slave) == original
    finally:
        os.close(master)
        os.close(slave)


class InlinePicker(unittest.TestCase):
    def test_real_key_reader_and_single_durable_frame(self):
        for keys, count, name, inspect in (
                (b"\x1b[B\n", 8, "sd1", False), (b"\x1bOC\n", 48, "sd48", False),
                (b"h\n", 8, "sda", True), (b"hH10\n", 16, "sd10", False),
                (b"1\x7f2\n", 11, "sd2", False), (b"/dev/sda\n", 0, "/dev/sda", True),
                (b"\x1b[200~1\ny\n\x1b[201~2\n", 8, "sd2", False)):
            with self.subTest(keys=keys), tty_output() as (master, panel):
                os.write(master, keys)
                result = picker.select(panel, rows(count), False)
                self.assertEqual((result.reference, result.inspect_only), (name, inspect))
            self.assertEqual(panel.log.early, panel.plain)
            self.assertNotIn("\x1b", "".join(panel.log.early))

    def test_resize_eof_cancel_and_truncated_escape_restore_terminal(self):
        for key, error in ((b"q", Unsafe), (b"\x04", EOFError), (b"\x1b", Unsafe),
                           (b"\x1b[Zq", Unsafe), (b"", terminal.Resize)):
            with self.subTest(key=key), self.assertRaises(error), tty_output() as (master, panel):
                if key:
                    os.write(master, key)
                else:
                    termios.tcsetwinsize(master, (8, 60))
                picker.select(panel, rows(1), False)

    def test_refresh_invalid_number_and_new_generation(self):
        with tty_output() as (master, panel), patch.object(picker, "snapshot", return_value=rows(1)) as scan:
            os.write(master, b"r2\n\x1b[D\x1b[B\n")
            self.assertEqual(picker.select(panel, rows(8), True).reference, "sd1")
            self.assertEqual(scan.call_count, 1)

    def test_repeated_hide_reveal_uses_the_high_water_mark(self):
        large = [str(i) for i in range(14)]
        small = ["one", "two", "three"]
        self.assertEqual(terminal.patch([], large, 1).count("\n"), 13)
        self.assertEqual(terminal.patch(small, large, 2).count("\n"), 11)
        self.assertEqual(terminal.patch(large, large, 1), "")
        for update in (terminal.patch(large, small, 3), terminal.patch(small, large, 1, 14)):
            self.assertFalse(any(s in update for s in ("\n", "1049", "[2J", "[3J")))
        self.assertEqual(terminal.fit("粒粒粒粒", 5), "粒粒~")
        self.assertNotIn("\x1b", terminal.fit("x\x1b[3J", 32))
        self.assertEqual(size(2000000000000), "2,000,000,000,000 bytes (2 TB)")
        self.assertEqual(size(1048576, binary=True), "1,048,576 bytes (1 MiB)")


class InlineReview(unittest.TestCase):
    def trial(self, keys, order=Order("QO1", "Example", "zero", True)):
        from disktest.review import interactive
        job = Bench()
        job.image = Path("/dev/fictional")
        disk = job.resolve("fictional")
        plan = policy.resolve_order(disk, job.use(disk), job.observe(disk, "initial"), order)
        panel = unittest.mock.Mock(width=110, height=30)
        panel.key.side_effect = keys
        log = Output(None, io.StringIO(), defer=True)
        decision = interactive(plan, panel, log)
        self.assertEqual(job.preparations, 0)
        return decision

    def test_edits_consume_no_consent_and_require_fresh_approval(self):
        self.assertIsNone(self.trial(["enter"]))
        self.assertIsNone(self.trial(["paste", "enter"]))
        self.assertEqual(self.trial(["y", "e", "s", "enter"]).order.mode, "zero")
        self.assertIsNone(self.trial(["y", "up", "left", "down", "enter"]))
        self.assertEqual(self.trial(["c"]), "another")
        plan = self.trial(["up", "left", "up", "right", "up", "enter", "A", "B", "enter",
                           "down", "down", "down", "y", "enter"])
        self.assertEqual(plan.order, Order("QO1", "AB", "read", False))

    def test_new_policy_requires_new_decision(self):
        decision = self.trial(["up", "up", "up", "enter", "S", "U", "N", "enter"],
                              Order("QO1", "Example", "zero", True, True, ("waiver",)))
        self.assertEqual(decision, Order("QO1", "SUN", "zero", True))

    def test_plain_terminal_requires_fresh_start_after_review(self):
        from disktest.review import review
        job = Bench()
        job.image = Path("/dev/fictional")
        disk = job.resolve("fictional")
        plan = policy.resolve_order(disk, job.use(disk), job.observe(disk, "initial"),
                                    Order("QO1", "Example", "zero", True))
        for term in ("xterm", "dumb"):
            for stale, fresh, allowed in ((b"y\n", b"n\n", False), (b"n\n", b"y\n", True),
                                          (b"", b"\x1b[200~y\ny\n\x1b[201~", False)):
                master, slave = os.openpty()
                try:
                    termios.tcsetwinsize(slave, (30, 70))
                    original = termios.tcgetattr(slave)
                    with (os.fdopen(os.dup(slave), "r") as inp, os.fdopen(os.dup(slave), "w") as screen,
                          patch.object(sys, "stdin", inp), patch.dict(os.environ, TERM=term)):
                        log = Output(None, screen, defer=True)
                        write = screen.write
                        def respond(data):
                            count = write(data)
                            if "Start [y/N]" in data:
                                os.write(master, fresh)
                            return count
                        os.write(master, stale)
                        with patch.object(screen, "write", side_effect=respond):
                            self.assertEqual(review(plan, log) == plan, allowed, term)
                        self.assertEqual(termios.tcgetattr(slave), original)
                finally:
                    os.close(master)
                    os.close(slave)


class PickerColumns(unittest.TestCase):
    def test_left_edges_and_content_across_widths(self):
        from types import SimpleNamespace
        disk = replace(rows(1)[0].disk, controller="/pci/0000:05:00.0/host0/end_device-0:1",
                       model="界" * 20, transport="sata", medium="HDD", capacity_bytes=2000000000000)
        row = picker.arrange([picker.row(disk, place=("Slot", 4), mounts="/media/Data")])[0]
        for width in range(59, 200):
            panel = SimpleNamespace(width=width, height=16)
            lines = picker.frame(panel, [row], 0, 0, "", "")
            head, body = [s for s, _ in lines[1:3]]
            self.assertLessEqual(terminal.cells(body), width)
            for key, value in (("#", "1"), ("Device", "sd1"), ("Link", "SATA"),
                               ("Capacity", "2 TB"), ("Media", "HDD"), ("Use", "/media")):
                self.assertEqual(head.index(key), terminal.cells(body[:body.index(value)]), (head, body))
            if width >= 119:
                for value in ("0000:05:00.0", "Slot 4", "界", "/media/Data"):
                    self.assertIn(value, body)
            if width >= 159:
                self.assertIn("DEMO-42", body)

    def test_mounted_visible_only_with_h_and_never_replaces_first_choice(self):
        plain = rows(1)[0]
        mounted = picker.row(replace(plain.disk, path=Path("/dev/aaa")), mounts="/media/usb")
        items = picker.arrange([mounted, plain])
        self.assertEqual([(x.hidden, x.number) for x in items], [(False, 1), (True, 2)])
        for keys, name in [(b"2\nh2\n", "aaa"), (b"h1\n", "sd1"), (b"hH1\n", "sd1")]:
            with tty_output() as (master, panel):
                os.write(master, keys)
                choice = picker.select(panel, items, False)
            self.assertEqual(choice.reference, name)
            self.assertFalse(choice.inspect_only)

    def test_grouped_order_only_adds_fields_at_wider_sizes(self):
        order = "Device Capacity Media Sector Use Model Serial ID Host Controller Place Link Rate".split()
        previous = set()
        for width in range(51, 200):
            header = picker.table_line(picker.columns(width), " ", "#").split()[1:]
            self.assertEqual(header, [name for name in order if name in header])
            self.assertTrue(previous.issubset(header))
            previous = set(header)
            if width >= 79:
                self.assertTrue({"Model", "Controller", "Place"}.issubset(header))
            if width >= 99:
                self.assertIn("Rate", header)
        self.assertEqual(previous, set(order))

    def test_picker_export_is_one_80_column_snapshot_without_requery(self):
        with tty_output() as (master, panel), patch.object(picker, "snapshot") as scan:
            os.write(master, b"hH\x1b[B\n")
            selected = picker.select(panel, rows(10), False)
            scan.assert_not_called()
        transcript = panel.log.early
        self.assertEqual(selected.reference, "sd1")
        self.assertEqual(sum("Select drive" in line for line in transcript), 1)
        self.assertTrue(all(terminal.cells(line) <= 80 for line in transcript))
        self.assertIn(picker.table_line(picker.columns(80), " ", "#"), transcript)
        self.assertIn("Device > sd1", transcript)

    def test_capacity_keeps_its_unit_on_small_and_large_terminals(self):
        from types import SimpleNamespace
        item = rows(1)[0]
        for width in (59, 79, 99, 119, 159, 199):
            panel = SimpleNamespace(width=width, height=24)
            for amount, text in ((138412032, "138.41 MB"), (960200000000, "960.2 GB")):
                disk = replace(item.disk, capacity_bytes=amount)
                line = picker.frame(panel, [replace(item, disk=disk)], -1, 0, "", "")[2][0]
                self.assertIn(text, line)

    def test_down_from_refresh_reaches_one_with_remote_rows_above_it(self):
        local = picker.row(replace(rows(1)[0].disk, transport="sata"))
        remote = picker.row(replace(local.disk, path=Path("/dev/fc"),
                                    controller="/host0/rport-0:0-1/target0:0:1"))
        for items, keys, name in (([local, remote], b"\x1b[B\n", "sd1"),
                                  ([local, remote], b"\x1b[B\x1b[A\n", "fc"),
                                  ([remote], b"\x1b[B\n", "fc")):
            with tty_output() as (master, panel):
                os.write(master, keys)
                choice = picker.select(panel, picker.arrange(items), False)
            self.assertEqual((choice.reference, choice.inspect_only), (name, name == "fc"))
