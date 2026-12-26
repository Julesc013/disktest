"""W14-03/04 · A04/A09/A11/A12/A23/A28. A clean second look need not mean continuity."""
import os
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from disktest.simulation.direct_fixture import Station, entry, page
from .test_direct_diagnostic import start
from .test_direct_order import launch, prepare, step
from .test_linux_station import connected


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
