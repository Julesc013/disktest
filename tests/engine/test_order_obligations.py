"""A13/A16–A24. What was actually attempted on the held, fictional station?"""
import ctypes
import errno
import json
import os
from unittest import TestCase
from unittest.mock import patch

from disktest import execution, sas_wire, workshop
from disktest.controls import Command
from disktest.execution import control
from disktest.procedure import EXTENDED_SELF_TEST as EXT
from .test_direct_order import launch, prepare, run, step
from .test_health_gaps import finish
from .test_sat_order import disk, open_order, pages
from .test_station_diagnostics import entry, order, page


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
                    original = sas_wire._submit
                    times = []
                    elapsed = 0

                    def advance(delay):
                        nonlocal elapsed
                        elapsed += delay
                        self.assertLess(elapsed, 500)

                    def submit(fd, header):
                        cmd = ctypes.string_at(header.cmdp, header.cmd_len)
                        active = provider.session and provider.session._diagnostic
                        if starts and active and active.started and cmd == sas_wire.COMMANDS[field][0]:
                            self.assertTrue(active.accepted)
                            times.append(elapsed)
                            if len(times) == 1:
                                raise OSError(error, "interrupted observation")
                        return original(fd, header)

                    with patch.object(sas_wire, "_submit", submit), \
                            patch.object(execution, "monotonic", lambda: elapsed), \
                            patch.object(execution, "sleep", advance):
                        s = run(provider, ui)
                    self.assertTrue(times)
                    self.assertEqual(starts, [2])
                    self.assertEqual(s.lost, not recover)
                    if recover:
                        _, report = finish(self, provider, s)
                        self.assertTrue(report)
                        self.assertGreater(times[1], times[0])
                        self.assertIn("post", s.proofs)
                        self.assertEqual(s.decision().grade, "FAIL" if bad else "PASS")
                        native = provider.recorder.directory / "sas.jsonl"
                        rows = [json.loads(line) for line in native.read_bytes().splitlines()]
                        gap, = [row for row in rows if "history_error" in row]
                        self.assertEqual(gap["phase"], "pending")
                        self.assertEqual(gap["history_error"], dict(
                            command=sas_wire.COMMANDS[field][0].hex(), errno=error))
                        self.assertEqual(gap["ticket"], next(row["ticket"] for row in rows
                                                            if row.get("phase") == "accepted"))
                    else:
                        self.assertIsNone(s.decision().grade)
                        self.assertNotIn(EXT, s.proofs)

    def test_failed_log_transport_cannot_erase_or_certify_returned_parameters(self):
        failure = page(entry(7, code=2, address=2, sense=(3, 17, 0)))
        clear = page(entry(0, code=2))
        for data, medium, expected in (
                (failure, False, None), (failure[:-1], False, None),
                (clear, False, "PASS"), (clear[:-1], False, "PASS"),
                (failure, True, "FAIL"), (failure[:23], False, "PASS")):
            with self.subTest(length=len(data), result=data[8], medium=medium), order(
                    second=data, medium=medium) as (provider, _, starts, _):
                ui = prepare(provider, "smart")
                session = provider.start(ui, ui.preview)
                original = sas_wire._submit
                logs = []

                def submit(fd, header):
                    result = original(fd, header)
                    command = ctypes.string_at(header.cmdp, header.cmd_len)
                    if starts and command == sas_wire.COMMANDS["diagnostics"][0]:
                        logs.append(ctypes.string_at(header.dxferp, header.dxfer_len-header.resid))
                        if len(logs) == 2:
                            header.host_status = header.info = 1
                    return result

                with patch.object(sas_wire, "_submit", submit):
                    attempts, report = finish(self, provider, session)
                self.assertEqual(starts, [2])
                self.assertEqual(attempts[EXT], 1)
                self.assertEqual(logs[1], data)
                self.assertIn(failure if medium else clear, logs[2:])
                self.assertIn("Result  " + (expected or "No grade"), report)
                self.assertEqual(session.decision().grade, expected)
                self.assertEqual(EXT in session.decision().missing, expected is None)

    def test_no_start_on_missing_baseline_and_no_repeat_on_persistent_quiet_gap(self):
        for before in (True, False):
            with self.subTest(before=before), order() as (provider, _, starts, _):
                ui = prepare(provider, "smart")
                original = sas_wire._submit
                failures = []

                def submit(fd, header):
                    s = provider.session
                    cmd = ctypes.string_at(header.cmdp, header.cmd_len)
                    if (s and s.active and s.active.action.method == EXT
                            and cmd == sas_wire.COMMANDS["diagnostics"][0]
                            and (before or (s._diagnostic and s._diagnostic.started))):
                        failures.append(s.active.sequence)
                        raise OSError(errno.EIO, "unreadable history")
                    return original(fd, header)

                s = provider.start(ui, ui.preview)
                with patch.object(sas_wire, "_submit", submit):
                    finish(self, provider, s)
                self.assertEqual(starts, [] if before else [2])
                self.assertEqual(len(failures), 1 if before else 2)
                self.assertTrue(s.lost)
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

    def test_skip_does_not_skip_the_confirming_observation_after_a_new_alert(self):
        for alert in (False, True):
            with self.subTest(alert=alert), disk() as (host, root, _, _, data, _), open_order(host, root) as provider:
                ui = prepare(provider, "read")
                session = provider.start(ui, ui.preview)
                normal = data["log-3"]
                changed = pages(remapped=1)[1]
                posts = []

                def observe(calls):
                    if session.active and session.active.action.method == "post":
                        posts.append(session.active.sequence)
                        if alert:
                            return changed
                    return normal

                data["log-3"] = observe
                for _ in range(12):
                    if session.choose(session.clock).method == "read":
                        break
                    step(provider, session)
                self.assertTrue(control(session, Command.INTERRUPT))
                self.assertEqual(session.skippable(), "read")
                self.assertTrue(control(session, Command.SKIP, "read"))
                attempts, report = finish(self, provider, session)
                self.assertTrue(report)
                self.assertEqual(attempts["read"], 0)
                self.assertEqual(attempts["post"], 2 if alert else 1)
                self.assertTrue(session._current_post())
                if alert:
                    self.assertGreater(posts[-1], session.concerns["media-growth"].first_ticket)
                    self.assertIsNone(session.decision().grade)
                    self.assertIn("media-growth", report)

    def test_a_control_during_a_transfer_reaches_the_settled_report(self):
        plan = json.loads(workshop._TEMPLATE)
        plan["profiles"]["hdd"].update(request_bytes=4096, zero_request_bytes=4096)
        for command in (Command.SKIP, Command.FINISH, Command.END):
            with self.subTest(command=command), patch.object(workshop, "_TEMPLATE", json.dumps(plan)), order() as row:
                provider, _, starts, _ = row
                ui = prepare(provider, "write")
                ui.edit(extended_self_test=True)
                session = provider.start(ui, ui.preview)
                for _ in range(8):
                    if session.choose(session.clock).method == "zero":
                        break
                    step(provider, session)
                ticket = launch(session)
                self.assertEqual(ticket.action.method, "zero")
                with provider.transfer(ticket, lambda: False) as job:
                    job.poll(session.clock)
                    self.assertTrue(control(session, Command.INTERRUPT))
                    self.assertFalse(control(session, Command.SKIP, "flush"))
                    self.assertTrue(control(session, command, "zero" if command is Command.SKIP else None))
                    while not job.settled:
                        job.poll(session.clock)
                attempts, report = finish(self, provider, session)
                self.assertTrue(report)
                self.assertEqual(starts, [2] if command is Command.SKIP else [])
                self.assertEqual(attempts["zero"], 0)
                blocks = session.surface.coverage.count(session.surface.proof)
                self.assertEqual(blocks, 32 if command is Command.FINISH else 8)
                self.assertNotIn("Skipped methods  flush", report)
                if command is Command.SKIP:
                    self.assertIn("Skipped methods  zero", report)
                    self.assertNotIn("Closeout request", report)
                else:
                    self.assertIn("Closeout request  " + command.value, report)
                    self.assertNotIn("Skipped methods", report)
