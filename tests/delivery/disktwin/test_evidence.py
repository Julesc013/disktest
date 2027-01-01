"""Check what a consumer can trust. All device replies are synthetic."""
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
PROGRAM = Path(os.environ.get("DISKTWIN_TEST_PROGRAM", ROOT/"source/disktwin/disktwin.py")).resolve()
spec = importlib.util.spec_from_file_location("twin", PROGRAM)
dt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dt)


class Evidence(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.log = dict(device="fake", requested="fake", serial="EXAMPLE", model="LAB", wwid="",
                        character=False, errors=[], warnings=[], smart_type=None, probes=[], interrupted=False)

    def put(self, name, data, status="ok", rc=0):
        path = self.root / (name+".out")
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_bytes(data)
        self.log["probes"].append(dict(label=name, status=status, returncode=rc,
                                       stdout=name+".out", argv=["smartctl"]))

    def test_health_controls(self):
        for data, rc, expected in [
            (b'{"smart_status":{"passed":true}}', 0, True),
            (b'{"smart_status":{"passed":false}}', 8, False),
            (b'{"smart_status":{"passed":true}}', 8, None),
            (b'{"smart_status":{"passed":false,"passed":true}}', 0, None),
            (b'{"smartctl":{"exit_status":8},"smart_status":{"passed":true}}', 0, None),
        ]:
            with self.subTest(data=data, rc=rc):
                self.log["probes"].clear()
                self.put("smart/json", data, "nonzero" if rc else "ok", rc)
                self.assertIs(dt.make_fixture(self.root, self.log.copy())["smart_passed"], expected)

    def test_partial_controller(self):
        self.log.update(character=True, device="/dev/nvme4", namespace_ids=["9", "17"])
        blob = bytearray(4096)
        blob[0], blob[128], blob[130] = 8, 8, 12
        self.put("nvme/id-ns-9-raw", blob)
        self.put("nvme/id-ns-17-raw", b"short")
        fixture = dt.make_fixture(self.root, self.log)
        self.assertIsNone(fixture["geometry"])
        self.assertEqual(fixture["namespaces"]["9"]["metadata_bytes"], 8)
        self.assertEqual(fixture["readiness"]["inventory"], "review")

    def test_outcome_uses_original_failures(self):
        self.assertFalse(dt.capture_failed(self.log))
        for field in ("identity", "geometry", "health"):
            self.assertTrue(dt.capture_failed(dict(self.log, coverage={field: "conflict"})))
        self.assertTrue(dt.capture_failed(dict(self.log, interrupted=True)))
        self.assertTrue(dt.capture_failed(dict(self.log, probes=[dict(label="log", status="timeout", stdout="log.out")])))
        self.assertFalse(dt.capture_failed(dict(self.log, probes=[
            dict(label="log", status="timeout", stdout="attempts/1/log.out"), dict(label="log", status="ok", stdout="log.out")])))

    def test_peer_lost_during_timeout_recovery(self):
        first = dict(label="log", argv=["/usr/bin/tool", "/dev/peer"], status="timeout", attempt=1,
                     stdout="attempts/1/log.out", stderr="attempts/1/log.err")
        skipped = dict(label="log", argv=["tool", "/dev/peer"], status="skipped", attempt=0)
        log = dict(self.log, probes=[first], skipped=[skipped])
        dt.validate_attempts(log, [first, skipped])
        self.assertTrue(dt.capture_failed(log))
        self.assertTrue(dt.capture_failed(dict(log, probes=[first, skipped])))
        with self.assertRaises(ValueError):
            dt.validate_attempts(dict(log, skipped=[]), [first])
        skipped["argv"][-1] = "/dev/other"
        with self.assertRaises(ValueError):
            dt.validate_attempts(log, [first, skipped])

    def test_format_bounds(self):
        blob = bytearray(4096)
        blob[0], blob[26], blob[134] = 8, 1, 12
        self.put("nvme/id-ns-1-raw", blob)
        self.assertIsNone(dt.make_fixture(self.root, self.log)["geometry"])

    def test_replay_recomputes_facts(self):
        def collect(node, base, folder, log, run, peers):
            log.update(serial="EXAMPLE", model="LAB", wwid="", character=False)
            run("smart/json", sys.executable, "-IS", "-c",
                'print(\'{"smart_status":{"passed":false},"user_capacity":{"bytes":4096},"logical_block_size":512}\')')
        row = dict(device=str(self.root), requested=str(self.root))
        with patch.object(dt, "identify", return_value=(self.root, self.root, "demo")), \
                patch.object(dt, "check_destination"), patch.object(dt, "collect", collect), \
                contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(dt.capture(self.root, self.root, 5, result=row), 0)
        archive = Path(row["archive"])
        cli = [sys.executable, "-IBS", PROGRAM, "--verify", archive, "--json"]
        cp = subprocess.run(cli, check=True, capture_output=True)
        self.assertEqual(json.loads(cp.stdout)["archives"][0]["readiness"]["overall_smart"], "failed")
        plain = subprocess.check_output(["zstd", "-qdc", archive])
        with tarfile.open(fileobj=io.BytesIO(plain)) as tar:
            for item in tar:
                if item.isfile():
                    dest = self.root / item.name
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(tar.extractfile(item).read())
        root = self.root / row["capture_id"]
        original = (root/"manifest.json").read_bytes()
        manifest = json.loads(original)
        manifest["code"] = 1  # the complete, negative report is a successful capture
        (root/"manifest.json").write_text(json.dumps(manifest))
        with tarfile.open(self.root/"status.tar", "w") as tar:
            tar.add(root, root.name)
        with self.assertRaisesRegex(ValueError, "Invalid capture outcome"):
            dt.validate(self.root/"status.tar")
        (root/"manifest.json").write_bytes(original)
        for name in ("manifest.json", "fixture.json"):
            doc = json.loads((root/name).read_bytes())
            doc["smart_passed"] = True
            doc["readiness"]["overall_smart"] = "passed"
            (root/name).write_text(json.dumps(doc))
        manifest = json.loads((root/"manifest.json").read_bytes())
        manifest["files"]["fixture.json"] = dt.digest(root/"fixture.json")
        (root/"manifest.json").write_text(json.dumps(manifest))
        with tarfile.open(self.root/"changed.tar", "w") as tar:
            tar.add(root, root.name)
        with self.assertRaises(ValueError):
            dt.validate(self.root/"changed.tar")

    def test_page_ledger_and_recovery(self):
        data = {"scsi/vpd-00.out": bytes.fromhex("00000004008083dc"),
                "scsi/vpd-80.out": bytes.fromhex("0080000141"),
                "scsi/vpd-83.out": bytes.fromhex("00830004"),
                "scsi/log-00-00.out": bytes.fromhex("00000003000d0f"),
                "scsi/log-0d-00.out": bytes.fromhex("0d000000")}
        rows = [dict(stdout=k, status="ok") for k in data]
        result = dt.page_coverage(data.get, rows)
        self.assertEqual(result["vpd"], dict(valid=1, expected=2, gaps={"83":"malformed"}))
        self.assertEqual(result["log"]["expected"], 1)
        self.assertFalse(dt.page_coverage({}.get, []))
        for status, remaining, count in (("ok", True, 2), ("ok", False, 1), ("nonzero", True, 1)):
            calls = []
            def run(label, *args, alternate=False):
                calls.append((label, alternate))
                dest = self.root / "reply"
                dest.write_bytes(b"")
                return dest
            run.status = lambda _: status
            run.can_alternate = lambda _: remaining
            dt.read_page(run, "vpd", "demo", 0x83, None, self.log)
            self.assertEqual(len(calls), count)
            if remaining and status == "ok":
                self.assertEqual(calls[-1], ("vpd-hex", True))

    def test_transport_controls(self):
        node = self.root/"sdz"
        node.touch()
        base = self.root/"usb2"/"block"/"sdz"
        (base/"device").mkdir(parents=True)
        (base/"device/type").write_text("0")
        for modes, actual in [(["sat,12"], "sat,12"), (["sat"], "sat"),
                              (["sat", "scsi"], None), (["unknown"], None)]:
            calls = {}
            def run(label, *args):
                calls[label] = args
                dest = self.root / "reply"
                dest.write_text("\n".join(f"Device of type '{m}' [ATA] opened" for m in modes)
                                if label == "smart/detect" else "")
                return dest
            with patch.object(dt, "linux", return_value=(node, None, {})):
                dt.collect(node, base, self.root, dict(self.log, linux_only=False, exclusions=[]), run, {})
            if actual:
                self.assertEqual(calls["smart/basic-json"], ("smartctl","-a","-j","-d",actual,node))
            else:
                self.assertEqual(set(calls), {"smart/detect", "scsi/inquiry-raw"})
        (base/"partition").touch()
        calls.clear()
        with patch.object(dt, "linux", return_value=(None, None, {})):
            dt.collect(node, base, self.root, dict(self.log, linux_only=False, exclusions=[]), run, {})
        self.assertFalse(calls)


class BatchControls(unittest.TestCase):
    def setUp(self):
        from types import SimpleNamespace
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.args = SimpleNamespace(output=self.root/"out", smart_type=None, station=False, timeout=10,
                                    linux_only=True, diagnostics=False, gap=0)
        self.devices = [self.root/("d"+str(n)) for n in range(16)]

    def batch(self, busy=False):
        def fake(node, base, folder, log, run, peers):
            log.update(serial=node.name, model="LAB", wwid="", character=False)
            run("stub", sys.executable, "-IS", "-c", "print('reply')")
            run("absent", "disktwin-unavailable-helper")

        def reserve(stack, name):
            if busy and name == "route-d0":
                raise ValueError("busy")

        class Closed(io.StringIO):
            def write(self, value):
                raise BrokenPipeError()

        with patch.object(dt, "identify", side_effect=lambda p: (p, p, p.name)), \
                patch.object(dt, "controller", side_effect=lambda p: p.name), \
                patch.object(dt, "collect", fake), patch.object(dt, "claim", reserve), \
                patch.object(dt, "check_destination"), patch.object(dt, "SYS", self.root), \
                patch.object(dt, "DEV", self.root), contextlib.redirect_stdout(Closed()), \
                contextlib.redirect_stderr(Closed()):
            targets = [(p, None) for p in self.devices + self.devices[-1:]]
            self.assertEqual(dt.run_batch(self.args, targets, dt.Schedule(gap=0)), int(busy))
        index, = self.args.output.glob("DiskTwin-*.json")
        return index

    def test_closed_outputs_and_bad_alias(self):
        index = self.batch()
        command = [sys.executable, "-IBS", PROGRAM, "--verify", index, "--json"]
        valid = json.loads(subprocess.check_output(command, stderr=subprocess.PIPE))
        self.assertEqual(len(valid["archives"]), 16)
        self.assertEqual(valid["aliases"][0]["integrity"], "alias")
        data = json.loads(index.read_bytes())
        rows = data["targets"]
        rows[-1]["alias_of"] = "not-selected"
        rows.insert(0, None)
        rows.insert(0, rows.pop())
        index.write_text(json.dumps(data))
        child = subprocess.run(command, capture_output=True)
        self.assertEqual(child.returncode, 1)
        self.assertEqual(sum(a["integrity"]=="verified" for a in json.loads(child.stdout)["archives"]), 16)

    def test_busy_route(self):
        self.devices = self.devices[:3]
        rows = json.loads(self.batch(busy=True).read_bytes())["targets"]
        self.assertEqual([r["integrity"] for r in rows], ["unsealed", "verified", "verified", "alias"])

    def test_visible_but_unsynced(self):
        source = self.root/"candidate"
        target = self.root/"out"
        source.write_bytes(b"file")
        with patch.object(os, "fsync", side_effect=[None, OSError("disk")]):
            with self.assertRaises(dt.DurabilityError):
                dt.publish(source, target)
        self.assertEqual(target.read_bytes(), b"file")


class DisplayControls(unittest.TestCase):
    def test_width_and_group_counts(self):
        ui = dt.Display()
        schedule = dt.Schedule()
        schedule.started = 1000.0  # deterministic, including exact second boundaries
        ui.schedule, ui.total, ui.done = schedule, 16, 5
        for width in (1, 15, 39, 79, 119, 201):
            line = ui.footer(width, schedule.started+66)
            self.assertLessEqual(len(line), width)
            if width >= 39:
                self.assertIn("Batch 5/16", line)
                self.assertIn("01:06", line)
        ui.total, ui.done = 1, 0
        schedule.progress("demo", "VPD", 7, 12)
        self.assertIn("VPD 7/12", ui.footer(80, schedule.started))
        lane = schedule.lane("path")
        schedule.active[lane] = ("test", schedule.started)
        self.assertIn("test 27s", ui.footer(80, schedule.started+27))

    def test_actual_terminal(self):
        import fcntl
        import pty
        import struct
        import termios
        for plain, env, colour, live in [(False, "", True, True), (False, "1", False, True),
                                         (True, "", False, False)]:
            master, slave = pty.openpty()
            with os.fdopen(master, "rb", buffering=0) as reader, os.fdopen(slave, "w") as writer:
                with patch.dict(os.environ, TERM="xterm", NO_COLOR=env), contextlib.redirect_stderr(writer):
                    try:
                        dt.DISPLAY.start(dt.Schedule(), 16, plain)
                        for width in (40, 80, 120):
                            fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 24, width, 0, 0))
                            dt.event("demo", "OK", "reply\x1b[9J")
                    finally:
                        dt.DISPLAY.finish()
                msg = reader.read(4096)
                self.assertEqual(msg.count(b"reply"), 3)
                self.assertNotIn(b"\x1b[9J", msg)
                self.assertEqual(b"\x1b[32m" in msg, colour)
                self.assertEqual(b"Batch 0/16" in msg, live)
                self.assertEqual(b"\x1b[2K" in msg, live)
