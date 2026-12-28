"""A13/A16–A24. What was actually attempted on the held, fictional station?"""
import ctypes
import errno
import os
from unittest import TestCase
from unittest.mock import patch

from disktest import sas_wire
from disktest.controls import Command
from disktest.execution import control
from disktest.procedure import EXTENDED_SELF_TEST as EXT
from .test_direct_order import prepare, step
from .test_health_gaps import finish
from .test_sat_order import disk, open_order, pages
from .test_station_diagnostics import order


class OrderedWork(TestCase):
    def test_skip_excludes_only_the_named_operation(self):
        cases = (("smart", "write"), ("smart", "compare"), ("read", "read"),
                 ("read", "compare"), ("write", "zero"), ("verify", "readback"),
                 ("smart", EXT), ("smart", None), ("read", None), ("write", None))
        for mode, skip in cases:
            for bad in (False, True):
                with self.subTest(mode=mode, skip=skip, bad=bad), order(medium=bad) as row:
                    provider, _, starts, _ = row
                    ui = prepare(provider, mode)
                    if mode != "smart":
                        ui.edit(extended_self_test=True)
                    s = provider.start(ui, ui.preview)
                    self.assertIn(EXT, s.plan.procedure.required)
                    if skip:
                        for _ in range(12):
                            if s.choose(s.clock).method == skip:
                                break
                            step(provider, s)
                        self.assertTrue(control(s, Command.INTERRUPT))
                        self.assertEqual(s.skippable(), skip)
                        self.assertTrue(control(s, Command.SKIP, skip))
                    attempts, report = finish(self, provider, s)
                    self.assertTrue(report)
                    self.assertEqual(starts, [] if skip == EXT else [2])
                    self.assertIn("post", s.proofs)
                    decision = s.decision()
                    self.assertEqual(EXT in decision.missing, skip == EXT)
                    if skip:
                        self.assertEqual(attempts[skip], 0)
                        self.assertTrue(decision.missing)
                    if bad and skip != EXT:
                        self.assertEqual(decision.grade, "FAIL")
                        self.assertIn(EXT, decision.failures)
                    elif skip in ("write", "compare", EXT):
                        self.assertIsNone(decision.grade)
                    elif not skip:
                        self.assertEqual(decision.grade, "PASS")

    def test_deferred_sample_returns_after_independent_diagnostic(self):
        with order(medium=True) as (provider, image, starts, _):
            ui = prepare(provider, "smart")
            s = provider.start(ui, ui.preview)
            read = os.preadv
            seen = []

            def receive(fd, data, offset):
                self.assertTrue(os.path.samestat(os.fstat(fd), image.stat()))
                if s.active.action.method == "compare":
                    seen.append((s.clock, list(starts)))
                    if len(seen) <= 6:
                        raise OSError(errno.EIO, "host observation unavailable")
                return read(fd, data, offset)

            with patch.object(os, "preadv", receive):
                attempts, report = finish(self, provider, s)
            self.assertTrue(report)
            self.assertEqual(seen[0], (0, []))
            self.assertEqual(seen[1][1], [2])
            self.assertEqual((attempts["compare"], starts, attempts["write"]), (7, [2], 1))
            self.assertEqual(s.decision().grade, "FAIL")
            self.assertFalse(s.decision().missing)

    def test_intermittent_history_error_keeps_the_issued_test_only(self):
        for field, error in (("diagnostics", errno.EIO), ("diagnostics", errno.EBUSY),
                             ("diagnostics", errno.ETIMEDOUT), ("diagnostics", errno.ENODEV),
                             ("ports", errno.EIO), ("serial", errno.EIO)):
            recover = field == "diagnostics" and error != errno.ENODEV
            for bad in (False, True):
                with self.subTest(field=field, error=error, bad=bad), order(medium=bad) as row:
                    provider, _, starts, _ = row
                    ui = prepare(provider, "smart")
                    s = provider.start(ui, ui.preview)
                    original = sas_wire._submit
                    times = []

                    def submit(fd, header):
                        cmd = ctypes.string_at(header.cmdp, header.cmd_len)
                        active = s._diagnostic
                        if starts and active and active.started and cmd == sas_wire.COMMANDS[field][0]:
                            self.assertTrue(active.accepted)
                            times.append(s.clock)
                            if len(times) == 1:
                                raise OSError(error, "interrupted observation")
                        return original(fd, header)

                    with patch.object(sas_wire, "_submit", submit):
                        _, report = finish(self, provider, s)
                    self.assertTrue(times)
                    self.assertEqual(starts, [2])
                    self.assertEqual(s.lost, not recover)
                    if recover:
                        self.assertTrue(report)
                        self.assertGreater(times[1], times[0])
                        self.assertIn("post", s.proofs)
                        self.assertEqual(s.decision().grade, "FAIL" if bad else "PASS")
                    else:
                        self.assertIsNone(s.decision().grade)
                        self.assertNotIn(EXT, s.proofs)

    def test_same_aggregate_cannot_resolve_its_own_contradiction(self):
        for change in ("old", "growth", "pending-once", "pending", "uncorrectable"):
            with self.subTest(change=change), disk() as (host, root, _, _, data, _):
                index = 4 if change == "uncorrectable" else 3
                key = "log-%d" % index
                original = data[key]
                changed = pages(**{"errors" if index == 4 else
                                   "pending" if change.startswith("pending") else "remapped": 1})[index-2]

                def group(calls):
                    count = calls.count(key)
                    if change == "old" or count == 4 or (count > 4 and change != "pending-once"):
                        return changed
                    return original

                data[key] = group
                with open_order(host, root) as provider:
                    ui = prepare(provider, "read")
                    s = provider.start(ui, ui.preview)
                    attempts, report = finish(self, provider, s)
                    self.assertTrue(report, (attempts, s.decision()))
                    self.assertEqual(attempts["read"], 1)
                    self.assertEqual(attempts["write"], 1)
                    self.assertTrue(s._current_post())
                    if change == "old":
                        self.assertEqual(s.decision().grade, "PASS")
                    else:
                        self.assertIsNone(s.decision().grade)
                        reason = "pending-defects" if change.startswith("pending") else "media-growth"
                        self.assertIn(reason, s.decision().missing)
                        self.assertGreater(s.proofs["post"], s.concerns[reason].first_ticket)
                        self.assertEqual(attempts["post"], 2)
                        self.assertIn(reason, report)
