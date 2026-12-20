"""A01/A02/A04/A08/A12/A17/A28. Scoped SAS commands before and after each reading."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import patch

from .test_sas_wire import PAGES, SELECTED
from .test_sas_disk import pages
from .bench import Bench
from ..assessment import Capture
from ..sas_wire import Reply, COMMANDS


def reply(name, body):
    cmd, length = COMMANDS[name]
    return Reply(cmd, body, b"", 0,0,0,0,0,0, length-len(body), 0, 5, length)


def fixture():
    names = ("inquiry", "serial", "identity", "characteristics", "capacity",
             "non-medium", "write-errors", "read-errors", "verify-errors")
    return {name: reply(name, body) for name,body in zip(names, PAGES+pages((0,0,0)))}


class Acquisition(TestCase):
    def test_independent_attachment_cross_check_encloses_the_health_commands(self):
        from ..sas_capture import capture
        items = fixture()
        for change in ("clean", "serial", "firmware", "foreign", "status", "short"):
            history = []
            def sample(name):
                history.append(name)
                r = items[name]
                if change == "serial" and name == "serial" and history.count(name)==2:
                    return reply(name, r.payload.replace(b"0001", b"0002"))
                if change == "firmware" and name == "inquiry" and history.count(name)==2:
                    return reply(name, r.payload[:-1]+b"8")
                if change == "foreign" and name == "read-errors":
                    return items["write-errors"]
                if change == "status" and name == "capacity":
                    return replace(r, status=2)
                if change == "short" and name == "inquiry":
                    return replace(r, resid=r.resid+1)
                return r
            with self.subTest(change=change):
                if change == "clean":
                    sampled = capture(SELECTED, sample)
                    self.assertEqual(sampled.identity.revision, "E007")
                    self.assertEqual(sampled.pages,pages((0,0,0)))
                    self.assertEqual(history[:5], history[-5:])
                    self.assertEqual(history.count("serial"), 2)
                    self.assertTrue(sampled.complete)
                    self.assertEqual(len(sampled.fingerprint),64)
                else:
                    with self.assertRaises((PermissionError, ValueError)):
                        capture(SELECTED, sample)

    def test_partial_error_and_firmware_change_cannot_grant_final_credit(self):
        from ..sas_capture import capture, HealthStream
        for condition in ("stable","growth","failed-neighbour","firmware","port"):
            with self.subTest(condition=condition):
                items = fixture()
                first = capture(SELECTED, items.__getitem__)
                b = Bench(SELECTED.target)
                b.admit()
                s = b.session
                stream = HealthStream(s, first, "0:0:0:3", "epoch")
                t = s.launch(s.choose(0), s.plan.target, 0)
                point = Capture(s.plan.target,s.evidence_scope,1,"one",0,0)
                second = stream.collect(t, items.__getitem__)
                s.settle(t, stream.receive(t, second, point, now=0), 0)
                b.expect("write flush compare zero flush verify")
                if condition in ("growth","failed-neighbour"):
                    items["read-errors"] = reply("read-errors",pages((0,1,0))[2])
                if condition == "failed-neighbour":
                    items["write-errors"] = replace(items["write-errors"],host_status=2)
                if condition == "firmware":
                    items["inquiry"] = reply("inquiry",PAGES[0][:-1]+b"8")
                if condition == "port":
                    items["identity"] = reply("identity",PAGES[2][:-1]+b"5")
                t = s.launch(s.choose(0),s.plan.target,0)
                third = stream.collect(t, items.__getitem__)
                point = replace(point,sequence=2,raw_id="two")
                result = stream.receive(t,third,point,now=0)
                s.settle(t,result,0)
                if condition == "stable":
                    self.assertEqual(s.decision().grade,"PASS")
                else:
                    self.assertIsNone(s.decision().grade)
                    if condition in ("firmware","port"):
                        self.assertTrue(s.lost)
                    if condition == "failed-neighbour":
                        self.assertTrue(s.concerns)

    def test_route_must_bind_the_selected_lun(self):
        from ..sas_capture import capture, HealthStream
        first = capture(SELECTED, fixture().__getitem__)
        b = Bench(SELECTED.target)
        b.admit()
        for address in ("0:0:0:4","0:0:0","1:2:3:-1","1:2:3:03"):
            with self.assertRaises((ValueError,PermissionError)):
                HealthStream(b.session, first, address, "epoch")

    def test_cli_both_models_must_use_the_same_capture_and_status_path(self):
        from . import rehearse
        from .. import sas_capture
        from contextlib import redirect_stdout
        from io import StringIO
        for fixture_name in ("hdd","hpe-ssd"):
            with patch.object(sas_capture,"capture",wraps=sas_capture.capture) as seen, redirect_stdout(StringIO()):
                self.assertEqual(rehearse.exercise("auto",fixture=fixture_name),0)
                self.assertGreaterEqual(seen.call_count, 3)

    def test_an_earlier_observation_cannot_be_relabelled_as_post_work(self):
        from ..sas_capture import capture, HealthStream
        for kind in ("pre-work", "pre-baseline", "restart-port", "truncated", "relabelled-port"):
            with self.subTest(kind=kind):
                items = fixture()
                take = lambda: capture(SELECTED, items.__getitem__)
                first = take()
                b = Bench(SELECTED.target)
                b.admit()
                s = b.session
                stream = HealthStream(s, first, "0:0:0:3", "epoch")
                early = take()
                ticket = s.launch(s.choose(0), s.plan.target, 0)
                point = Capture(s.plan.target, s.evidence_scope, 1, "one", 0, 0)
                baseline = stream.collect(ticket, items.__getitem__)
                s.settle(ticket, stream.receive(ticket, baseline, point, now=0), 0)
                before = take()
                b.expect("write flush compare zero flush verify")
                if "port" in kind:
                    items["identity"] = reply("identity", PAGES[2][:-1]+b"5")
                if kind == "restart-port":
                    with self.assertRaises(PermissionError):
                        HealthStream(s, take(), "0:0:0:3", "epoch")
                    continue
                stream = HealthStream(s, first, "0:0:0:3", "epoch")
                ticket = s.launch(s.choose(0), s.plan.target, 0)
                sample = stream.collect(ticket, items.__getitem__)
                if kind == "pre-work":
                    sample = before
                elif kind == "pre-baseline":
                    sample = early
                elif kind == "truncated":
                    sample = replace(sample, observations=sample.observations[:-5])
                else:
                    sample = replace(sample, identity=first.identity)
                result = stream.receive(ticket, sample, replace(point, sequence=2), now=0)
                s.settle(ticket, result, 0)
                self.assertIsNone(s.decision().grade)
                self.assertIn(result.result, ("stale", "lost"))

    def test_collection_is_one_shot_across_decoder_instances(self):
        from ..sas_capture import capture, HealthStream
        from ..health_provider import Channel, Frame
        items = fixture()
        first = capture(SELECTED, items.__getitem__)
        b = Bench(SELECTED.target)
        b.admit()
        s = b.session
        stream = HealthStream(s, first, "0:0:0:3", "epoch")
        t = s.launch(s.choose(0), s.plan.target, 0)
        point = Capture(s.plan.target, s.evidence_scope, 1, "one", 0, 0)
        replay = Channel(s, stream.channel.route)
        with self.assertRaises(PermissionError):
            replay.receive(Frame(replay.route, point, t, first.pages), now=0)
        sample = stream.collect(t, items.__getitem__)
        other = HealthStream(s, first, "0:0:0:3", "epoch")
        with self.assertRaises(PermissionError):
            other.collect(t, items.__getitem__)
        self.assertEqual(other.receive(t, replace(sample), point, now=0).result, "stale")
        self.assertEqual(other.receive(t, sample, point, now=0).result, "stale")

    def test_initial_health_and_transport_fields_are_also_verified(self):
        from ..sas_capture import capture
        items = fixture()
        clean = capture(SELECTED, items.__getitem__)
        for change in (dict(observations=clean.observations[:-1]), dict(started=True),
                       dict(identity=replace(clean.identity, revision="FAKE"))):
            with self.subTest(change=next(iter(change))), self.assertRaises((PermissionError, ValueError)):
                replace(clean, **change).inspection()
        for attr, value in (("status",False), ("duration_ms",-1), ("driver_status",65536),
                            ("command",bytearray(items["read-errors"].command))):
            with self.subTest(field=attr), self.assertRaises(ValueError):
                entry = replace(items["read-errors"], **{attr:value})
                capture(SELECTED, dict(items, **{"read-errors":entry}).__getitem__)

    def test_scsi_route_and_identity_drift_revoke_the_entire_inspection(self):
        import ctypes
        from . import test_linux_view as host
        from .test_linux_owner import station
        from ..sas_capture import read_inspection
        from .. import sas_wire

        for change in ("none", "address", "serial", "port", "generic", "device"):
            with self.subTest(change=change), patch.object(host, "DRIVE", SELECTED), \
                    patch.object(host, "TARGET", SELECTED.target), station() as rig:
                acquire, root, first, second, disk, opened, image = rig
                items, history = fixture(), []
                def submit(fd, header):
                    self.assertEqual(fd, lease.disk_fd)
                    command = ctypes.string_at(header.cmdp, header.cmd_len)
                    name = next(n for n, (c, size) in COMMANDS.items() if c == command)
                    history.append(name)
                    value = items[name]
                    if len(history) == 8:
                        device = disk/"device"
                        if change == "address":
                            (device/"bsg"/"0:0:0:3").rename(device/"bsg"/"0:0:0:4")
                        elif change == "generic":
                            (device/"scsi_generic"/"sg0").rename(device/"scsi_generic"/"sg1")
                        elif change == "device":
                            (device/"bsg"/"0:0:0:3"/"dev").write_text("244:4\n")
                    if history.count(name) == 2:
                        if change == name == "serial":
                            value = reply(name, value.payload.replace(b"0001",b"0002"))
                        if change == "port" and name == "identity":
                            value = reply(name, value.payload[:-1]+b"5")
                    ctypes.memmove(header.dxferp, value.payload, len(value.payload))
                    header.resid = value.resid
                    return 0
                with acquire() as lease, patch.object(sas_wire, "_submit", side_effect=submit):
                    if change == "none":
                        self.assertTrue(read_inspection(lease, timeout_ms=100).complete)
                        self.assertEqual(len(history), 14)
                        continue
                    with self.assertRaises(PermissionError):
                        read_inspection(lease, timeout_ms=100)
                    count = len(history)
                    self.assertEqual(count, 14 if change in ("serial","port") else 8)
                    with self.assertRaises(PermissionError):
                        read_inspection(lease, timeout_ms=100)
                    self.assertEqual(len(history), count)

    def test_changed_port_or_failed_counter_has_a_witnessed_ungraded_report(self):
        from contextlib import redirect_stdout
        from io import StringIO
        from . import rehearse, sas_trial
        original = sas_trial._replies
        for case in ("clean", "port", "failed-counter", "short-identity", "mid-port"):
            with self.subTest(case=case):
                batches = []
                def transport(drive, count):
                    batches.append(count)
                    if len(batches) > 4:
                        self.fail("unbounded acquisition after an unresolved fault")
                    read = original(drive, count)
                    requests = []
                    def reply_for(name):
                        requests.append(name)
                        r = read(name)
                        if len(batches) == 3:
                            if name == "identity" and (case == "port" or
                                    (case == "mid-port" and requests.count(name) == 2)):
                                return replace(r, payload=r.payload[:-1]+b"\x03")
                            if case == "short-identity" and name == "inquiry":
                                return replace(r, resid=r.resid+1)
                            if case == "failed-counter" and name == "read-errors":
                                return replace(r, status=2, sense=b"\x70\x00\x03", sb_len_wr=3,
                                               payload=r.payload[:-1]+b"\x01")
                        return r
                    return reply_for
                report = StringIO()
                with patch.object(sas_trial, "_replies", side_effect=transport), redirect_stdout(StringIO()):
                    code = rehearse.exercise("auto", report_to=report)
                text = report.getvalue()
                self.assertIn("Report SHA-256  ", text)
                if case == "clean":
                    self.assertEqual(code, 0)
                    self.assertIn("Result  PASS", text)
                else:
                    self.assertEqual(code, 3)
                    self.assertIn("Result  No grade", text)
                    self.assertNotIn("Result  PASS", text)
                    if case == "failed-counter":
                        self.assertIn("uncertain-health", text)
                    else:
                        self.assertIn("custody", text)
                        self.assertEqual(len(batches), 3)
