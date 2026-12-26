"""W14-03/04 · A04/A09/A11/A12/A23/A28. A clean second look need not mean continuity."""
import os
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from disktest.simulation.direct_fixture import Station, entry, page
from .test_direct_diagnostic import start
from .test_direct_order import launch, prepare, run, step
from .test_linux_station import SECOND, connected


def intervene(order, lease, state, change):
    root = order.recorder.directory
    if change in ("move", "sibling"):
        original = root if change=="move" else root/"unrelated"
        if change=="sibling":
            original.mkdir()
        moved = original.with_name(original.name+"-temporarily-away")
        assert not moved.exists()
        original.rename(moved)
        moved.rename(original)
        if change=="sibling":
            original.rmdir()
        return
    endpoint = state["generic"]
    if change=="bsg":
        endpoint, = (Path(name) for name,_,child in lease.peers.values() if child is None)
    if change=="alias":
        alias = endpoint.with_name("another-name")
        os.link(endpoint,alias)
        endpoint = alias
    flags = os.O_PATH if change=="metadata" else os.O_RDONLY
    fd = os.open(endpoint, flags|os.O_CLOEXEC)
    os.close(fd)


class Continuity(TestCase):
    def test_change_during_final_reservation_blocks_both_write_and_child_removal(self):
        from .test_closing_inventory import change as replace_view
        from .test_received_partitions import incoming, mbr
        for method in ("write","verify"):
            for change in ("metadata","bsg","move","mount","backing","extent","child","parent"):
                with self.subTest(method=method,change=change), incoming(mbr(4096)) as (
                        order,image,removed):
                    ui = prepare(order,"write")
                    s = order.start(ui,ui.preview)
                    for _ in range(16):
                        if s.choose(s.clock).method==method:
                            break
                        step(order,s)
                    self.assertEqual(s.choose(s.clock).method,method)
                    original = image.read_bytes()
                    lease = order.owner.station.exclusion
                    state = {"generic":order.owner._sysfs/"bsg-node"}
                    confirm, reserve = s.confirm_checkpoint, s.journal.require_reservation
                    armed,seen = [],[]

                    def final(ticket):
                        confirm(ticket)
                        armed.append(ticket.action.method)

                    def allocate(folder):
                        result = reserve(folder)
                        if armed and not seen:
                            seen.append(armed[-1])
                            if change in ("metadata","bsg","move"):
                                intervene(order,lease,state,change)
                            else:
                                replace_view(order.owner._sysfs,change)
                        return result

                    with patch.object(s,"confirm_checkpoint",final), \
                            patch.object(s.journal,"require_reservation",allocate), \
                            patch.object(os,"pwritev",wraps=os.pwritev) as writes:
                        self.assertEqual(step(order,s),method)
                    clean = change=="metadata"
                    self.assertEqual(seen,[method])
                    self.assertEqual(writes.call_count,int(clean and method=="write"))
                    self.assertEqual(len(removed),int(clean and method=="verify"))
                    self.assertEqual(image.read_bytes()!=original,clean and method=="write")
                    self.assertEqual(s.lost,not clean)
                    self.assertIsNone(s.decision().grade)

    def test_station_survey_cannot_outlive_the_direct_journal(self):
        from disktest.disposable import BindingChanged
        from disktest.evidence import EVIDENCE_NAME
        for change in ("clean","stamp","segment"):
            with self.subTest(change=change), connected() as (order,image,_,_,_):
                owner = order.owner
                path = order.recorder.directory/EVIDENCE_NAME
                inspect = owner.check
                observed = []

                def survey():
                    inspect()
                    observed.append(change)
                    if change=="stamp":
                        os.utime(path,ns=(1,1))
                    if change=="segment":
                        path.with_name(path.name+".extra").touch()

                with patch.object(owner,"check",survey):
                    if change=="clean":
                        owner.check_dispatch()
                    else:
                        with self.assertRaises(BindingChanged):
                            owner.check_dispatch()
                self.assertEqual(observed,[change])
                self.assertEqual(owner._active,change=="clean")
                self.assertFalse(any(image.read_bytes()))

    def test_returned_store_and_closed_command_reader_before_approval(self):
        for change in ("metadata","sibling","sg","bsg","alias","move"):
            with self.subTest(change=change), connected() as (order,image,lease,state,_):
                ui = prepare(order)
                intervene(order,lease,state,change)
                if change in ("metadata","sibling"):
                    self.assertTrue(order.start(ui,ui.preview).approved)
                else:
                    with self.assertRaises(PermissionError):
                        order.start(ui,ui.preview)
                    self.assertFalse(order.owner._active)
                    with self.assertRaises(PermissionError):
                        order.owner.check()
                self.assertFalse(any(image.read_bytes()))

    def test_transient_change_in_the_last_poll_blocks_writes_and_diagnostics(self):
        for diagnostic in (False,True):
            for change in ("metadata","bsg","move"):
                firmware = Station() if diagnostic else None
                with self.subTest(diagnostic=diagnostic,change=change), connected(
                        firmware=firmware) as (order,image,lease,state,_):
                    if diagnostic:
                        s = start(order,firmware)
                    else:
                        ui = prepare(order)
                        s = order.start(ui,ui.preview)
                    self.assertEqual(step(order,s),"baseline")
                    ticket = launch(s)
                    original = s.submission_cancelled
                    seen = []
                    def poll(t):
                        answer = original(t)
                        if not seen and (not diagnostic or s._diagnostic is not None):
                            seen.append(t)
                            intervene(order,lease,state,change)
                        return answer
                    clean = change=="metadata"
                    with patch.object(s,"submission_cancelled",poll):
                        if diagnostic:
                            callback = order.submit(ticket,s.clock)
                            self.assertEqual(len(firmware.commands),int(clean))
                            if callback:
                                state["diagnostics"] = page(entry(15,code=1,hours=0))
                                callback(1)
                                state["diagnostics"] = page(entry(0,code=1))
                                callback(2)
                                self.assertIn("short-self-test",s.proofs)
                        else:
                            with order.transfer(ticket,lambda:False) as job:
                                job.poll(s.clock)
                            self.assertEqual(any(image.read_bytes()),clean)
                    self.assertEqual(seen,[ticket])
                    self.assertEqual(s.lost,not clean)
                    self.assertIsNone(s.decision().grade)

    def test_exit_withdraws_the_provisional_pass_and_replays_the_same_decision(self):
        from io import BytesIO, StringIO
        from disktest.controls import Command
        from disktest.evidence import replay
        from disktest.execution import control
        from disktest.report import export_prefix, verify_saved_report
        for change in ("metadata","sg","move"):
            with self.subTest(change=change), connected(blocks=32) as (order,_,lease,state,_):
                s = run(order,prepare(order,"verify",tail=True))
                self.assertEqual(s.decision().grade,"PASS")
                intervene(order,lease,state,change)
                clean = change=="metadata"
                self.assertIs(control(s,Command.EXIT),clean)
                self.assertIs(s.closed,clean)
                self.assertIs(s.lost,not clean)
                self.assertEqual(s.decision().grade,"PASS" if clean else None)
                records = order.recorder.directory
                saved = replay(records,s.journal_witness)
                self.assertTrue(saved.verified)
                self.assertEqual(saved.history.review.method,"exit" if clean else "custody")
                self.assertEqual(saved.history.review.decision,s.decision())
                out = StringIO()
                export_prefix(records,s.journal_witness,out,native=order.recorder)
                data = out.getvalue().encode()
                verify_saved_report(records,BytesIO(data),incomplete=not clean)
                with self.assertRaises(ValueError):
                    verify_saved_report(records,BytesIO(data),incomplete=clean)

    def test_seen_then_restored_route_cannot_recover_the_same_approval(self):
        for change in ("clean","phy","control"):
            with self.subTest(change=change), connected() as (order,image,lease,state,_):
                ui = prepare(order)
                station = order.owner.station
                station.check(order.drive)
                if change=="clean":
                    self.assertTrue(order.start(ui,ui.preview).approved)
                    continue
                phy = state["phy"]
                path = phy/"sas_phy"/phy.name/"sas_address"
                old = path.read_bytes()
                control = lease.access
                if change=="phy":
                    path.write_text("0x"+SECOND+"\n")
                else:
                    lease.access = object()
                with self.assertRaises(PermissionError):
                    station.check(order.drive)
                if change=="phy":
                    path.write_bytes(old)
                else:
                    lease.access = control
                with self.assertRaises(PermissionError):
                    order.start(ui,ui.preview)
                self.assertFalse(order.owner._active)
                with self.assertRaises(PermissionError):
                    station.check(order.drive)
                self.assertIsNone(order.session)
                self.assertFalse(any(image.read_bytes()))
