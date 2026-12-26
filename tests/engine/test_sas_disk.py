"""A01/A02/A12/A17. Independent binary SAS disk observations and real file trials."""
from contextlib import redirect_stdout
from dataclasses import replace
from io import StringIO
from unittest import TestCase
from unittest.mock import patch

from disktest.simulation import rehearse
from .bench import Bench, HDD
from .test_sas_logs import page, parameter
from disktest.assessment import Capture
from disktest.health_provider import Channel, Frame, Route
from disktest.sas_activity import DiagnosticRun


def pages(counts, width=4):
    non_medium = page(6, parameter(0, 0, b"\x0a"))
    return (non_medium,) + tuple(page(code, parameter(6, 0, n.to_bytes(width, "big")))
                                 for code, n in zip((2, 3, 5), counts))


def take(b, channel, raw, **kw):
    s = b.session
    t = s.launch(s.choose(b.now), HDD, b.now)
    point = Capture(HDD, s.evidence_scope, t.sequence, "sample-%d" % t.sequence, b.now, b.now)
    frame = Frame(channel.route, point, t, raw, **kw)
    result = channel.receive(frame, now=b.now)
    s.settle(t, result, b.now)
    return result


class SasDisk(TestCase):
    route = Route("sas", "fixture", 3, "epoch", "Drive", "F1")

    def test_three_independent_error_pages_are_required_and_cannot_cancel(self):
        for change in ("stable", "offset", "growth", "width", "saturated", "truncated", "reordered", "extra"):
            with self.subTest(change=change):
                b = Bench()
                b.admit()
                s = b.session
                channel = Channel(s, self.route)
                raw = pages((2, 3, 4))
                first = take(b, channel, raw)
                self.assertEqual((first.health.non_medium, first.health.media_errors), (10, 9))
                b.expect("write flush compare zero flush verify")
                if change == "offset":
                    raw = pages((2, 2, 5))
                elif change == "growth":
                    raw = pages((3, 3, 4))
                elif change == "width":
                    raw = pages((2, 3, 4), width=8)
                elif change == "saturated":
                    raw = pages((2, 2**32-1, 4))
                elif change == "truncated":
                    raw = raw[:-1] + (raw[-1][:-1],)
                elif change == "reordered":
                    raw = raw[:1] + (raw[2], raw[1], raw[3])
                kw = {"media_count": 9} if change == "extra" else {}
                last = take(b, Channel(s, self.route), raw, **kw)
                self.assertEqual(s.decision().grade, "PASS" if change == "stable" else None)
                if change == "offset":
                    self.assertIn("native-warning", s.decision().missing)
                if change == "growth":
                    self.assertIn("media-growth", s.decision().missing)
                if change not in ("stable", "growth"):
                    self.assertNotEqual(last.result, "ok")

    def test_export_binds_supplemental_fields_to_the_acquisition(self):
        from .test_health_provider import begin, acquire, scsi
        digests = set()
        for count, spare in ((0, 91), (1, 91), (0, 99)):
            b, ch = begin("sas")
            r = acquire(b, ch, scsi(10), media_count=count, spare=spare)
            digests.add(r.health.observation)
        self.assertEqual(len(digests), 3)

    def test_hdd_terminal_uses_decoded_frames_and_observed_firmware_transition(self):
        observe = DiagnosticRun.poll
        events = []
        def trace(owner, snapshot, **options):
            answer = observe(owner, snapshot, **options)
            events.append(answer.result)
            return answer
        for method in ("smart", "verify"):
            out = StringIO()
            events.clear()
            with self.subTest(method=method), redirect_stdout(StringIO()), patch.object(DiagnosticRun, "poll", trace):
                self.assertEqual(rehearse.exercise(method, report_to=out), 0)
                self.assertEqual(events, ["active", "ok"] if method == "smart" else [])
                lines = out.getvalue().splitlines()
                self.assertGreaterEqual(sum(row.startswith("Health source  sas-") for row in lines), 2)
                self.assertGreaterEqual(len({row for row in lines if row.startswith("Acquisition SHA-256")}), 2)
                self.assertLess(lines.index("post  ok"), lines.index("Result  PASS"))

    def test_protocol_chronology_includes_active_and_terminal_diagnostic_captures(self):
        from disktest.sas_activity import DiagnosticRun
        from .test_sas_activity import observation, page, ACTIVE, DONE
        from .bench import ORDER
        target = replace(HDD, extended_self_test_supported=True)
        for fault in ("earlier", "same", "fresh"):
            with self.subTest(fault=fault):
                b = Bench(target)
                b.admit(replace(ORDER, extended_self_test=True))
                s = b.session
                channel = Channel(s, self.route)
                def acquired(n, name):
                    t = s.launch(s.choose(0), target, 0)
                    point = Capture(target, s.evidence_scope, n, name, 0, 0)
                    receipt = channel.receive(Frame(self.route, point, t, pages((0, 0, 0))), now=0)
                    s.settle(t, receipt, 0)
                acquired(1, "baseline")
                b.expect("write flush compare zero flush")
                t = s.launch(s.choose(0), target, 0)
                before = observation(s, 4, page(), at=0)
                owner = DiagnosticRun(s, t, before, lun=3, accepted=True)
                for n, row in ((5, ACTIVE), (6, DONE)):
                    obs = observation(s, n, page(row), at=0, quiet=n == 6)
                    s.settle(t, owner.poll(obs, now=0), 0)
                b.expect("verify")
                acquired(5 if fault == "earlier" else 7, "input-6" if fault == "same" else "post")
                self.assertEqual(s.decision().grade, "PASS" if fault == "fresh" else None)

    def test_damage_to_one_page_never_erases_a_change_on_another(self):
        for damage in ("saturated", "frozen", "frozen-change", "short", "missing", "null", "oversize",
                       "shifted", "zero-page", "short-directory", "duplicate-directory", "subpage"):
            for count in (2, 8):
                with self.subTest(damage=damage, count=count):
                    b = Bench()
                    b.admit()
                    s = b.session
                    ch = Channel(s, self.route)
                    take(b, ch, pages((2, 3, 4)))
                    b.expect("write flush compare zero flush verify")
                    raw = pages((count, 3, 4))
                    bad = raw[-1][:-1] if damage == "short" else pages((2, 3, 2**32-1))[-1]
                    if damage in ("frozen", "frozen-change"):
                        # Control with DU and the original number, then a new
                        # frozen number. The old "frozen" input was 0xffffffff.
                        value = 4 if damage == "frozen" else 5
                        bad = page(5, parameter(6, 0x80, value.to_bytes(4, "big")))
                    body = {"zero-page":(b"\0"+raw[0][1:],)+raw[1:],
                            "short-directory":(bytes.fromhex("000000070002"),)+raw,
                            "duplicate-directory":(bytes.fromhex("000000080002030505061018"),)+raw,
                            "subpage":(bytes.fromhex("0001000700020305061018"),)+raw,
                            "missing": raw[:-1], "null": raw[:-1]+(None,),
                            "oversize": raw[:-1]+(bytes(65540),), "shifted": raw[1:]}.get(damage, raw[:-1]+(bad,))
                    first = take(b, ch, body)
                    self.assertNotEqual(first.result, "ok")
                    b.expect("wait")
                    take(b, ch, pages((2, 3, 4)))
                    changed = count == 8 or damage in ("saturated", "frozen-change")
                    self.assertEqual(s.decision().grade, None if changed else "PASS")

    def test_changed_verify_scope_is_contrary_even_with_unchanged_counts(self):
        full = bytes.fromhex("0000000700020305061018")
        reduced = bytes.fromhex("00000006000203061018")
        for initial,fresh in ((full,reduced),(reduced,full)):
            with self.subTest(first=initial):
                b = Bench()
                b.admit()
                s = b.session
                channel = Channel(s,self.route)
                def batch(directory):
                    counts = pages((0,0,0))
                    return (directory,)+(counts if directory==full else counts[:-1])
                self.assertEqual(take(b,channel,batch(initial)).result,"ok")
                b.expect("write flush compare zero flush verify")
                original = s.scsi_counters
                self.assertEqual(take(b,channel,batch(fresh)).result,"unknown")
                self.assertIs(s.scsi_counters,original)
                b.expect("wait")
                take(b,channel,batch(initial))
                self.assertIn("native-warning",s.decision().missing)
                self.assertIsNone(s.decision().grade)
                self.assertFalse(s.failures)

    def test_delayed_quiescence_gets_a_new_capture_on_every_poll(self):
        from disktest.sas_capture import HealthStream
        original = HealthStream.diagnostic
        seen = []
        def delayed(owner, ticket, read, point, *, quiescent):
            # Delay the independent quiescence input before acquisition.
            # Editing a completed receipt must itself be rejected.
            sample, batch = original(owner, ticket, read, point, quiescent=quiescent and len(seen) != 2)
            seen.append(sample.capture.raw_id)
            if len(seen) > 4:
                self.fail("reused captured completion never settled")
            return sample, batch
        with patch.object(HealthStream, "diagnostic", delayed), redirect_stdout(StringIO()), \
                patch("disktest.execution.monotonic", side_effect=range(1000)):
            self.assertEqual(rehearse.exercise("smart"), 0)
        self.assertEqual(len(seen), 4)
        self.assertEqual(len(set(seen)), len(seen))

    def test_no_frozen_increment_disappears_on_a_clean_retry(self):
        from disktest.health_provider import disk_health
        initial = pages((2, 3, 4))
        _, valid, vector = disk_health(None, initial, "hdd")
        self.assertTrue(valid)
        for i, code in enumerate((6, 2, 3, 5)):
            for damage in ("identical", "increment", "saturated", "reset"):
                with self.subTest(code=code, damage=damage):
                    raw = bytearray(initial[i])
                    raw[6] |= 0x80
                    if damage == "saturated":
                        raw[8:] = b"\xff"*raw[7]
                    if damage == "increment":
                        raw[-1] += 1
                    if damage == "reset":
                        raw[-1] = 0
                    body = initial[:i]+(bytes(raw),)+initial[i+1:]
                    if damage == "identical":
                        with self.assertRaises(ValueError):
                            disk_health(vector, body, "hdd")
                    else:
                        reading, valid, fresh = disk_health(vector, body, "hdd")
                        self.assertFalse(valid)
                        self.assertIsNone(fresh)
                        self.assertTrue(reading.advisory)
