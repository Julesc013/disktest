"""R10-26. Cooperative admission on private host files, no devices."""
from contextlib import ExitStack
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from disktest import ownership_locks, runtime_errors
from support.read_faults import ReadFaultRunner
from support.workflow import session


def endpoint(pci, host, name):
    return SimpleNamespace(sys_path="/sys/devices/pci0000:00/0000:00:01.0/" + pci
                           + "/host%d/target%d:0:0/%d:0:0:0/block/" % (host, host, host) + name)


class ControllerPacingTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def turn(self, controller):
        return ownership_locks.ProbeTurn(controller, directory=self.root, require_root=False)

    def test_nearest_pci_endpoint_groups_paths_without_using_drive_labels(self):
        key = ownership_locks.controller_scope
        a = endpoint("0000:03:00.0", 1, "sda")
        b = endpoint("0000:03:00.0", 5, "sdb")
        c = endpoint("0000:04:00.0", 1, "sda")
        self.assertTrue(key(a))
        self.assertEqual(key(a), key(b))
        self.assertNotEqual(key(a), key(c))
        for path in ("", "/sys/devices/virtual/block/dm-0", "/tmp/0000:03:00.0/host1",
                     "/sys/devices/../0000:03:00.0/host1", "/sys/devices/SYNTHETIC/0000:03:00.0/sda"):
            self.assertFalse(key(SimpleNamespace(sys_path=path)))

    def test_shared_and_independent_turns_retain_fifo_order_after_cancellation(self):
        for count in (1, 2, 8, 16):
            for groups in sorted({1, 2, count}):
                with self.subTest(count=count, groups=groups), ExitStack() as stack:
                    turns = [stack.enter_context(self.turn("host%d" % (i % groups))) for i in range(count)]
                    for i, turn in enumerate(turns):
                        self.assertEqual(turn.ahead(), i // groups)
                    if count > 2:
                        turns[2].close()
                    remaining = [i for i in range(count) if i != 2 or count <= 2]
                    while remaining:
                        for i in reversed(remaining):
                            ahead = sum(j < i and j % groups == i % groups for j in remaining)
                            self.assertEqual(turns[i].ahead(), ahead)
                        turns[remaining.pop(0)].close()

    def test_inherited_ticket_prevents_barging_and_process_exit_releases_it(self):
        with self.turn("host3") as first, self.turn("host3") as later:
            self.assertEqual(first.ahead(), 0)
            self.assertEqual(later.ahead(), 1)
            with subprocess.Popen([sys.executable, "-I", "-S", "-c", "import sys; sys.stdin.read(1)"],
                                  pass_fds=(first.fd,), stdin=subprocess.PIPE) as proc:
                first.close()
                self.assertEqual(later.ahead(), 1)
                proc.stdin.close()
                self.assertEqual(proc.wait(timeout=10), 0)
            self.assertEqual(later.ahead(), 0)

    def test_missing_own_ticket_and_unsafe_queue_directory_are_never_admission(self):
        with self.turn("host4") as first:
            self.assertEqual(first.ahead(), 0)
            ticket, = [p for p in self.root.rglob("*") if p.is_file()]
            ticket.unlink()
            with self.assertRaises(runtime_errors.CheckError):
                first.ahead()
        self.root.chmod(0o777)
        with self.assertRaises(runtime_errors.CheckError), self.turn("host4") as turn:
            turn.ahead()

    def test_real_recovery_coordinator_waits_before_reserving_each_probe(self):
        waits = []
        entries = []
        class Busy:
            fd = None
            def __init__(self, *args):
                self.polls = 0

            def __enter__(self):
                return self

            def __exit__(self, *args):
                entries.append(self.polls)

            def ahead(self):
                self.polls += 1
                return 1 if self.polls == 1 else 0

        with patch.object(ownership_locks, "probe_turn", Busy), \
                patch("disktest.execution_flow.Execution.idle_wait", side_effect=lambda s, label: waits.append(s)):
            outcome, runner, _, flow = session("hpe-hdd", runner_class=ReadFaultRunner)
        self.assertEqual(outcome.disposition, "pass")
        self.assertEqual(len(entries), len(runner.read_attempts) - 1)
        self.assertEqual(entries, [2] * 6)
        self.assertEqual(len(waits), len(entries))
        self.assertEqual(flow.fault_budget.regions[0].rounds, len(entries))
        self.assertTrue(flow.evidence.current_post())
