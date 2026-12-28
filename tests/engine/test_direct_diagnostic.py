"""A04/A12/A13/A19. Replace only the ioctl and independent station signal."""
import ctypes
from io import BytesIO, StringIO
import json
from unittest import TestCase

from .test_direct_order import trial, prepare, step, launch
from .test_sas_activity import entry, page
from disktest.controls import Command
from disktest.evidence import replay
from disktest.execution import control
from disktest.operator_io import export_prefix, verify_saved_report
from disktest.simulation.direct_fixture import Station


def start(order, station):
    ui = prepare(order,"smart")
    ui.edit(short_self_test=True)
    station.s = order.start(ui,ui.preview)
    return station.s


class DirectDiagnostic(TestCase):
    def test_end_or_skip_during_the_closing_port_read_cancels_only_an_unissued_test(self):
        from unittest.mock import patch
        from .test_linux_station import connected
        from .test_sas_link import SECOND, page as link, port
        for command in (Command.END, Command.SKIP):
            for conflict in (False, True):
                station = Station()
                with self.subTest(command=command, conflict=conflict), connected(
                        firmware=station) as (order, image, _, state, _):
                    s = start(order, station)
                    self.assertEqual(step(order, s), "baseline")
                    ticket = launch(s)
                    original = s.confirm_checkpoint
                    seen = []

                    def stop():
                        seen.append(s.active)
                        self.assertFalse(s._diagnostic.submitted)
                        self.assertTrue(control(s, Command.INTERRUPT))
                        method = ticket.action.method if command is Command.SKIP else None
                        self.assertTrue(control(s, command, method))
                        return link(port(), port(2, SECOND)) if conflict else link(port())

                    def confirm(t):
                        original(t)
                        state["ports"] = stop

                    with patch.object(s, "confirm_checkpoint", confirm):
                        self.assertIsNone(order.submit(ticket, s.clock))
                    self.assertEqual(seen, [ticket])
                    self.assertEqual(station.commands, [])
                    self.assertIsNone(s.active)
                    self.assertIsNone(s._diagnostic)
                    self.assertFalse(any(image.read_bytes()))
                    self.assertEqual(s.lost, conflict)
                    self.assertIsNone(s.decision().grade)
                    saved = replay(order.recorder.directory, s.journal_witness)
                    self.assertTrue(saved.verified)
                    self.assertFalse(saved.history.outstanding or saved.history.unresolved)

    def test_recheck_zone_after_the_final_diagnostic_intent(self):
        from unittest.mock import patch
        for change in (False, True):
            station = Station()
            with self.subTest(change=change), trial(firmware=station) as (order,image,root,*_):
                s = start(order,station)
                self.assertEqual(step(order,s), "baseline")
                t = launch(s)
                original = s.check_pending_intent
                observed = []
                from disktest.operator_io import Output
                screen, log = StringIO(), StringIO()
                s.output = Output("normal",screen,"normal",log)
                def check(ticket):
                    original(ticket)
                    if s._diagnostic is not None and not s._diagnostic.submitted:
                        observed.append(ticket)
                        if change:
                            (root.parent/"devices/sda/queue/zoned").write_text("host-aware\n")
                with patch.object(s,"check_pending_intent",check):
                    poll = order.submit(t,s.clock)
                self.assertIn(t, observed)
                self.assertEqual(station.commands, [] if change else ["1d2000000000"])
                if change:
                    self.assertTrue(s.lost)
                    self.assertIsNone(poll)
                    self.assertFalse(replay(root,s.journal_witness).history.outstanding)
                    self.assertIsNone(s.decision().grade)
                    first = s.journal_witness.sequence
                    self.assertTrue(control(s,Command.INTERRUPT))
                    self.assertTrue(control(s,Command.END))
                    self.assertEqual(s.journal_witness.sequence,first+2)
                    self.assertEqual(screen.getvalue(),log.getvalue())
                    self.assertEqual(screen.getvalue().count("Custody"),1)
                    self.assertEqual(screen.getvalue().count("look for original binding"),1)
                    self.assertIsNone(s._diagnostic)
                else:
                    with self.assertRaises(PermissionError):
                        s._deny_dispatch(t,s.clock)
                    self.assertIs(s.active,t)
                    self.assertTrue(s._diagnostic.submitted)
                    for _ in range(4):
                        if s.active:
                            poll(s.clock+1)
                    self.assertIsNone(s.active)
                    self.assertFalse(s.lost)

    def test_support_needs_a_matching_profile(self):
        with trial() as (order,*_):
            ui = prepare(order)
            with self.assertRaises((ValueError,PermissionError)):
                ui.edit(short_self_test=True)

    def test_interrupted_snapshot_preserves_only_an_attributed_media_failure(self):
        from unittest.mock import patch
        from disktest.report import DiagnosticCheckpoint
        from disktest.simulation import direct_fixture

        # One completed short test. Vary the address and sense key independently.
        for address, key, grade in ((127, 3, "FAIL"), (128, 3, None), (127, 4, None)):
            station = Station()
            with self.subTest(address=address, key=key), trial(
                    unit=4096, blocks=128, firmware=station) as (order, image, root, *_):
                s = start(order, station)
                self.assertEqual(step(order, s), "baseline")
                poll = order.submit(launch(s), s.clock)
                poll(1)
                terminal = bytes.fromhex("27000028") + address.to_bytes(8, "big") + bytes((key, 17, 0, 0))
                with patch.object(direct_fixture, "entry", return_value=terminal) as reply:
                    poll(2)
                    reply.assert_called_once()
                self.assertIsNone(s.active)
                self.assertEqual(len(station.commands), 1)
                self.assertFalse(any(image.read_bytes()))
                self.assertEqual(s.decision().grade, grade)
                self.assertIn("final health", s.decision().missing)
                proof = DiagnosticCheckpoint(s.journal_witness, order.recorder.size,
                                             order.recorder.digest.hexdigest())
                out = StringIO()
                export_prefix(root, proof, out)
                body = out.getvalue().encode()
                self.assertEqual([line for line in body.splitlines() if line.startswith(b"Result  ")],
                                 [b"Result  FAIL" if grade else b"Result  No grade"])
                verify_saved_report(root, BytesIO(body), incomplete=True, checkpoint=proof)
                with self.assertRaises(ValueError):
                    verify_saved_report(root, BytesIO(body))

    def test_two_commands_one_log_history_and_a_fresh_final_measurement(self):
        for issue in (None,"short"):
            station = Station(issue)
            with self.subTest(issue=issue), trial(firmware=station) as (order,image,root,*_):
                s = start(order,station)
                for _ in range(30):
                    if s.choose(s.clock).method == "review":
                        break
                    ticket = launch(s)
                    poll = order.submit(ticket,s.clock)
                    if poll:
                        with self.assertRaises(PermissionError):
                            order.submit(ticket,s.clock)
                        for _ in range(4):
                            if not s.active:
                                break
                            self.assertIsNone(s.decision().grade)
                            poll(s.clock+1)
                        self.assertIsNone(s.active)
                        with self.assertRaises((ValueError,PermissionError)):
                            poll(s.clock+1)
                self.assertEqual(s.decision().grade,"PASS")
                self.assertEqual(station.commands,["1d2000000000","1d4000000000"])
                self.assertEqual(len(s.diagnostics),2)
                tests = {receipt.ticket.sequence for receipt in s.diagnostics.values()}
                for sequence in tests:
                    # Before, after durable intent, active, optional short reply, terminal.
                    self.assertEqual([n for t,n in station.events if t==sequence],
                                     [1,2,3,4,5] if issue else [1,2,3,4])
                self.assertTrue(any(t not in tests for t, _ in station.events))
                self.assertEqual(image.read_bytes(),b"\xa5"*512+bytes(127*512))
                self.assertEqual(replay(root,s.journal_witness).history.principal_bytes,0)
                self.assertTrue(control(s,Command.EXIT))
                report = StringIO()
                export_prefix(root,s.journal_witness,report,native=order.recorder)
                verify_saved_report(root,BytesIO(report.getvalue().encode()))
                records = [json.loads(line) for line in (root/"sas.jsonl").read_text().splitlines()]
                self.assertEqual([r["replies"][0][0] for r in records if r["phase"] == "accepted"],station.commands)
                self.assertEqual(records[-1]["method"],"post")

    def test_unconfirmed_idle_and_uncertain_submission_cannot_repeat(self):
        for issue in ("missing","busy","active","foreign","end","timeout","status","lost"):
            station = Station(issue)
            with self.subTest(issue=issue), trial(firmware=station) as (order,image,root,*_):
                s = start(order,station)
                self.assertEqual(step(order,s),"baseline")
                t = launch(s)
                self.assertEqual(t.action.method,"short-self-test")
                if issue == "end":
                    self.assertTrue(control(s,Command.END))
                poll = order.submit(t,s.clock)
                if poll:
                    poll(s.clock+1)
                possible = issue in ("timeout","status","lost")
                self.assertEqual(len(station.commands),int(possible))
                self.assertFalse(any(image.read_bytes()))
                self.assertIsNone(s.decision().grade)
                self.assertIsNone(s.active)
                self.assertEqual(bool(replay(root,s.journal_witness).history.unresolved),possible)
                from dataclasses import replace
                before = s.sequence,s.journal_witness,s.effect_ticket,s.journal_intent
                with self.assertRaisesRegex(ValueError,"stale or unrelated completion"):
                    s._deny_dispatch(replace(t,sequence=s.sequence+1),s.clock)
                self.assertEqual((s.sequence,s.journal_witness,s.effect_ticket,s.journal_intent),before)
                self.assertFalse(s.denied or s.journal_failed)
                with self.assertRaises((ValueError,PermissionError)):
                    order.submit(t,s.clock)
                self.assertEqual(len(station.commands),int(possible))
                # An explicit End before submission previously looked like
                # loss of the device. An unknown effect is still incomplete.
                if issue == "end":
                    self.assertFalse(s.lost)
                    self.assertEqual([step(order,s),step(order,s)],["verify","post"])
                    self.assertNotIn(t.action.method,s.proofs)
                    self.assertTrue(control(s,Command.EXIT))
                report = StringIO()
                export_prefix(root,s.journal_witness,report,native=order.recorder)
                verify_saved_report(root,BytesIO(report.getvalue().encode()),incomplete=issue!="end")


class DiagnosticSpace(TestCase):
    def test_active_poll_reads_only_new_evidence_and_checks_the_whole_record_at_close(self):
        from unittest.mock import patch
        import os
        station = Station()
        with trial(firmware=station) as (order,image,root,*_):
            s = start(order,station)
            step(order,s)
            t = launch(s)
            poll = order.submit(t,s.clock)
            rec = order.recorder
            size = rec.size
            def total(calls):
                return sum(c.args[1] for c in calls.call_args_list if c.args[0] == rec.fd)
            with patch("os.pread",wraps=os.pread) as reads:
                poll(1)
                self.assertEqual(total(reads),rec.size-size)
                self.assertIs(s.active,t)
                reads.reset_mock()
                poll(2)
                self.assertGreaterEqual(total(reads),rec.size)
                self.assertIsNone(s.active)

    def test_reserve_a_long_run_before_first_submission_without_growing_the_history(self):
        import os
        station = Station()
        with trial(firmware=station, polls=4096) as (order,image,root,*_):
            rec = order.recorder
            self.assertFalse(station.commands)
            before = os.fstat(rec.fd)
            self.assertGreaterEqual(before.st_blocks*512, (8<<20)+8192*(20<<10))
            self.assertEqual(before.st_size,rec.size)
            self.assertLess(rec.size,4096)
            rec.verify()

    def test_no_reservation_means_no_supported_firmware_order(self):
        from disktest.geometry import MAX_OFFSET
        for value in (0,-1,True,1.0,MAX_OFFSET):
            station = Station()
            with self.subTest(value=value), self.assertRaises(PermissionError):
                with trial(firmware=station,polls=value):
                    self.fail("admitted a non-reserved diagnostic")
            self.assertFalse(station.commands)


class DiagnosticContinuity(TestCase):
    def test_quiet_partial_history_recovers_once_or_retires_without_a_reissue(self):
        for fault in ("once","repeated","zero","status","missing"):
            class Partial(Station):
                cut = 0
                def submit(self,raw,header):
                    result = super().submit(raw,header)
                    if self.commands and not self.running and raw[0]==0x4d and fault!="missing":
                        if fault=="zero":
                            header.resid = header.dxfer_len
                        elif fault=="status":
                            header.status = 2
                        elif not self.cut or fault=="repeated":
                            header.resid += 1
                            self.cut += 1
                    return result

                def observe_activity(self,*args):
                    if fault=="missing" and self.running:
                        return None
                    return super().observe_activity(*args)

            station=Partial()
            with self.subTest(fault=fault),trial(firmware=station) as (order,image,root,*_):
                s = start(order,station)
                step(order,s)
                t = launch(s)
                poll = order.submit(t,s.clock)
                for clock in range(1,5):
                    if s.active:
                        poll(clock)
                self.assertIsNone(s.active)
                self.assertEqual(station.commands,["1d2000000000"])
                self.assertFalse(any(image.read_bytes()))
                self.assertEqual(s.lost,fault!="once")
                self.assertEqual(t.action.method in s.proofs,fault=="once")
                self.assertIsNone(s.decision().grade)
                if fault!="once":
                    self.assertTrue(replay(root,s.journal_witness).history.unresolved)
                    output = StringIO()
                    export_prefix(root,s.journal_witness,output,native=order.recorder)
                    verify_saved_report(root,BytesIO(output.getvalue().encode()),incomplete=True)

    def test_foreign_activity_new_failure_or_disappearing_history_cannot_earn_a_pass(self):
        active = page(entry(15,code=1,hours=0))
        foreign = page(entry(15,code=2,hours=0))
        failure = page(entry(7,code=1,address=7,sense=(3,17,0)))
        done = page(entry(0,code=1))
        for prefix,valid in (((foreign,active),False), ((failure,active),False),
                             ((active,page()),False), ((active,foreign),False),
                             ((page(),active),True), ((active,done[:-1]),True)):
            class Sequence(Station):
                def submit(self,raw,header):
                    if not self.running or raw[:1] == b"\x1d":
                        return super().submit(raw,header)
                    data = (prefix+(done,))[self.polls]
                    self.polls += 1
                    if self.polls == 3:
                        self.running = None
                    ctypes.memmove(header.dxferp,data,len(data))
                    header.resid = header.dxfer_len-len(data)
                    return 0
            station = Sequence()
            with self.subTest(prefix=[v[:10] for v in prefix]), trial(firmware=station) as (order,image,root,*_):
                s = start(order,station)
                step(order,s)
                t = launch(s)
                poll = order.submit(t,s.clock)
                for clock in range(1,4):
                    poll(clock)
                self.assertEqual(station.commands,["1d2000000000"])
                self.assertFalse(any(image.read_bytes()))
                self.assertIsNone(s.active)
                self.assertEqual(t.action.method in s.diagnostics,valid)
                if not valid:
                    self.assertIsNone(s.decision().grade)
                    self.assertTrue(s.possible)
                    self.assertNotIn(s.choose(3600).method,("write","short-self-test","extended-self-test"))
                    text = StringIO()
                    export_prefix(root,s.journal_witness,text,native=order.recorder)
                    verify_saved_report(root,BytesIO(text.getvalue().encode()),incomplete=True)
                    with self.assertRaises(ValueError):
                        verify_saved_report(root,BytesIO(text.getvalue().encode()))

    def test_loss_at_the_independent_observation_retains_an_incomplete_report(self):
        for when in (1,2,3,4):
            class Revoked(Station):
                def observe_activity(self,*args):
                    event = super().observe_activity(*args)
                    if event.ordinal == when:
                        self.live = False
                    return event
            station = Revoked()
            with self.subTest(ordinal=when), trial(firmware=station) as (order,image,root,*_):
                s = start(order,station)
                step(order,s)
                t = launch(s)
                poll = order.submit(t,s.clock)
                for clock in (1,2):
                    if s.active:
                        poll(clock)
                self.assertFalse(any(image.read_bytes()))
                self.assertTrue(s.lost)
                self.assertIsNone(s.decision().grade)
                # Both pre-command observations precede submission. Loss
                # during either poll leaves the accepted effect unresolved.
                self.assertEqual(len(station.commands), int(when > 2))
                self.assertEqual(bool(replay(root,s.journal_witness).history.unresolved),when > 2)
                body = StringIO()
                export_prefix(root,s.journal_witness,body,native=order.recorder)
                verify_saved_report(root,BytesIO(body.getvalue().encode()),incomplete=True)
                with self.assertRaises(ValueError):
                    verify_saved_report(root,BytesIO(body.getvalue().encode()))


    def test_revocation_after_terminal_capture_keeps_a_verifiable_unknown_effect(self):
        from unittest.mock import patch
        from disktest.sas_record import Recorder
        for lose in (True,False):
            station = Station()
            with self.subTest(lose=lose), trial(firmware=station) as (order,image,root,*_):
                s = start(order,station)
                step(order,s)
                t = launch(s)
                poll = order.submit(t,s.clock)
                poll(1)
                original = Recorder.record
                def observe(self,*args,**kwargs):
                    original(self,*args,**kwargs)
                    if lose and kwargs.get("phase") == "terminal":
                        station.live = False
                with patch.object(Recorder,"record",observe):
                    poll(2)
                self.assertFalse(any(image.read_bytes()))
                self.assertEqual(bool(s.lost and s.possible),lose)
                self.assertEqual(t.action.method in s.diagnostics,not lose)
                self.assertEqual(bool(replay(root,s.journal_witness).history.unresolved),lose)
                self.assertIsNone(s.decision().grade)
                out = StringIO()
                export_prefix(root,s.journal_witness,out,native=order.recorder)
                body = out.getvalue().encode()
                if lose:
                    verify_saved_report(root,BytesIO(body),incomplete=True)
                else:
                    with self.assertRaises(ValueError):
                        verify_saved_report(root,BytesIO(body),incomplete=True)
                with self.assertRaises(ValueError):
                    verify_saved_report(root,BytesIO(body))
                path = root/"sas.jsonl"
                path.write_bytes(path.read_bytes().replace(b'"terminal"',b'"inactive"'))
                with self.assertRaises(ValueError):
                    verify_saved_report(root,BytesIO(body),incomplete=True)


class NativeStoreLoss(TestCase):
    def test_store_full_while_polling_keeps_room_for_a_verified_withdrawal(self):
        from unittest.mock import patch
        from disktest import sas_record

        class Busy(Station):
            def submit(self,raw,header):
                if self.running and self.polls < 25:
                    response = page(entry(15,code=self.running,hours=0),*self.history)
                    self.polls += 1
                    ctypes.memmove(header.dxferp,response,len(response))
                    header.resid = header.dxfer_len-len(response)
                    return 0
                return super().submit(raw,header)

        for initial,partial in ((3040,False),(4096,False),(3040,True)):
            station = Busy()
            with self.subTest(initial=initial,partial=partial), patch.object(sas_record,"_LIMIT",initial), \
                    trial(firmware=station,polls=1) as (order,image,root,*_):
                s = start(order,station)
                step(order,s)
                ticket = launch(s)
                poll = order.submit(ticket,s.clock)
                allocate = sas_record._allocate
                def stop(fd,size):
                    if partial:
                        allocate(fd,min(size,order.recorder.limit+2300))
                    raise OSError(28,"full")
                with patch.object(sas_record,"_allocate",side_effect=stop) as grow:
                    with self.assertRaises(OSError):
                        for turn in range(1,41):
                            poll(s.clock+1800*turn)
                    self.assertTrue(grow.called)
                self.assertEqual(len(station.commands),1)
                self.assertTrue(s.lost and s.possible)
                self.assertIsNone(s.decision().grade)
                self.assertFalse(any(image.read_bytes()))
                data = StringIO()
                export_prefix(root,s.journal_witness,data,native=order.recorder)
                body = data.getvalue().encode()
                verify_saved_report(root,BytesIO(body),incomplete=True)
                with self.assertRaises(ValueError):
                    verify_saved_report(root,BytesIO(body))

    def test_lost_append_cannot_leave_a_retryable_callback_or_commit_a_ghost_reading(self):
        import os
        from unittest.mock import patch
        from disktest.sas_record import Recorder
        for phase in ("before","accepted","active","terminal"):
            for kind in ("exception","zero"):
                station = Station()
                with self.subTest(phase=phase,kind=kind), trial(firmware=station) as (order,image,root,*_):
                    s = start(order,station)
                    step(order,s)
                    t = launch(s)
                    record,write = Recorder.record,os.write
                    failures = []

                    def dropped(fd, data):
                        if fd != order.recorder.fd:
                            return write(fd,data)
                        failures.append(len(data))
                        if kind == "zero":
                            return 0
                        raise OSError("injected native write failure")

                    def inject(rec,ticket,*args,**kwargs):
                        if kwargs.get("phase") == phase and not failures:
                            with patch("os.write",dropped):
                                return record(rec,ticket,*args,**kwargs)
                        return record(rec,ticket,*args,**kwargs)

                    poll = None
                    with patch.object(Recorder,"record",inject):
                        try:
                            poll = order.submit(t,s.clock)
                            for clock in (1,2):
                                if s.active:
                                    poll(clock)
                        except OSError:
                            pass
                    self.assertEqual(len(failures),1)
                    if poll:
                        with self.assertRaises((ValueError,PermissionError)):
                            poll(3)
                    self.assertFalse(s.active)
                    self.assertTrue(s.lost)
                    self.assertIsNone(s.decision().grade)
                    self.assertEqual(len(station.commands),int(phase != "before"))
                    self.assertFalse(any(image.read_bytes()))
                    state = replay(root,s.journal_witness)
                    self.assertTrue(state.verified)
                    self.assertFalse(state.history.outstanding)
                    self.assertEqual(bool(state.history.unresolved),phase != "before")
                    text = StringIO()
                    export_prefix(root,s.journal_witness,text,native=order.recorder)
                    verify_saved_report(root,BytesIO(text.getvalue().encode()),incomplete=True)


class LaterHistory(TestCase):
    def test_before_the_next_command_and_at_post_require_the_same_terminal_log(self):
        for after in (1,2):
            for change in ("empty","media","foreign","hours","unchanged"):
                class Changed(Station):
                    altered = False

                    def submit(self, raw, header):
                        if (raw[0] == 0x4d and not self.running and not self.altered
                                and len(self.commands) == after):
                            self.altered = True
                            if change == "empty":
                                self.history.clear()
                            elif change == "media":
                                self.history[-1] = entry(7,code=1,address=7,sense=(3,17,0))
                            elif change == "foreign":
                                self.history.insert(0,entry(0,code=2,hours=41))
                            elif change == "hours":
                                self.history[-1] = entry(0,code=1,hours=2)
                        return super().submit(raw,header)

                station = Changed()
                with self.subTest(after=after,change=change), trial(firmware=station) as (order,image,root,*_):
                    s = start(order,station)
                    for _ in range(18):
                        if s.lost or s.possible or s.choose(s.clock).method == "review":
                            break
                        t = launch(s)
                        poll = order.submit(t,s.clock)
                        if poll:
                            poll(s.clock+1)
                            poll(s.clock+2)
                    self.assertTrue(station.altered)
                    valid = change == "unchanged"
                    self.assertEqual(s.decision().grade,"PASS" if valid else None)
                    self.assertEqual(len(station.commands),2 if valid else after)
                    if valid:
                        self.assertTrue(control(s,Command.EXIT))
                    else:
                        self.assertTrue(s.lost)
                        self.assertFalse(s.active)
                    report = StringIO()
                    export_prefix(root,s.journal_witness,report,native=order.recorder)
                    verify_saved_report(root,BytesIO(report.getvalue().encode()),incomplete=not valid)


class IdleBoundary(TestCase):
    def test_an_ordinary_order_still_needs_quiet_firmware(self):
        from .test_direct_order import run
        for issue in (None, "busy", "active", "foreign", "missing"):
            station = Station(issue)
            with self.subTest(issue=issue), trial(firmware=station) as (order, image, root, *_):
                ui = prepare(order, "read")
                s = run(order, ui)
                self.assertEqual(s.decision().grade, "PASS" if not issue else None)
                self.assertEqual(bool(any(image.read_bytes())), not issue)
                self.assertFalse(station.commands)
                self.assertTrue(station.events)
                if issue:
                    self.assertTrue(s.lost)
                    self.assertFalse(s.possible)
                    body = StringIO()
                    export_prefix(root, s.journal_witness, body, native=order.recorder)
                    verify_saved_report(root, BytesIO(body.getvalue().encode()), incomplete=True)

    def test_activity_changes_between_write_claim_and_first_poll(self):
        from unittest.mock import patch
        for issue in ("busy", "active", "missing", "foreign"):
            station = Station()
            with self.subTest(issue=issue), trial(firmware=station) as (order, image, root, *_):
                ui = prepare(order, "write")
                s = order.start(ui, ui.preview)
                self.assertEqual(step(order, s), "baseline")
                t = launch(s)
                with order.transfer(t, lambda: False) as job, patch("os.pwritev") as write:
                    station.issue = issue
                    job.poll(s.clock)
                    write.assert_not_called()
                    self.assertTrue(job.settled)
                self.assertTrue(s.lost)
                self.assertEqual(replay(root, s.journal_witness).history.sample_bytes, 0)
                self.assertFalse(any(image.read_bytes()))

    def test_new_terminal_log_before_any_active_poll_never_spins_or_earns_credit(self):
        class Fast(Station):
            def submit(self, raw, header):
                result = super().submit(raw, header)
                if raw[0] == 0x1d:
                    self.history.insert(0, self.issue)
                    self.running = None
                return result

        for record in (entry(0, code=1), entry(0, code=2), entry(7, code=1, address=7, sense=(3,17,0))):
            station = Fast(record)
            with self.subTest(result=record), trial(firmware=station) as (order, image, root, *_):
                s = start(order, station)
                step(order, s)
                t = launch(s)
                poll = order.submit(t, s.clock)
                poll(1)
                self.assertIsNone(s.active)
                self.assertTrue(s.possible)
                self.assertIsNone(s.decision().grade)
                self.assertEqual(station.commands, ["1d2000000000"])
                self.assertFalse(any(image.read_bytes()))
                out = StringIO()
                export_prefix(root, s.journal_witness, out, native=order.recorder)
                verify_saved_report(root, BytesIO(out.getvalue().encode()), incomplete=True)

    def test_repeated_quiet_with_inconsistent_or_stale_history_is_finite(self):
        class Idle(Station):
            def submit(self, raw, header):
                if self.running and raw[0] == 0x4d and (self.polls == 1 or self.issue == "unchanged"):
                    if self.issue == "wrong-code":
                        self.history.insert(0, entry(0, code=2))
                    elif self.issue == "failure":
                        self.history.insert(0, entry(7, code=2, address=12, sense=(3,17,0)))
                    elif self.issue == "clean":
                        self.history.insert(0, entry(0, code=self.running))
                    self.running = None
                return super().submit(raw, header)

        for issue in ("clean", "empty", "wrong-code", "failure", "unchanged"):
            station = Idle(issue)
            with self.subTest(issue=issue), trial(firmware=station, polls=4) as (order, image, root, *_):
                s = start(order, station)
                step(order, s)
                t = launch(s)
                poll = order.submit(t, s.clock)
                for clock in range(1, 5):
                    if not s.active:
                        break
                    poll(clock)
                self.assertIsNone(s.active)
                self.assertEqual(station.commands, ["1d2000000000"])
                self.assertFalse(any(image.read_bytes()))
                self.assertEqual(t.action.method in s.diagnostics, issue == "clean")
                if issue != "clean":
                    self.assertTrue(s.possible)
                    self.assertFalse(s.decision().grade)
                    out = StringIO()
                    export_prefix(root, s.journal_witness, out, native=order.recorder)
                    verify_saved_report(root, BytesIO(out.getvalue().encode()), incomplete=True)


class StreamCost(TestCase):
    def test_full_native_verification_at_read_boundaries_not_per_request(self):
        from unittest.mock import patch
        from disktest import linux_owner
        for firmware in (None, Station()):
            with self.subTest(diagnostics=bool(firmware)), trial(
                    firmware=firmware, request_bytes=8192, window=65536) as (order, image, *_):
                ui = prepare(order, "read")
                s = order.start(ui, ui.preview)
                step(order, s)
                rec = order.recorder
                if firmware:
                    firmware.events.clear()
                with patch.object(rec, "verify", wraps=rec.verify) as proof, \
                        patch.object(order.owner, "check_dispatch", wraps=order.owner.check_dispatch) as gates, \
                        patch.object(order.owner, "_inventory", wraps=order.owner._inventory) as inventories, \
                        patch.object(s.binding, "observe", wraps=s.binding.observe) as views, \
                        patch.object(linux_owner, "_visible", wraps=linux_owner._visible) as scans:
                    self.assertEqual(step(order, s), "read")
                self.assertEqual(s.surface.coverage.count("read"), 128)
                self.assertGreaterEqual(proof.call_count, 2)
                self.assertLessEqual(proof.call_count, 4)
                # Keep the full inventory budget. The last task walk checks
                # for late peers without repeating the attachment discovery.
                self.assertEqual(gates.call_count, 8)
                self.assertGreaterEqual(views.call_count, gates.call_count)
                self.assertEqual(inventories.call_count, 2*views.call_count)
                self.assertLessEqual(inventories.call_count, (32 if firmware else 16)+8)
                self.assertEqual(scans.call_count, 3*views.call_count)
                if firmware:
                    self.assertEqual(len(firmware.events), 8)

    def test_full_digest_is_still_checked_before_credit_on_a_read_ticket(self):
        import os
        with trial(request_bytes=8192, window=65536) as (order, image, *_):
            ui = prepare(order, "read")
            s = order.start(ui, ui.preview)
            step(order, s)
            t = launch(s)
            with order.transfer(t, lambda: False) as job:
                job.poll(0)
                rec = order.recorder
                os.pwrite(rec.fd, b"!", 0)
                # Mimic an unchanged metadata stamp. Only the full digest can detect this.
                rec.stamp = os.fstat(rec.fd).st_ctime_ns
                for _ in range(9):
                    if not job.settled:
                        job.poll(0)
            self.assertTrue(s.lost)
            self.assertEqual(s.surface.coverage.count("read"), 0)
            self.assertIsNone(s.decision().grade)
            self.assertFalse(any(image.read_bytes()))


class AbsentDiagnostic(TestCase):
    def test_end_while_awaiting_dispatch_distinguishes_unissued_and_lost(self):
        from unittest.mock import patch
        from disktest import sas_wire
        from disktest.simulation.host_fixture import ROOT
        for changed in (False,True):
            station = Station()
            with self.subTest(changed=changed), trial(firmware=station) as (order,image,root,*_):
                s = start(order,station)
                self.assertEqual(step(order,s),"baseline")
                t = launch(s)
                dispatch = sas_wire._dispatch

                def queued(owner,header,**kwargs):
                    if header.dxfer_direction == -1:
                        self.assertTrue(control(s,Command.END))
                        if changed:
                            (root.parent/"proc/101/task/101/mountinfo").write_text(
                                ROOT+"34 31 8:0 / /mnt rw - ext4 /dev/sda rw\n")
                    return dispatch(owner,header,**kwargs)

                with patch.object(sas_wire,"_dispatch",queued):
                    order.submit(t,s.clock)
                self.assertEqual(station.commands,[])
                self.assertIsNone(s.active)
                self.assertIsNone(s.possible)
                self.assertEqual(s.lost,changed)
                self.assertIsNone(s.decision().grade)
                self.assertFalse(replay(root,s.journal_witness).history.outstanding)
                with self.assertRaises((PermissionError,ValueError)):
                    order.submit(t,s.clock)
                self.assertIsNone(s._diagnostic)
                if not changed:
                    self.assertEqual([step(order,s),step(order,s)],["verify","post"])
                    self.assertNotIn(t.action.method,s.proofs)
                    self.assertTrue(control(s,Command.EXIT))
                text = StringIO()
                export_prefix(root,s.journal_witness,text,native=order.recorder)
                verify_saved_report(root,BytesIO(text.getvalue().encode()),incomplete=changed)
