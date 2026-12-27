"""A01/A02/A04/A08/A12/A17/A28. Scoped SAS commands before and after each reading."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import patch

from .test_sas_wire import PAGES, SELECTED
from .test_sas_disk import pages
from .bench import Bench
from disktest.assessment import Capture
from disktest.sas_wire import COMMANDS
from disktest.simulation.direct_fixture import reply, fixture


class Acquisition(TestCase):
    def test_full_inquiry_padding_preserves_captured_bytes_and_residual_checks(self):
        from disktest.sas_capture import capture
        items = fixture()
        for key in ("serial","identity","characteristics"):
            full = items[key].payload.ljust(items[key].requested,b"\0")
            items[key] = reply(key,full)
        for changes in (dict(resid=1),dict(status=2),dict(host_status=1)):
            altered = dict(items,serial=replace(items["serial"],**changes))
            with self.assertRaises(ValueError):
                capture(SELECTED,altered.__getitem__)
        result = capture(SELECTED,items.__getitem__)
        result.validate()
        self.assertTrue(result.complete)
        for key in ("serial","identity","characteristics"):
            self.assertEqual(result.observations.count(items[key]),2)
        self.assertEqual(result.identity, capture(SELECTED,fixture().__getitem__).identity)

    def test_independent_attachment_cross_check_encloses_the_health_commands(self):
        from disktest.sas_capture import capture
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
        from disktest.sas_capture import capture, HealthStream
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
        from disktest.sas_capture import capture, HealthStream
        first = capture(SELECTED, fixture().__getitem__)
        b = Bench(SELECTED.target)
        b.admit()
        for address in ("0:0:0:4","0:0:0","1:2:3:-1","1:2:3:03"):
            with self.assertRaises((ValueError,PermissionError)):
                HealthStream(b.session, first, address, "epoch")

    def test_cli_both_models_must_use_the_same_capture_and_status_path(self):
        from disktest.simulation import rehearse
        from disktest import sas_capture
        from contextlib import redirect_stdout
        from io import StringIO
        for fixture_name in ("hdd","hpe-ssd"):
            with patch.object(sas_capture,"capture",wraps=sas_capture.capture) as seen, redirect_stdout(StringIO()):
                self.assertEqual(rehearse.exercise("auto",fixture=fixture_name),0)
                self.assertGreaterEqual(seen.call_count, 3)

    def test_an_earlier_observation_cannot_be_relabelled_as_post_work(self):
        from disktest.sas_capture import capture, HealthStream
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
        from disktest.sas_capture import capture, HealthStream
        from disktest.health_provider import Channel, Frame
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
        from disktest.sas_capture import capture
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
        from disktest.simulation import host_fixture as host
        from .test_linux_owner import station
        from disktest.sas_capture import read_inspection
        from disktest import sas_wire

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
        from disktest.simulation import rehearse, sas_trial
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

    def test_damaged_first_page_and_read_growth_cannot_be_retried_into_a_pass(self):
        from contextlib import redirect_stdout
        from io import StringIO
        from pathlib import Path
        from subprocess import run
        from tempfile import TemporaryDirectory
        from disktest.simulation import rehearse, sas_trial
        from .test_retained_report import CLI
        factory = sas_trial._replies
        for fixture_name,mode in (("hdd","verify"),("hpe-ssd","read")):
            for at in (2,3):
                for changed in (False,True):
                    with self.subTest(fixture=fixture_name,at=at,changed=changed), TemporaryDirectory() as root:
                        measurements, injected = [], []
                        def transport(drive,count):
                            get = factory(drive,count)
                            def read(name):
                                r = get(name)
                                # Firmware activity may use the same transport
                                # between observations without reading counters.
                                if name == "non-medium":
                                    measurements.append(count)
                                    self.assertLess(len(measurements), 9)
                                if len(measurements)==at:
                                    if name=="non-medium":
                                        injected.append(name)
                                        return replace(r,payload=b"\0"+r.payload[1:])
                                    if changed and name=="read-errors":
                                        injected.append(name)
                                        return replace(r,payload=r.payload[:-1]+b"\x01")
                                return r
                            return read
                        report,folder = StringIO(),Path(root,"evidence")
                        with patch.object(sas_trial,"_replies",side_effect=transport), redirect_stdout(StringIO()), \
                                patch("disktest.execution.monotonic",side_effect=range(2000)):
                            code = rehearse.exercise(mode,fixture=fixture_name,report_to=report,
                                                     keep=folder,keep_native=True)
                        body = report.getvalue().encode()
                        self.assertEqual(injected, ["non-medium"] + (["read-errors"] if changed else []))
                        self.assertEqual(code,3 if changed else 0)
                        self.assertEqual(b"Result  PASS" in body,not changed)
                        self.assertNotIn(b"Result  FAIL",body)
                        self.assertEqual(b"native-warning" in body,changed)
                        if changed and at==2:
                            self.assertNotIn(b"Intent  #",body)
                        option = "--verify-incomplete" if changed else "--verify-report"
                        result = run(CLI+[option,str(folder)],input=body,capture_output=True,cwd=root,timeout=15)
                        self.assertEqual(result.returncode,0,result.stderr)

    def test_intake_counter_changes_cannot_cancel_in_the_aggregate(self):
        from contextlib import redirect_stdout
        from io import StringIO
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from disktest.simulation import rehearse, sas_trial
        from .test_retained_report import CLI, replay
        from subprocess import run
        factory = sas_trial._replies
        for fixture_name, method in (("hdd","verify"), ("hpe-ssd","read")):
            for case in ("stable", "switch", "reset", "width"):
                with self.subTest(fixture=fixture_name, case=case), TemporaryDirectory() as root:
                    batches = []
                    def transport(drive, count):
                        batches.append(count)
                        if len(batches) > 8:
                            self.fail("repeated fixed observations after an intake conflict")
                        get = factory(drive, count)
                        def read(name):
                            r = get(name)
                            if name not in ("write-errors", "read-errors"):
                                return r
                            initial = len(batches) == 1
                            moved = case in ("switch", "reset") and not initial
                            n = int((name == "write-errors" and not moved) or
                                    (name == "read-errors" and moved and case == "switch"))
                            width = 2 if case == "width" and not initial else 4
                            return reply(name, pages((n,n,n), width=width)[1 if name=="write-errors" else 2])
                        return read
                    report, screen, directory = StringIO(), StringIO(), Path(root,"record")
                    with patch.object(sas_trial,"_replies",side_effect=transport), redirect_stdout(screen):
                        code = rehearse.exercise(method, fixture=fixture_name, report_to=report,
                                                  keep=directory, keep_native=True)
                    data = report.getvalue().encode()
                    if case == "stable":
                        self.assertEqual(code, 0)
                        self.assertIn(b"Result  PASS",data)
                        self.assertEqual(replay(root, directory, data).returncode,0)
                    else:
                        self.assertEqual(code, 3)
                        self.assertNotIn(b"Intent  #",data)
                        self.assertIn(b"native-warning",data)
                        self.assertIn(b"Result  No grade",data)
                        self.assertEqual(len(batches),2)
                        result = run(CLI+["--verify-incomplete",str(directory)],input=data,
                                     capture_output=True,cwd=root,timeout=10)
                        self.assertEqual(result.returncode,0,result.stderr)
                    self.assertIn("Initial health  media errors 1",screen.getvalue())

    def test_prior_diagnostic_must_belong_to_the_bound_current_stream(self):
        from disktest.sas_capture import capture, HealthStream
        from disktest.sas_activity import DiagnosticRun
        from .test_sas_activity import observation, page, ACTIVE, DONE
        from .bench import ORDER
        drive = replace(SELECTED, target=replace(SELECTED.target, extended_self_test_supported=True))
        items = fixture()
        b = Bench(drive.target)
        b.admit(replace(ORDER, extended_self_test=True))
        s = b.session
        stream = HealthStream(s, capture(drive,items.__getitem__), "0:0:0:3", "epoch")
        t = s.launch(s.choose(0), s.plan.target, 0)
        point = Capture(s.plan.target, s.evidence_scope, 1, "one", 0, 0)
        s.settle(t, stream.receive(t, stream.collect(t,items.__getitem__), point, now=0),0)
        b.expect("write flush compare zero flush")
        t = s.launch(s.choose(1), s.plan.target, 1)
        with self.assertRaises(PermissionError):
            DiagnosticRun(s,t,observation(s,2,page(),at=1),lun=3,accepted=True)

        def poll(data, index, quiet, status=0):
            items["diagnostics"] = replace(reply("diagnostics", data), status=status)
            return stream.diagnostic(t,items.__getitem__,replace(point,sequence=index,started=1,ended=1),
                                     quiescent=quiet)[0]

        prior = poll(page(),2,True)
        with self.assertRaises(PermissionError):
            DiagnosticRun(s,t,replace(prior),lun=3,accepted=True)
        run = DiagnosticRun(s,t,poll(page(),3,True),lun=3,accepted=True)
        self.assertEqual(run.poll(poll(page(ACTIVE),4,False),now=1).result,"active")
        self.assertEqual(run.poll(poll(page(DONE),5,True,status=2),now=1).result,"unknown")
        self.assertEqual(run.poll(observation(s,6,page(DONE),at=1),now=1).result,"unknown")
        self.assertIsNone(run.poll(poll(page(DONE),7,False),now=1).self_test)
        self.assertIsNotNone(run.poll(poll(page(DONE),8,True),now=1).self_test)
