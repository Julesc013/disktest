"""A02/A04/A12/A17/A19/A28. No implicit mapping of endurance to spare capacity."""
from dataclasses import replace
from io import BytesIO, StringIO
import json
from time import monotonic_ns
from unittest import TestCase

from disktest.simulation.direct_fixture import External, trial
from .test_direct_order import prepare, run, step
from disktest.controls import Command
from disktest.evidence import replay
from disktest.execution import control
from disktest.operator_io import export_prefix, verify_saved_report


class Gauge(External):
    """Independent fictional spare supply. Vary one field on the final reading."""
    def __init__(self, change=None):
        self.change = change
        self.samples = []

    def observe_spare(self, session, ticket, drive):
        from disktest.sas_capture import SpareEvent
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

    def test_link_recovery_does_not_clear_an_adverse_spare_or_endurance_sample(self):
        from disktest.simulation.direct_fixture import reply
        from disktest.sas_order import PathEvent
        for issue in ("clean", "spare", "wear", "fall-at-path", "fall-at-post"):
            gauge = Gauge({"percentage":9} if issue == "spare" else None)
            with self.subTest(issue=issue), trial(ssd=True, external=gauge) as row:
                order, _, root, _, pages, *_ = row
                ui = prepare(order, "auto")
                s = order.start(ui, ui.preview)
                self.assertEqual(step(order, s), "baseline")
                original = pages["endurance"]
                pages["non-medium"] = reply("non-medium", pages["non-medium"].payload[:-1]+b"\x0b")
                def path(scope, ticket, drive, before, after):
                    return PathEvent(scope, ticket, drive.target.identity, drive.target.instance,
                                     drive.namespace, before, after, "host-link-recovered", "a"*64)
                gauge.observe_path = path
                for method in ("read", "read", "write", "flush", "compare", "wear", "path", "verify", "post"):
                    if method == "path" and issue in ("wear", "fall-at-path", "fall-at-post"):
                        used = {"wear":100, "fall-at-path":49, "fall-at-post":99}[issue]
                        pages["endurance"] = reply("endurance", original.payload[:-1]+bytes([used]))
                    self.assertEqual(step(order,s), method)
                    pages["endurance"] = original
                self.assertFalse(s.unresolved_path)
                self.assertEqual(s.decision().grade, "PASS" if issue == "clean" else None)
                if issue != "clean":
                    reason = "wear-regression" if issue.startswith("fall") else "early-wear"
                    self.assertIn(reason, s.decision().missing)
                    self.assertTrue(control(s, Command.END))
                self.assertTrue(control(s, Command.EXIT))
                text = StringIO()
                export_prefix(root, s.journal_witness, text, native=order.recorder)
                verify_saved_report(root, BytesIO(text.getvalue().encode()))
                self.assertIn("Result  "+("PASS" if issue == "clean" else "No grade"), text.getvalue())

    def test_exhaustion_trend_starts_with_the_inspected_bytes_once(self):
        from disktest.simulation.direct_fixture import reply
        for baseline, later in ((50,50), (51,51), (49,49), (49,50)):
            with self.subTest(baseline=baseline, later=later), trial(ssd=True, external=Gauge()) as row:
                order, _, root, _, pages, *_ = row
                ui = prepare(order, "auto")
                s = order.start(ui, ui.preview)
                prefix = pages["endurance"].payload[:-1]
                pages["endurance"] = reply("endurance", prefix + bytes([baseline]))
                self.assertEqual(step(order, s), "baseline")
                pages["endurance"] = reply("endurance", prefix + bytes([later]))
                for method in ("read", "read", "write", "flush", "compare", "wear", "verify", "post"):
                    self.assertEqual(step(order, s), method)
                if baseline < 50:
                    self.assertIn("wear-regression", s.decision().missing)
                    self.assertTrue(control(s, Command.END))
                self.assertEqual(s.decision().grade, None if baseline < 50 else "PASS")
                self.assertTrue(control(s, Command.EXIT))
                body = StringIO()
                export_prefix(root, s.journal_witness, body, native=order.recorder)
                verify_saved_report(root, BytesIO(body.getvalue().encode()))

    def test_partial_health_preserves_independent_endurance_and_spare_through_retry(self):
        from disktest.simulation.direct_fixture import reply
        for used, spare, reason in ((50, 91, None), (100, 91, "uncertain-health"),
                                    (50, 9, "uncertain-health"), (49, 91, "wear-regression"),
                                    (99, 91, "wear-regression")):
            with self.subTest(used=used, spare=spare), trial(ssd=True, external=Gauge({"percentage":spare})) as row:
                order, _, root, _, pages, *_ = row
                ui = prepare(order, "auto")
                s = order.start(ui, ui.preview)
                for method in ("baseline", "read", "read", "write", "flush", "compare", "wear", "verify"):
                    self.assertEqual(step(order, s), method)
                originals = pages.copy()
                pages["verify-errors"] = reply("verify-errors", pages["verify-errors"].payload[:-1])
                pages["endurance"] = reply("endurance", pages["endurance"].payload[:-1]+bytes([used]))
                self.assertEqual(step(order, s), "post")
                self.assertIsNone(s.decision().grade)
                pages.update(originals)
                waiting = s.choose(s.clock)
                self.assertEqual(waiting.method, "wait")
                s.clock = waiting.wake
                self.assertEqual(step(order, s), "post")
                if reason:
                    self.assertIn(reason, s.decision().missing)
                    self.assertIsNone(s.decision().grade)
                    self.assertTrue(control(s, Command.END))
                else:
                    self.assertEqual(s.decision().grade, "PASS")
                self.assertTrue(control(s, Command.EXIT))
                body = StringIO()
                export_prefix(root, s.journal_witness, body, native=order.recorder)
                verify_saved_report(root, BytesIO(body.getvalue().encode()))

    def test_later_path_event_cannot_clear_an_earlier_unexplained_increment(self):
        from disktest.simulation.direct_fixture import reply
        from disktest.sas_order import PathEvent
        for first in (False, True):
            gauge = Gauge()
            def path(scope, ticket, drive, before, after):
                if before == 10 and not first:
                    return None
                return PathEvent(scope, ticket, drive.target.identity, drive.target.instance,
                                 drive.namespace, before, after, "host-link-recovered", "c"*64)
            gauge.observe_path = path
            with self.subTest(first=first), trial(ssd=True, external=gauge) as row:
                order, _, _, _, pages, *_ = row
                ui = prepare(order, "auto")
                s = order.start(ui, ui.preview)
                prefix = pages["non-medium"].payload[:-1]
                for _ in range(24):
                    action = s.choose(s.clock)
                    if action.method == "wait":
                        if action.wake is None or s.clock > 2:
                            break
                        s.clock = action.wake
                        continue
                    if action.method == "review":
                        break
                    if action.method in ("wear", "post"):
                        count = 11 if action.method == "wear" else 12
                        pages["non-medium"] = reply("non-medium", prefix+bytes([count]))
                    step(order, s)
                self.assertEqual(s.decision().grade, "PASS" if first else None)
                self.assertEqual(s.unresolved_path, not first)
                self.assertEqual(s.counter_change, (11, 12) if first else (10, 12))
