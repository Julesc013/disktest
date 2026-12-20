"""A02/A04/A12/A17/A19/A28. No implicit mapping of endurance to spare capacity."""
from dataclasses import replace
from io import BytesIO, StringIO
import json
from time import monotonic_ns
from unittest import TestCase

from .direct_fixture import External, trial
from .test_direct_order import prepare, run, step
from ..controls import Command
from ..evidence import replay
from ..execution import control
from ..operator_io import export_prefix, verify_saved_report


class Gauge(External):
    """Independent fictional spare supply. Vary one field on the final reading."""
    def __init__(self, change=None):
        self.change = change
        self.samples = []

    def observe_spare(self, session, ticket, drive):
        from ..sas_capture import SpareEvent
        current = SpareEvent(session, ticket, drive.target.identity, drive.target.instance,
                             drive.namespace, monotonic_ns(), 91, "f"*64)
        if len(self.samples) == 3 and self.change:
            if self.change == "missing":
                return None
            if self.change == "old":
                return self.samples[-1]
            current = replace(current, **self.change)
        self.samples.append(current)
        return current


class SolidOrder(TestCase):
    def test_same_direct_engine_reads_all_blocks_and_requires_fresh_evidence(self):
        for unit in (512, 4096):
            gauge = Gauge()
            with self.subTest(unit=unit), trial(unit=unit, ssd=True, external=gauge) as row:
                order, image, root, _, _, issued, _ = row
                ui = prepare(order, "auto", tail=True)
                self.assertEqual(ui.preview.surface, "read")
                s = run(order, ui)
                self.assertEqual(s.decision().grade, "PASS")
                self.assertEqual(image.read_bytes(), b"\xa5"*unit + bytes(126*unit) + b"\x5a"*unit)
                self.assertEqual(issued.count("endurance"), 4)
                self.assertEqual(replay(root, s.journal_witness).history.sample_bytes, 2*unit)
                native = [json.loads(line) for line in (root/"sas.jsonl").read_bytes().splitlines()]
                self.assertEqual([r["method"] for r in native], ["intake", "baseline", "wear", "post"])
                for r, event in zip(native, gauge.samples):
                    self.assertEqual(r["spare"], vars(event))
                    self.assertEqual(event.session, s.session_id)
                    self.assertEqual(event.ticket, r["ticket"])
                    self.assertTrue(r["interval"][0] <= event.observed_ns <= r["interval"][1])
                self.assertEqual(len(gauge.samples), 4)
                self.assertTrue(control(s, Command.EXIT))
                body = StringIO()
                export_prefix(root, s.journal_witness, body, native=order.recorder)
                self.assertIn("wear  ok", body.getvalue())
                verify_saved_report(root, BytesIO(body.getvalue().encode()))

    def test_wrong_media_or_missing_gauge_cannot_start(self):
        for options in (dict(external=External()), dict(external=Gauge(), wrong_rotation=True)):
            with self.subTest(options=options), self.assertRaises(PermissionError):
                with trial(ssd=True, **options):
                    self.fail("no complete inspection")

    def test_last_spare_cannot_be_reused_or_detached_from_its_observation(self):
        for change in ("missing", "old", {"session":"1"*32}, {"ticket":0}, {"instance":False},
                       {"namespace":"lun-2"}, {"identity":"naa.different"}, {"observed_ns":0},
                       {"observed_ns":2**70}, {"percentage":True}, {"percentage":101},
                       {"evidence":"unknown"}, {"percentage":9}, {"percentage":10}):
            with self.subTest(change=change), trial(ssd=True, external=Gauge(change)) as row:
                order, _, root, *_ = row
                ui = prepare(order, "auto")
                s = order.start(ui, ui.preview)
                for method in ("baseline", "read", "read", "write", "flush", "compare", "wear", "verify", "post"):
                    self.assertEqual(step(order, s), method)
                expected = "FAIL" if change == {"percentage":9} else "PASS" if change == {"percentage":10} else None
                self.assertEqual(s.decision().grade, expected)
                if expected == "FAIL":
                    self.assertTrue(control(s, Command.END))
                if expected:
                    self.assertTrue(control(s, Command.EXIT))
                body = StringIO()
                export_prefix(root, s.journal_witness, body, native=order.recorder)
                verify_saved_report(root, BytesIO(body.getvalue().encode()), incomplete=expected is None)
