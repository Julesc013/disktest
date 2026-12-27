"""A04/A09/A12. Independent writes invisible to the modeled Linux block statistics."""
from io import BytesIO, StringIO
import os
from unittest import TestCase
from unittest.mock import patch

from disktest.controls import Command
from disktest.execution import control
from disktest.report import export_prefix, verify_saved_report
from .test_direct_order import prepare, run
from .test_linux_station import connected, inject_media_change


DIRECTORY = bytes.fromhex("000000080002030506101819")


def statistics(received, control=2):
    # Distinct command, received-block and transmitted-block counts.
    values = (990,73,received,2001,0,0,0,0)
    first = bytes([0,1,control,64])+b"".join(n.to_bytes(8,"big") for n in values)
    return bytes.fromhex("1900005c")+first+bytes.fromhex("00020208")+bytes(8)+bytes.fromhex("00030208")+bytes(8)


class PortWrites(TestCase):
    def test_target_traffic_after_the_last_poll_prevents_write_and_firmware_start(self):
        self._handoff(("steady", "increment", "reset", "frozen", "truncated"), counter=True)

    def test_last_handoff_checks_activity_and_every_peer_without_a_traffic_counter(self):
        self._handoff(("steady", "peer", "departed", "partial", "busy", "changed"), counter=False)

    def _handoff(self, events, *, counter):
        from disktest.simulation.direct_fixture import Station, entry, page
        from .test_direct_diagnostic import start
        from .test_direct_order import launch, step
        from .test_sas_link import BUSY, SECOND, page as link, port

        for diagnostic in (False, True):
            for event in events:
                firmware = Station() if diagnostic else None
                if counter:
                    issue = {"supported": DIRECTORY, "statistics": lambda: statistics(800)}
                else:
                    vacant = port(2, SECOND, None, attached=0, rate=1)
                    issue = {"ports": link(port(), vacant)}
                with self.subTest(diagnostic=diagnostic, event=event), connected(
                        blocks=32, firmware=firmware, issue=issue) as (order, image, _, state, requests):
                    if diagnostic:
                        s = start(order, firmware)
                    else:
                        ui = prepare(order)
                        s = order.start(ui, ui.preview)
                    self.assertEqual(step(order, s), "baseline")
                    ticket = launch(s)
                    original = s.confirm_checkpoint
                    seen = []

                    def confirm(t):
                        original(t)
                        seen.append(t)
                        if len(seen) > 1:
                            return
                        # The selected port stays unchanged. The inactive
                        # port can have a later generation even if empty.
                        if not counter:
                            self.assertIsNone(order.owner.received)
                            if event == "peer":
                                state["ports"] = link(port(), port(2, SECOND))
                            elif event == "departed":
                                changed = bytearray(vacant)
                                changed[6] += 1
                                state["ports"] = link(port(), bytes(changed))
                            elif event == "partial":
                                state["ports"] = state["ports"][:-1]
                            elif event == "busy":
                                state["request-sense"] = BUSY
                            elif event == "changed":
                                state["diagnostics"] = page(entry(0, code=1))
                            else:
                                state["ports"] = link(vacant, port())
                            return
                        # No peer remains on the link and no host counter
                        # changes. Only the drive saw the intervening traffic.
                        state["statistics"] = lambda: {
                            "steady": statistics(800), "increment": statistics(801),
                            "reset": statistics(799), "frozen": statistics(800, 130),
                            "truncated": statistics(800)[:-1]}[event]

                    clean = event == "steady"
                    with patch.object(s, "confirm_checkpoint", confirm):
                        if diagnostic:
                            callback = order.submit(ticket, s.clock)
                            self.assertEqual(len(firmware.commands), int(clean))
                            if callback:
                                state["diagnostics"] = page(entry(15, code=1, hours=0))
                                callback(1)
                                state["diagnostics"] = page(entry(0, code=1))
                                callback(2)
                                self.assertIn("short-self-test", s.proofs)
                        else:
                            with patch.object(os, "pwritev", wraps=os.pwritev) as writes:
                                with order.transfer(ticket, lambda: False) as job:
                                    job.poll(s.clock)
                            self.assertEqual(writes.call_count, int(clean))
                    # Only a clean link can reach the second receipt
                    # confirmation. Both must refer to this exact request.
                    self.assertEqual(seen, [ticket, ticket] if clean else [ticket])
                    if not counter:
                        self.assertNotIn("statistics", requests)
                    self.assertEqual(any(image.read_bytes()), clean and not diagnostic)
                    self.assertEqual(s.lost, not clean)
                    self.assertIsNone(s.decision().grade)
                    if not clean:
                        self.assertFalse(s.possible)
                        text = StringIO()
                        root = order.recorder.directory
                        export_prefix(root, s.journal_witness, text, native=order.recorder)
                        verify_saved_report(root, BytesIO(text.getvalue().encode()), incomplete=True)

    def test_target_only_increment_between_calls_preserves_exact_first_return(self):
        from disktest.evidence import replay
        from .test_direct_order import step
        from .test_write_progress import ready

        for mode, unit in (("write", 512), ("verify", 4096)):
            for foreign in (False, True):
                received = 700
                issue = {"supported": DIRECTORY, "statistics": lambda: statistics(received)}
                with self.subTest(mode=mode, foreign=foreign), connected(
                        blocks=32, unit=unit, window=16*unit, request_bytes=4*unit, issue=issue) as row:
                    order, image, _, _, _ = row
                    s = ready(order, mode)
                    initial = image.read_bytes()
                    calls = []
                    write = os.pwritev

                    def submit(fd, parts, offset):
                        nonlocal received
                        count = write(fd, parts, offset)
                        calls.append((offset, count))
                        received += count//unit + int(foreign and len(calls) == 1)
                        return count

                    with patch.object(os, "pwritev", submit):
                        self.assertEqual(step(order, s), "zero" if mode == "write" else "pattern")
                    returned = (4 if foreign else 16)*unit
                    self.assertEqual(calls, [(i, 4*unit) for i in range(0, returned, 4*unit)])
                    self.assertEqual(image.read_bytes()[returned:], initial[returned:])
                    root = order.recorder.directory
                    saved = replay(root, s.journal_witness)
                    self.assertTrue(saved.verified)
                    self.assertEqual(saved.history.principal_bytes, returned)
                    self.assertEqual(s.lost, foreign)
                    self.assertEqual(s.surface.coverage.count("written"), 0 if foreign else 16)
                    self.assertEqual(s.surface.coverage.count("persisted"), 0)
                    if foreign:
                        self.assertEqual(saved.history.write_progress, (returned, returned))
                        self.assertIsNone(saved.history.pending_write)
                        text = StringIO()
                        export_prefix(root, s.journal_witness, text, native=order.recorder)
                        self.assertIn("Not submitted  bytes", text.getvalue())
                        verify_saved_report(root, BytesIO(text.getvalue().encode()), incomplete=True)

    def test_block_count_requires_the_current_full_general_parameter(self):
        from disktest.sas_logs import received_blocks
        data = statistics((1 << 52)+93)
        self.assertEqual(received_blocks(data),(1 << 52)+93)
        self.assertEqual(received_blocks(statistics(0)),0)
        for bad in (data[:-1],data+b"\x00",b"\x18"+data[1:],data[:1]+b"\x01"+data[2:],
                    statistics(0,130),statistics(0,0),statistics((1<<64)-1),
                    data[:6]+b"\x02\x3f"+data[8:],data[:72]+data[4:16]+data[84:]):
            with self.subTest(header=bad[:8]), self.assertRaises(ValueError):
                received_blocks(bad)

    def test_port_write_during_write_and_just_after_final_readback(self):
        for mode in ("write","verify"):
            for event in ("clean","other-port","counter-only","reset","frozen"):
                with self.subTest(mode=mode,event=event):
                    self.exercise(mode,event)

    def exercise(self,mode,event):
        unit = 4096
        received = 1 << 36
        touched = False
        at_change = []
        def device():
            return statistics(received,130 if event=="frozen" and touched else 2)
        with connected(unit=unit,issue={"supported":DIRECTORY,"statistics":device}) as values:
            order, image, lease, state, requests = values
            ui = prepare(order,mode)
            original = {"write":os.pwritev,"read":os.preadv}
            def operation(kind,fd,buffers,offset,*args):
                nonlocal received,touched
                count = original[kind](fd,buffers,offset,*args)
                if fd != order.owner.disk_fd:
                    return count
                if kind=="write":
                    received += count//unit
                s = order.session
                method = s.active.action.method if s and s.active else None
                last = "readback" if mode=="verify" else "zero"
                if method==last and offset+count==image.stat().st_size and not touched:
                    touched = True
                    at_change.extend(requests)
                    if event=="other-port" and kind=="write":
                        inject_media_change(original["write"], fd, 32*unit, unit)
                    elif event=="other-port":
                        with image.open("r+b",buffering=0) as other:
                            other.seek(32*unit)
                            self.assertEqual(other.write(b"x"*unit),unit)
                    if event in ("other-port","counter-only"):
                        received += 1
                    if event=="reset":
                        received = 0
                return count

            with patch.object(os,"preadv",lambda *a:operation("read",*a)), \
                    patch.object(os,"pwritev",lambda *a:operation("write",*a)):
                s = run(order,ui)
            self.assertTrue(touched)
            if event=="other-port":
                self.assertEqual(image.read_bytes()[32*unit:33*unit], b"x"*unit)
            self.assertEqual(s.decision().grade,"PASS" if event=="clean" else None)
            self.assertIs(s.lost,event!="clean")
            if mode=="verify" and event=="other-port":
                # The local image already changed at readback. No further
                # command may run. The counter-only case must still poll.
                self.assertEqual(requests, at_change)
            else:
                self.assertGreater(requests.count("statistics"), at_change.count("statistics"))
            if event=="clean":
                self.assertTrue(control(s,Command.EXIT))
            text = StringIO()
            root = order.recorder.directory
            export_prefix(root,s.journal_witness,text,native=order.recorder)
            verify_saved_report(root,BytesIO(text.getvalue().encode()),incomplete=event!="clean")

    def test_partial_error_with_only_target_port_accounting_revisits_content(self):
        import errno
        from disktest.evidence import replay
        for changed,foreign in ((0,True),(1,True),(15,True),(1,False),(0,False)):
            received = 100000
            unit = 4096
            with self.subTest(changed=changed, foreign=foreign), connected(
                    unit=unit,blocks=64,window=64*unit,request_bytes=16*unit,
                    issue={"supported":DIRECTORY,"statistics":lambda:statistics(received)}) as values:
                order, image, *_ = values
                ui = prepare(order,"write")
                write = os.pwritev
                failed = False

                def submit(fd,data,offset):
                    nonlocal received,failed
                    if not failed and offset==48*unit and ui.session.active.action.method=="zero":
                        failed = True
                        if changed:
                            with memoryview(data[0]) as view:
                                self.assertEqual(write(fd,[view[:changed*unit]],offset),changed*unit)
                        if foreign:
                            inject_media_change(write, fd, 30*unit, unit)
                        received += changed+int(foreign)
                        raise OSError(errno.EIO,"failed on a different range")
                    size = write(fd,data,offset)
                    received += size//unit
                    return size
                with patch.object(os,"pwritev",submit):
                    s = run(order,ui)
                self.assertTrue(failed)
                self.assertFalse(s.lost)
                self.assertTrue(replay(order.owner._records,s.journal_witness).verified)
                if foreign:
                    self.assertNotEqual(s.decision().grade,"PASS")
                    self.assertIn("readback",s.decision().missing)
                else:
                    self.assertTrue(s.decision().complete)
                    self.assertEqual(s.surface.coverage.count("compared"),64)

    def test_statistics_support_is_fixed_at_inspection_even_if_it_appears_at_baseline(self):
        for gain in (False, True):
            with self.subTest(gain=gain), connected(issue={"statistics":lambda:statistics(0)}) as values:
                order, image, lease, state, requests = values
                ui = prepare(order,"write")
                start = order.start
                def switch(*args):
                    s = start(*args)
                    if gain:
                        state["supported"] = DIRECTORY
                    return s
                with patch.object(order,"start",switch):
                    s = run(order,ui)
                self.assertIs(s.lost,gain)
                self.assertEqual(s.decision().grade,None if gain else "PASS")
                if gain:
                    self.assertEqual(s.principal_blocks,0)
                    self.assertFalse(any(image.read_bytes()))

    def test_accepted_review_expires_when_only_the_target_reports_a_later_write(self):
        for event in ("clean","other-port","malformed","reset","exit"):
            received = 700
            def device():
                return statistics(received)
            with self.subTest(event=event), connected(unit=4096,
                    issue={"supported":DIRECTORY,"statistics":device}) as values:
                order, image, lease, state, requests = values
                ui = prepare(order,"verify")
                write = os.pwritev
                def submit(fd,buffers,offset):
                    nonlocal received
                    count = write(fd,buffers,offset)
                    received += count//4096
                    return count
                with patch.object(os,"pwritev",submit):
                    s = run(order,ui)
                self.assertEqual(s.decision().grade,"PASS")
                if event in ("other-port","exit"):
                    with image.open("r+b",buffering=0) as other:
                        other.seek(30*4096)
                        self.assertEqual(other.write(b"x"*4096),4096)
                    received += 1
                elif event=="malformed":
                    state["statistics"] = lambda: statistics(received)[:-1]
                elif event=="reset":
                    received = 0
                if event=="exit":
                    control(s,Command.EXIT)
                else:
                    self.assertIs(s.review_binding(s.clock),event=="clean")
                self.assertIs(s.lost,event!="clean")
                self.assertEqual(s.decision().grade,"PASS" if event=="clean" else None)
                if event=="clean":
                    self.assertTrue(control(s,Command.EXIT))
                text = StringIO()
                root = order.recorder.directory
                export_prefix(root,s.journal_witness,text,native=order.recorder)
                verify_saved_report(root,BytesIO(text.getvalue().encode()),incomplete=event!="clean")

    def test_review_rechecks_the_held_object_after_the_last_command(self):
        # The statistics page alone can omit a competing write. Model a
        # second handle on the file, or a new local counter at the return.
        for mode in ("write","verify"):
            for event in ("clean","silent","after","counter"):
                with self.subTest(mode=mode,event=event), connected(unit=4096,
                        issue={"supported":DIRECTORY,"statistics":lambda:statistics(0)}) as values:
                    order,image,lease,state,requests = values
                    counter = lease.stat
                    def change():
                        if event=="counter":
                            counters = counter.read_text().split()
                            counters[6] = str(int(counters[6])+8)
                            counter.write_text(" ".join(counters)+"\n")
                        else:
                            with image.open("r+b",buffering=0) as other:
                                other.seek(30*4096)
                                self.assertEqual(other.write(b"z"*4096),4096)
                                os.fsync(other.fileno())
                    if event=="counter":
                        # Use a valid initial host counter even when omitted
                        # by the fixture. Observe it before the order begins.
                        counter.write_text(" ".join(["0"]*17)+"\n")
                    s = run(order,prepare(order,mode))
                    self.assertEqual(s.decision().grade,"PASS")
                    if event=="silent":
                        change()
                    review = order.owner.check_review
                    def late():
                        review()
                        if event in ("after","counter"):
                            change()
                    with patch.object(order.owner,"check_review",late):
                        control(s,Command.EXIT)
                    self.assertEqual(s.lost,event!="clean")
                    self.assertEqual(s.decision().grade,"PASS" if event=="clean" else None)
                    text = StringIO()
                    root = order.recorder.directory
                    export_prefix(root,s.journal_witness,text,native=order.recorder)
                    verify_saved_report(root,BytesIO(text.getvalue().encode()),incomplete=event!="clean")
                    self.assertEqual("Result  PASS" in text.getvalue(),event=="clean")
