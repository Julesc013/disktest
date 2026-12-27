"""A02/A07/A17–A20. Synthetic protocol observations, never discovery or real profiles."""
from dataclasses import replace
import json
from unittest import TestCase

from .bench import Bench, ORDER, SSD, Report
from .test_sas_activity import observation, page as tests
from .test_sas_logs import page, parameter
from disktest.assessment import Capture


def log(used=50, error=0, flags=0, spare=91):
    raw = bytearray(512)
    raw[:6] = bytes([flags, 0x20, 1, spare, 10, used])
    raw[160:176] = error.to_bytes(16, "little")
    raw[176:192] = (2**100+7).to_bytes(16, "little")
    return bytes(raw)


def scsi(count, used=50):
    return (page(6, parameter(0, 0, count.to_bytes(4, "big"))),
            page(17, parameter(1, 3, bytes((0, 0, 0, used)))))


def ata(status=0, **changes):
    values = dict(model_name="Fixture", firmware_version="0-A", serial_number=SSD.identity,
                  smartctl={"exit_status":status}, smart_status={"passed":True},
                  ata_smart_attributes={"table":[{"id":n, "raw":{"value":v}}
                                                 for n, v in ((201, 0), (202, 20), (203, 91))]})
    values.update(changes)
    return json.dumps(values).encode("ascii")


def begin(protocol, **changes):
    from disktest.health_provider import Channel, Route, Attributes
    b = Bench(SSD)
    b.admit(replace(ORDER, scratch=protocol in ("sas", "scsi", "fc")))
    route = Route(protocol, "path-A", 3, "power-epoch-1", "Fixture", "0-A")
    rule = Attributes("Fixture", "0-A", 201, 202, 203, remaining=True)
    options = dict(attributes=rule if protocol in ("ata", "sat") else None,
                   per_namespace=protocol == "nvme")
    options.update(changes)
    return b, Channel(b.session, route, **options)


def acquire(b, channel, raw, **changes):
    from disktest.health_provider import Frame
    s = b.session
    t = s.launch(s.choose(b.now), SSD, b.now)
    n = t.sequence
    at = Capture(SSD, s.evidence_scope, n, "raw-%d" % n, b.now, b.now)
    values = dict(route=channel.route, capture=at, ticket=t, payload=raw, path_count=10,
                  media_count=0, spare=91, exit_status=0)
    values.update(changes)
    r = channel.receive(Frame(**values), now=b.now)
    s.settle(t, r, b.now)
    return r


class HealthProvider(TestCase):
    def check_final_retry(self, protocol, good, raw, **options):
        from disktest.sas_activity import activity
        b, ch = begin(protocol)
        s = b.session
        if options.pop("foreign", False):
            options["route"] = replace(ch.route, unit=4)
        self.assertEqual(acquire(b, ch, good).result, "ok")
        if protocol in ("sas", "scsi", "fc"):
            b.expect("label")
            t = s.launch(s.choose(0), SSD, 0)
            s.settle(t, activity(s, t, observation(s, 2, tests(), at=0), lun=3, now=0), 0)
            acquire(b, ch, good)
            b.expect("read clear")
        else:
            b.expect("read")
        b.expect("write flush compare")
        acquire(b, ch, good)
        b.expect("verify")
        partial = acquire(b, ch, raw, **options)
        self.assertEqual(partial.result, "unknown")
        self.assertNotIn("post", s.proofs)
        b.expect("wait")
        self.assertEqual(acquire(b, ch, good).result, "ok")
        self.assertFalse(s.failures)
        return s.decision(), partial.health

    def test_missing_supplement_cannot_hide_an_independent_ssd_change_at_final_health(self):
        for protocol in ("sas", "scsi", "fc", "nvme", "ata", "sat"):
            scsi_route = protocol in ("sas", "scsi", "fc")
            failures = ("wear", "media", "path") if scsi_route else ("wear", "media", "spare", "warning")
            for issue in ("clean", "foreign") + failures:
                with self.subTest(protocol=protocol, issue=issue):
                    wear = issue in ("wear", "foreign")
                    media = int(issue == "media")
                    spare = 2 if issue == "spare" else 91
                    options = dict(path_count=None)
                    if scsi_route:
                        good = scsi(10)
                        raw = scsi(11 if issue == "path" else 10, 100 if wear else 50)
                        options = dict(spare=None, media_count=media)
                    elif protocol == "nvme":
                        good = log()
                        raw = log(100 if wear else 50, media, 8 if issue == "warning" else 0, spare)
                    else:
                        good = ata()
                        table = [{"id": key, "raw": {"value": value}} for key, value in
                                 ((201, media), (202, 0 if wear else 20), (203, spare))]
                        raw = ata(ata_smart_attributes={"table": table}, smart_status={"passed": issue != "warning"})
                    decision, health = self.check_final_retry(protocol, good, raw, foreign=issue == "foreign", **options)
                    self.assertEqual(decision.grade, None if issue in failures else "PASS")
                    if issue in failures:
                        reason = "native-warning" if issue == "warning" else "uncertain-health"
                        self.assertIn(reason, decision.missing)
                    if issue == "foreign":
                        self.assertIsNone(health)
                    else:
                        self.assertIsNotNone(health)
                        self.assertIsNotNone(health.observation)
                        self.assertIsNone(health.spare if scsi_route else health.non_medium)

    def test_one_missing_or_invalid_ssd_field_does_not_discard_its_neighbours(self):
        for changed in (False, True):
            grade = None if changed else "PASS"
            used = 100 if changed else 50
            for absent in ("media", "wear", "spare", "status"):
                with self.subTest(protocol="sat", absent=absent, changed=changed):
                    data = json.loads(ata())
                    table = data["ata_smart_attributes"]["table"]
                    table[1]["raw"]["value"] = 0 if changed else 20
                    if absent == "status":
                        del data["smart_status"]
                    elif absent == "wear":
                        table[0]["raw"]["value"] = int(changed)
                        table[1]["raw"]["value"] = True
                    else:
                        del table[0 if absent == "media" else 2]
                    decision, health = self.check_final_retry("sat", ata(), json.dumps(data).encode())
                    self.assertEqual(decision.grade, grade)
                    self.assertIsNotNone(health)
                    self.assertIsNone(getattr(health, {"media":"media_errors", "wear":"life_left",
                                                       "spare":"spare", "status":"advisory"}[absent]))
            for offset in (3, 4):
                with self.subTest(protocol="nvme", offset=offset, changed=changed):
                    raw = bytearray(log(used))
                    raw[offset] = 101
                    decision, health = self.check_final_retry("nvme", log(), bytes(raw))
                    self.assertEqual(decision.grade, grade)
                    self.assertIsNotNone(health)
                    self.assertEqual(health.used_percent(), used)
                    self.assertEqual(health.spare, None if offset == 3 else 91)
            with self.subTest(protocol="sas", changed=changed):
                decision, health = self.check_final_retry("sas", scsi(10), scsi(10, used), media_count=None)
                self.assertEqual(decision.grade, grade)
                self.assertIsNotNone(health)
                self.assertIsNone(health.media_errors)
                self.assertEqual(health.used_percent(), used)

    def test_hpe_counter_increase_does_not_grant_or_cancel_coverage(self):
        from disktest.sas_activity import activity
        for protocol in ("sas", "scsi", "fc"):
            with self.subTest(route=protocol):
                b, channel = begin(protocol)
                s = b.session
                self.assertEqual(acquire(b, channel, scsi(10)).result, "ok")
                b.expect("label")
                t = s.launch(s.choose(0), SSD, 0)
                s.settle(t, activity(s, t, observation(s, 2, tests(), at=0), lun=3, now=0), 0)
                self.assertEqual(acquire(b, channel, scsi(11)).health.non_medium, 11)
                self.assertEqual(s.gaps(), ((0, 32),))
                self.assertIn("path", s.decision().missing)
                b.expect("path read clear write flush compare")
                acquire(b, channel, scsi(11))
                b.expect("verify")
                acquire(b, channel, scsi(11))
                b.expect("review")
                self.assertEqual(s.decision().grade, "PASS")
                self.assertEqual(s.wear_level, "warning")
                self.assertEqual(b.spans("read"), [(0, 32)])

    def test_nvme_namespace_little_endian_full_width_and_temperature_advisory(self):
        for used in (49, 50, 80, 99, 100, 101, 255):
            with self.subTest(used=used):
                b, channel = begin("nvme")
                value = 2**118 + 37
                first = acquire(b, channel, log(used, value, 2))
                self.assertEqual(first.health.media_errors, value)
                self.assertEqual(first.health.non_medium, 10)
                self.assertEqual(first.health.advisory, "temperature")
                self.assertEqual(first.health.life_used, used)
                b.expect("read write flush compare")
                acquire(b, channel, log(used, value))
                b.expect("verify")
                acquire(b, channel, log(used, value))
                self.assertEqual(b.session.decision().grade, "PASS" if used < 100 else "FAIL")

    def test_namespace_or_transport_uncertainty_never_certifies_a_target(self):
        for change in ("controller", "foreign", "reset", "no-scope", "no-path", "missing", "short",
                       "long", "critical", "spare", "reserved"):
            with self.subTest(change=change):
                b, channel = begin("nvme", per_namespace=change != "no-scope")
                raw, options = log(), {}
                if change in ("controller", "foreign", "reset"):
                    delta = {"controller":dict(unit=0xffffffff), "foreign":dict(endpoint="other"),
                             "reset":dict(epoch="unknown")}[change]
                    options["route"] = replace(channel.route, **delta)
                elif change == "no-path":
                    options["path_count"] = None
                else:
                    raw = {"short":raw[:-1], "long":raw+b"x", "missing":None,
                           "critical":log(flags=8), "spare":log(spare=101), "reserved":log(flags=128)}.get(change,raw)
                result = acquire(b, channel, raw, **options)
                self.assertNotEqual(result.result, "ok")
                self.assertIsNone(b.session.baseline)
                self.assertFalse(b.session.failures)
                self.assertEqual(b.session.choose(0).method, "wait")

    def test_ata_and_sat_require_exact_field_profile_and_underlying_identity(self):
        for protocol in ("ata", "sat"):
            b, channel = begin(protocol)
            r = acquire(b, channel, ata())
            self.assertEqual((r.health.life_left, r.health.used_percent(), r.health.spare), (20, 80, 91))
            self.assertEqual(r.health.media_errors, 0)
            b.expect("read write flush compare")
            acquire(b, channel, ata())
            b.expect("verify")
            acquire(b, channel, ata())
            self.assertEqual(b.session.decision().grade, "PASS")
            for bad in (ata(model_name="other"), ata(serial_number="bridge"), ata(firmware_version="0-B"),
                        ata(smart_status={"passed":False}), ata(4), ata(8), ata()[:-1]+b',"serial_number":"x"}',
                        ata().replace(b'"value": 20', b'"value": true'), ata().replace(b'"id": 202', b'"id": 201'),
                        ata().replace(b'"value": 20', b'"value": "20"'), b' '*1048577):
                b, channel = begin(protocol)
                with self.subTest(protocol=protocol, example=bad[:24]):
                    self.assertNotEqual(acquire(b, channel, bad).result, "ok")
                    self.assertFalse(b.session.failures)
                    self.assertIsNone(b.session.baseline)

    def test_mixed_command_status_preserves_scoped_adverse_evidence_without_grading(self):
        for code in (4, 8, 12, 64, 128):
            b, channel = begin("sat")
            result = acquire(b, channel, ata(code).replace(b'"value": 20', b'"value": 0'), exit_status=code)
            self.assertNotEqual(result.result, "ok")
            self.assertEqual(result.health.life_left, 0)
            self.assertIn("uncertain-health", b.session.decision().missing)
            self.assertFalse(b.session.failures)

    def test_unattributed_data_cannot_replace_a_native_final_observation(self):
        b, channel = begin("nvme")
        acquire(b, channel, log())
        b.expect("read write flush compare")
        prior = acquire(b, channel, log())
        b.expect("verify")
        b.inject("post", Report(SSD, "ok", b.health))
        b.expect("post")
        self.assertIsNone(b.session.decision().grade)
        self.assertNotIn("post", b.session.proofs)
        self.assertTrue(prior.health.source)

    def test_rewrapping_a_cached_wear_response_never_certifies_final_health(self):
        for reattach in (True, False):
            b, channel = begin("nvme")
            acquire(b, channel, log())
            b.expect("read write flush compare")
            prior = acquire(b, channel, log())
            b.expect("verify")
            s = b.session
            t = s.launch(s.choose(0), SSD, 0)
            s.settle(t, Report(SSD, "ok", prior.health, captured_for=t if reattach else None), 0)
            self.assertIsNone(s.decision().grade)
            self.assertFalse(s._current_post())
            b.expect("wait")
            acquire(b, channel, log())
            b.expect("review")
            self.assertEqual(s.decision().grade, "PASS")

    def test_critical_native_warning_cannot_be_forgotten_after_clean_followup(self):
        for flag in (1, 4, 8, 16, 128):
            with self.subTest(flag=flag):
                b, channel = begin("nvme")
                acquire(b, channel, log(flags=flag))
                b.expect("wait")
                acquire(b, channel, log())
                b.expect("read write flush compare")
                acquire(b, channel, log())
                b.expect("verify")
                acquire(b, channel, log())
                self.assertIsNone(b.session.decision().grade)
                self.assertIn("native-warning", b.session.decision().missing)
                self.assertFalse(b.session.failures)

    def test_scope_and_advisory_survive_a_guarded_export(self):
        from io import StringIO
        from .test_file_workloads import exercise
        from disktest.operator_io import export_prefix
        from disktest.health_provider import Channel, Frame, Route
        from disktest.evidence import replay
        with exercise("read") as (s, worker, root, file):
            route = Route("nvme", "scoped-device", 3, "epoch", "Fixture", "0-A")
            channel = Channel(s, route, per_namespace=True)
            t = s.launch(s.choose(0), s.plan.target, 0)
            point = Capture(s.plan.target, s.evidence_scope, 1, "unique", 0, 0)
            raw = log(flags=2)
            receipt = channel.receive(Frame(route, point, t, raw, path_count=10), now=0)
            s.settle(t, receipt, 0)
            recorded = replay(root, s.journal_witness).history.review.health
            self.assertEqual(recorded, receipt.health)
            out = StringIO()
            export_prefix(root, s.journal_witness, out)
            for token in ("temperature", recorded.source, recorded.observation):
                self.assertIn(token, out.getvalue())
