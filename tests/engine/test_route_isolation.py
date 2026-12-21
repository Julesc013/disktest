"""Direct orders in a single interpreter may overlap without changing process I/O."""
from unittest import TestCase
from disktest import linux_owner, linux_view, sas_order, sas_wire
from disktest.simulation.direct_fixture import trial, SolidStation
from .test_direct_order import prepare, run


def entries():
    return (linux_view.opened_disk, linux_view.backing_device, linux_owner._open_selected,
            sas_wire._submit, getattr(sas_order, "_open_direct", None), getattr(sas_order, "STATIONS", None))


class RouteIsolation(TestCase):
    def test_private_order_does_not_install_process_wide_hardware_or_io_hooks(self):
        native = entries()
        with trial() as (order, *_):
            self.assertTrue(all(a is b for a,b in zip(native, entries())))
            with self.assertRaises(PermissionError):
                with sas_order.acquire(order.owner.row, None, None):
                    self.fail("a different caller inherited the fixture")

    def test_interleaved_orders_keep_independent_geometry_transport_and_evidence(self):
        with trial(unit=1024) as (first, file_a, _, _, _, sent_a, _):
            with trial(unit=8192, ssd=True, external=SolidStation()) as (second, file_b, _, _, _, sent_b, _):
                original = list(sent_b)
                front = prepare(first, "verify")
                self.assertTrue(sent_a)
                self.assertEqual(sent_b, original)
                before = list(sent_a)
                rear = prepare(second, "read")
                self.assertEqual(sent_a, before)
                self.assertTrue(sent_b)
                self.assertNotEqual(first.drive.target.logical,second.drive.target.logical)
                run(first, front)
                self.assertEqual(first.session.decision().grade, "PASS")
                self.assertFalse(any(file_b.read_bytes()))
                content = file_a.read_bytes()
                run(second, rear)
                self.assertEqual(second.session.decision().grade, "PASS")
                self.assertTrue(any(file_b.read_bytes()))
                self.assertEqual(content, file_a.read_bytes())
                self.assertNotEqual(first.session.session_id,second.session.session_id)
