"""A04/A17/A28. Actual SAS bytes are private and checked with the independent report."""
from pathlib import Path
import json
import os
from stat import S_IMODE
from subprocess import run
from tempfile import TemporaryDirectory
from unittest import TestCase

from .test_retained_report import CLI, replay


class NativeBodies(TestCase):
    def test_each_native_line_requires_integer_schema_and_ticket(self):
        from disktest.evidence import replay as history
        from disktest.sas_record import verify_record
        from disktest.simulation.direct_fixture import trial
        from .test_direct_order import prepare, step

        with trial() as (order, _, root, *_), TemporaryDirectory() as folder:
            ui = prepare(order)
            s = order.start(ui, ui.preview)
            self.assertEqual(step(order, s), "baseline")
            records = history(root, s.journal_witness).synced
            first, second = (root/"sas.jsonl").read_bytes().splitlines(keepends=True)
            path = Path(folder)/"sas.jsonl"
            path.touch(mode=0o600)

            def pair():
                # Check the typed fields separately from whole-stream identity.
                with verify_record(folder) as bodies:
                    for row in records:
                        bodies[0](row)

            path.write_bytes(first + second)
            pair()
            for index, field, value in ((0, "ticket", False), (1, "ticket", True),
                                        (1, "ticket", 1.0), (1, "schema", 3.0)):
                with self.subTest(index=index, field=field, value=value):
                    lines = [first, second]
                    item = json.loads(lines[index])
                    self.assertEqual(item[field], value)
                    item[field] = value
                    lines[index] = json.dumps(item, separators=(",", ":"), sort_keys=True).encode() + b"\n"
                    path.write_bytes(b"".join(lines))
                    with self.assertRaises(ValueError):
                        pair()

    def test_raw_pages_match_the_order_and_do_not_enter_the_terminal(self):
        with TemporaryDirectory() as tmp:
            for fixture, workload, count in (("hdd", "verify", 14), ("hpe-ssd", "read", 15)):
                folder = Path(tmp, fixture)
                result = run(CLI+["--fixture", fixture, "--scripted", workload, "--report",
                                  "--keep-evidence", str(folder), "--keep-native"],
                             input=b"", cwd=tmp, capture_output=True, timeout=15)
                self.assertEqual(result.returncode, 0, result.stderr)
                path = folder/"sas.jsonl"
                self.assertEqual(S_IMODE(path.stat().st_mode), 0o600)
                body = path.read_bytes()
                records = [json.loads(line) for line in body.splitlines()]
                self.assertEqual(records[0]["method"], "intake")
                self.assertEqual(records[1]["method"], "baseline")
                self.assertEqual(records[-1]["method"], "post")
                self.assertEqual(len({r["session"] for r in records}), 1)
                self.assertEqual(len({r["ticket"] for r in records}), len(records))
                for r in records:
                    self.assertEqual(len(r["replies"]), 11 if r["method"] == "activity" else count)
                    commands = [reply[0] for reply in r["replies"]]
                    self.assertEqual(commands[0], "12000000ff00")
                    self.assertEqual(commands[:5], commands[-5:])
                    self.assertEqual(bytes.fromhex(r["replies"][1][1])[4:], b"EXAMPLE")
                self.assertIn(b"Native SAS SHA-256  ", result.stdout)
                self.assertNotIn(b"12000000ff00", result.stdout)
                self.assertEqual(replay(tmp, folder, result.stdout).returncode, 0)
                for corrupt in (body[:-1], body+b"\n", body.replace(b"12000000ff00",b"12000000ff01",1)):
                    path.write_bytes(corrupt)
                    self.assertNotEqual(replay(tmp, folder, result.stdout).returncode, 0)
                path.unlink()
                self.assertNotEqual(replay(tmp, folder, result.stdout).returncode, 0)
                spare = folder/"extra"
                spare.write_bytes(body)
                spare.chmod(0o600)
                path.symlink_to(spare)
                self.assertNotEqual(replay(tmp, folder, result.stdout).returncode, 0)
                path.unlink()
                os.link(spare, path)
                self.assertNotEqual(replay(tmp, folder, result.stdout).returncode, 0)

    def test_collection_needs_a_private_destination_and_never_overwrites(self):
        with TemporaryDirectory() as tmp:
            keep = Path(tmp, "old")
            keep.mkdir(mode=0o700)
            existing = keep/"sas.jsonl"
            existing.write_bytes(b"earlier")
            for args in ([], ["--report"], ["--report", "--keep-evidence", str(keep)]):
                out = run(CLI+["--keep-native", "--scripted", "read"]+args, input=b"",
                          cwd=tmp, capture_output=True, timeout=10)
                self.assertNotEqual(out.returncode, 0)
                self.assertNotIn(b"Result  PASS", out.stdout)
                self.assertEqual(existing.read_bytes(), b"earlier")

    def test_lost_drive_is_verifiable_as_incomplete_only(self):
        from contextlib import redirect_stdout
        from dataclasses import replace
        from io import StringIO
        from unittest.mock import patch
        from disktest.simulation import rehearse, sas_trial
        factory = sas_trial._replies
        batches = []
        def transport(drive, count):
            batches.append(count)
            reader = factory(drive, count)
            def get(name):
                value = reader(name)
                if len(batches) == 3 and name == "identity":
                    return replace(value, payload=value.payload[:-1]+b"\x03")
                return value
            return get
        with TemporaryDirectory() as root:
            folder = Path(root, "record")
            report = StringIO()
            with patch.object(sas_trial, "_replies", side_effect=transport), redirect_stdout(StringIO()):
                code = rehearse.exercise("verify", report_to=report, keep=folder, keep_native=True)
            self.assertEqual(code, 3)
            body = report.getvalue().encode()
            self.assertIn(b"Result  No grade", body)
            self.assertNotEqual(replay(root, folder, body).returncode, 0)
            read = CLI+["--verify-incomplete", str(folder)]
            verified = run(read, cwd=root, input=body, capture_output=True, timeout=10)
            self.assertEqual(verified.returncode, 0, verified.stderr)
            self.assertIn(b"incomplete", verified.stdout)
            self.assertNotIn(b"closed", verified.stdout)
            for args, data in ((["--scripted","read"],body), ([],body+b"x")):
                self.assertNotEqual(run(read+args, cwd=root, input=data, capture_output=True, timeout=10).returncode, 0)
            (folder/"sas.jsonl").unlink()
            self.assertNotEqual(run(read, cwd=root, input=body, capture_output=True, timeout=10).returncode, 0)

    def test_short_writes_full_media_or_renamed_record_stop_before_the_next_ticket(self):
        from contextlib import redirect_stdout
        from io import StringIO
        from unittest.mock import patch
        from disktest.simulation import rehearse, sas_trial
        from disktest import sas_record
        original = sas_record.Recorder.record
        for case in ("short", "full", "cap", "rename"):
            with self.subTest(case=case), TemporaryDirectory() as root:
                folder = Path(root, "record")
                def damaged(recorder, ticket, *args):
                    if ticket is None:
                        return original(recorder, ticket, *args)
                    if case == "rename":
                        (folder/"sas.jsonl").rename(folder/"missing")
                        return original(recorder, ticket, *args)
                    if case == "cap":
                        with patch.object(sas_record, "_LIMIT", recorder.size+1):
                            return original(recorder, ticket, *args)
                    fault = {"return_value":1} if case == "short" else {"side_effect":OSError(28, "full")}
                    with patch("os.write", **fault):
                        return original(recorder, ticket, *args)
                output = StringIO()
                with patch.object(sas_record.Recorder, "record", damaged), redirect_stdout(StringIO()), \
                        patch.object(rehearse, "supervised_write", side_effect=AssertionError("unexpected write")), \
                        self.assertRaises((OSError,ValueError)):
                    rehearse.exercise("auto", report_to=output, keep=folder, keep_native=True)
                self.assertNotIn("Result  PASS", output.getvalue())

    def test_activity_and_both_diagnostic_histories_follow_the_same_attachment(self):
        with TemporaryDirectory() as tmp:
            for fixture, workload in (("hdd","smart"), ("hpe-ssd","read")):
                directory = Path(tmp,fixture)
                trial = run(CLI+["--fixture",fixture,"--scripted",workload,"--short-test","--report",
                                 "--keep-evidence",str(directory),"--keep-native"],
                            cwd=tmp,input=b"",capture_output=True,timeout=20)
                self.assertEqual(trial.returncode,0,trial.stderr)
                entries = [json.loads(row) for row in (directory/"sas.jsonl").read_bytes().splitlines()]
                logs = [r for r in entries if r["method"] in ("activity","short-self-test","extended-self-test")]
                methods = [r["method"] for r in logs]
                self.assertEqual(methods.count("short-self-test"),3)
                if fixture == "hdd":
                    self.assertEqual(methods.count("extended-self-test"),3)
                else:
                    self.assertIn("activity",methods)
                pages = []
                for log in logs:
                    data = log["replies"]
                    self.assertEqual(len(data),11)
                    self.assertEqual(data[:5],data[-5:])
                    self.assertEqual(data[5][0],"4d005000000000100000")
                    pages.append(bytes.fromhex(data[5][1]))
                self.assertEqual([p[8] for p in pages[:3]],[0,0x2f,0x20])
                self.assertEqual(pages[3],pages[2])
                if fixture == "hdd":
                    self.assertEqual([p[8] for p in pages[3:]],[0x20,0x4f,0x40])
                    self.assertEqual(pages[5][28],0x20)
                self.assertEqual(replay(tmp,directory,trial.stdout).returncode,0)

    def test_quiet_page_alone_never_ends_history_or_suppresses_export(self):
        from contextlib import redirect_stdout
        from dataclasses import replace
        from io import StringIO
        from unittest.mock import patch
        from disktest.simulation import rehearse
        from disktest.sas_capture import HealthStream
        observe = HealthStream.diagnostic
        cases = ("malformed", "active", "empty", "port", "activity-port", "late-port", "opening-port",
                 "preexisting-activity", "preexisting-unknown")
        for case in cases:
            with self.subTest(case=case), TemporaryDirectory() as tmp:
                directory = Path(tmp,"record")
                logs = Path(tmp,"logs")
                logs.mkdir(mode=0o700)
                seen = []
                def injected(owner, t, fetch, point, *, quiescent):
                    seen.append(t.action.method)
                    if len(seen) > 6:
                        self.fail("unexpected diagnostic polling")
                    target = 1 if case in ("activity-port","opening-port") or case.startswith("preexisting") else 3
                    def read(name):
                        r = fetch(name)
                        calls.append(name)
                        if len(seen) != target:
                            return r
                        if name == "identity" and "port" in case and (
                                case != "late-port" or calls.count(name)==2):
                            return replace(r,payload=r.payload[:-1]+b"\x05")
                        if name == "diagnostics":
                            body = r.payload
                            if case == "empty":
                                return replace(r,payload=body[:4]+bytes(400))
                            if case == "preexisting-unknown":
                                return replace(r, status=2)
                            if case == "preexisting-activity":
                                from .test_sas_activity import ACTIVE, page
                                return replace(r, payload=page(ACTIVE))
                            if case == "malformed":
                                return replace(r,payload=body[:3]+b"\x88"+body[4:])
                            if case == "active":
                                return replace(r,payload=body[:8]+b"\x4f"+bytes(3)+body[12:])
                        return r
                    calls = []
                    return observe(owner,t,read,point,quiescent=quiescent)
                report = StringIO()
                with patch.object(HealthStream,"diagnostic",injected), redirect_stdout(StringIO()), \
                        patch("disktest.execution.monotonic",side_effect=range(1000)):
                    ssd = case == "activity-port"
                    code = rehearse.exercise("read" if ssd else "smart",fixture="hpe-ssd" if ssd else "hdd",
                                              keep=directory, keep_native=True, report_to=report,
                                              record="verbose", log_directory=logs)
                operator = next(logs.iterdir()).read_bytes()
                data = report.getvalue().encode()
                phases = [json.loads(r)["phase"] for r in (directory/"sas.jsonl").read_bytes().splitlines()
                          if json.loads(r).get("phase")]
                # The old trial allowed a later clean reading to replace
                # an empty page after activity. That lost history cannot
                # prove whose result it was, even with current idle proof.
                if "port" in case or case.startswith("preexisting") or case == "empty":
                    self.assertEqual(code,3)
                    if case.startswith("preexisting"):
                        self.assertEqual(len(seen), 1)
                    self.assertNotIn(b"Result                PASS",operator)
                    self.assertIn(b"Result  No grade",data)
                    self.assertEqual(phases[-1],"lost")
                    if case == "opening-port" or case.startswith("preexisting"):
                        self.assertIn(b"custody", data)
                        self.assertIn(b" absent  None", data)
                        self.assertNotIn(b"Outstanding effect", data)
                    else:
                        self.assertIn(b"custody" if ssd else b"Outstanding effect",data)
                    checked = run(CLI+["--verify-incomplete",str(directory)],input=data,cwd=tmp,
                                  capture_output=True,timeout=10)
                    self.assertEqual(checked.returncode,0,checked.stderr)
                    self.assertNotEqual(replay(tmp,directory,data).returncode,0)
                else:
                    self.assertEqual(code,0)
                    self.assertIn(b"Result                PASS",operator)
                    self.assertIn(b"Result  PASS",data)
                    self.assertEqual(phases,["before","active","active" if case=="active" else "pending","terminal"])
                    self.assertEqual(replay(tmp,directory,data).returncode,0)
