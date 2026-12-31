"""Standalone DiskTwin regressions. Run python3 -IB tests/disktwin.py. No real drives."""
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

SOURCE = Path(os.environ.get("DISKTWIN_TEST_PROGRAM", Path(__file__).resolve().parents[1] / "source/disktwin/disktwin.py")).resolve()
spec = importlib.util.spec_from_file_location("collector", SOURCE)
dt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dt)


def put(path, data):
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_bytes(data if isinstance(data, (bytes, bytearray)) else data.encode())
    return path


def metadata():
    return dict(device="fake", requested="fake", serial="EXPECTED", model="FAKE", wwid="",
                character=False, errors=[], warnings=[], smart_type=None, probes=[], interrupted=False)


class Controls(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def fixture(self, log):
        dt.make_fixture(self.root, log)
        return json.loads((self.root / "fixture.json").read_bytes())

    def test_01_partial_smart(self):
        put(self.root / "smart/json.out", json.dumps(dict(serial_number="OTHER",
            user_capacity=dict(bytes=512), logical_block_size=512)))
        log = metadata()
        log["probes"] = [dict(status="timeout", stdout="smart/json.out")]
        result = self.fixture(log)
        self.assertEqual(result["serial"], "EXPECTED")
        self.assertIsNone(result["geometry"])

    def test_02_geometry_disagreement(self):
        log = metadata()
        put(self.root / "scsi/capacity-16.out", struct.pack(">QI", 100, 520) + bytes(20))
        log["probes"] = [dict(status="ok", stdout="scsi/capacity-16.out")]
        self.assertEqual(self.fixture(log)["geometry"]["size_bytes"], 52520)
        put(self.root / "linux/sysfs/disk/size", "8192")
        put(self.root / "linux/sysfs/queue/logical_block_size", "512")
        result = self.fixture(log)
        self.assertEqual(len(result["observations"]), 2)
        self.assertIsNone(result["geometry"])

    def test_03_directory(self):
        page = b"\0\0\0\1\x02"
        for data in (page, page + b"\xff", page[:-1], b""):
            p = put(self.root / "page", data)
            self.assertEqual(dt.directory_bytes(p, 0, logs=True), b"\2" if data == page else b"")

    def test_04_phantom_streams(self):
        folder = self.root / "data"
        f = put(folder / "marker", "value")
        probe = dict(status="ok", stdout="gone.out", stderr="gone.err", stdout_bytes=None, stderr_bytes=None)
        manifest = dict(disktwin="0.2.0", interrupted=False, files={"marker": dt.digest(f)}, probes=[probe])
        put(folder / "manifest.json", json.dumps(manifest))
        with tarfile.open(self.root / "file.tar", "w") as tar:
            tar.add(folder, "lab")
        subprocess.run(["zstd", "-q", str(self.root / "file.tar")], check=True)
        with self.assertRaises(ValueError):
            dt.verify(self.root / "file.tar.zst")

    def test_05_bad_frame_contents(self):
        d = self.root / "stage"
        f = put(d / "out", "original")
        g = put(d / "err", "")
        probe = dict(status="ok", stdout="out", stderr="err", stdout_bytes=8, stderr_bytes=0)
        put(d / "manifest.json", json.dumps(dict(disktwin="0.2.0", interrupted=False,
            probes=[probe], files={"out": dt.digest(f), "err": dt.digest(g)})))
        tool = put(self.root / "bin/zstd", '#!/bin/sh\nif [ "$1" = "-qt" ]; then exec /usr/bin/zstd "$@"; fi\n'
                                         '/bin/cat >/dev/null\nprintf wrong | /usr/bin/zstd -qc\n')
        tool.chmod(0o700)
        with patch.dict(os.environ, PATH=str(tool.parent)):
            with self.assertRaises((OSError, ValueError, tarfile.TarError, EOFError)):
                dt.archive(d)
        self.assertEqual(f.read_text(), "original")
        self.assertFalse((self.root / "stage.tar.zst").exists())

    def test_06_timeout_code_is_tool_specific(self):
        for tool, expected in (("sg_logs", "timeout"), ("smartctl", "nonzero")):
            put(self.root / tool, "#!/bin/sh\nexit 33\n").chmod(0o700)
            r = dict(argv=[tool, "--version"], stdout=tool + ".out", stderr=tool + ".err")
            with patch.dict(os.environ, PATH=str(self.root)):
                dt.execute(self.root, r, 1)
            self.assertEqual((r["returncode"], r["status"]), (33, expected))

    def test_07_namespace_conflict(self):
        put(self.root / "nsid", "9")
        for nsid in (9, 14):
            labels = []
            def run(label, *cmd):
                labels.append(label)
                return put(self.root / label, {"nvme/id-ctrl": '{"oacs":0,"ver":65536,"lpa":0}',
                    "nvme/get-ns-id": f"nvme1n1: namespace-id:{nsid}"}.get(label, "{}"))
            run.status = lambda k: "ok"
            log = dict(diagnostics=False, warnings=[])
            dt.nvme(Path("nvme1n1"), self.root, run, {}, log)
            self.assertEqual(any(x.startswith("nvme/id-ns") for x in labels), nsid == 9)
            if nsid != 9:
                self.assertTrue(log["warnings"])

    def test_08_generic_generation(self):
        root = self.root / "sys"
        dev = self.root / "dev"
        disk = root / "devices/test/block/sdz"
        generic = root / "devices/test/scsi_generic/sg9"
        generic.mkdir(parents=True)
        (generic / "device").symlink_to(root / "devices/test")
        (root / "dev/char").mkdir(parents=True)
        (root / "dev/char/21:9").symlink_to(generic)
        node = put(dev / "sg9", "fake")
        put(disk / "diskseq", "1")
        real_stat = Path.stat
        def synthetic(path, *args, **kw):
            r = real_stat(path, *args, **kw)
            if path == node:
                return SimpleNamespace(st_ino=r.st_ino, st_rdev=os.makedev(21, 9), st_mode=0o020600)
            return r
        with patch.object(dt, "SYS", root), patch.object(dt, "DEV", dev), patch.object(Path, "stat", synthetic):
            a = dt.identify(node)
            self.assertEqual(a, dt.identify(node))
            put(disk / "diskseq", "2")
            self.assertNotEqual(a, dt.identify(node))

    def test_09_invalid_telemetry(self):
        labels = []
        def run(label, *cmd):
            labels.append(label)
            data = bytearray(512)
            if label.endswith("header"):
                data[0] = 7
                struct.pack_into("<I", data, 16, 0xffffffff)
            return put(self.root / label, data)
        run.status = lambda k: "ok"
        log = dict(warnings=[], diagnostics=True)
        dt.diagnostic_logs("fake", dict(lpa=76), run, log)
        self.assertFalse(any(x.endswith("000000000200") for x in labels))
        self.assertTrue(log["warnings"])

    def test_10_actual_timeout(self):
        records = []
        def fake(folder, log, run):
            run("sample/one", sys.executable, "-IS", "-c", "import time; print(1,flush=True); time.sleep(4)")
            run("sample/next", sys.executable, "-IS", "-c", "print('later')")
            records.extend(log["probes"])
        with patch.object(dt, "station", fake), contextlib.redirect_stdout(io.StringIO()):
            dt.capture(None, self.root, 1)
        self.assertEqual(sum(r["status"] == "timeout" for r in records), 2)
        self.assertIn(("sample/next.out", "ok"), [(p["stdout"], p["status"]) for p in records])


class BatchChecks(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_range_and_manual(self):
        rows = [(Path("/dev/fake" + str(n)), "") for n in range(8)]
        identities = [p for p, _ in rows]
        with patch.object(dt, "identify", side_effect=lambda p: p):
            result = dt.choices("2-4,7,/dev/sg94", rows, identities)
            self.assertEqual([p.name for p, _ in result], ["fake1", "fake2", "fake3", "fake6", "sg94"])
            for bad in ("0", "4-2", "9", "1-999999999999999999999999", ",2"):
                with self.assertRaises(ValueError):
                    dt.choices(bad, rows, identities)
            identities[2] = None
            with self.assertRaises(ValueError):
                dt.choices("1-3", rows, identities)

    def test_lock_released(self):
        key = str(self.root / "claim")
        with contextlib.ExitStack() as a, contextlib.ExitStack() as b:
            dt.claim(a, key)
            with self.assertRaises(ValueError):
                dt.claim(b, key)
            a.close()
            dt.claim(b, key)

    def test_nested_mapper(self):
        disk = self.root / "sda"
        part = disk / "sda1"
        put(part / "partition", "1")
        dm = self.root / "dm-2"
        (dm / "slaves").mkdir(parents=True)
        (dm / "slaves/sda1").symlink_to(part)
        with patch.object(dt, "owners", return_value=[dm]):
            with self.assertRaises(ValueError):
                dt.check_destination(disk, self.root)
            safe = self.root / "sdb"
            safe.mkdir()
            dt.check_destination(safe, self.root)

    def test_subsystem_multipath(self):
        ctrl = self.root / "pci/nvme0"
        mp = self.root / "virtual/nvme-subsys0"
        ns = mp / "nvme0n1"
        ns.mkdir(parents=True)
        ctrl.mkdir(parents=True)
        (mp / "nvme0").symlink_to(ctrl)
        for a, b in [(ns, ctrl), (ctrl, ns)]:
            with patch.object(dt, "owners", return_value=[b]):
                with self.assertRaises(ValueError):
                    dt.check_destination(a, self.root)
        for d in (ctrl, mp):
            put(d / "subsysnqn", "nqn.test")
        self.assertEqual(dt.controller_clock(ctrl), dt.controller_clock(ns))

    def test_conflicting_controller_serial(self):
        log = metadata()
        put(self.root / "linux/sysfs/disk/size", "2048")
        put(self.root / "linux/sysfs/queue/logical_block_size", "512")
        put(self.root / "nvme/id-ctrl-raw.out", b"\0" * 4 + b"OTHER" + bytes(4087))
        log["probes"] = [dict(status="ok", stdout="nvme/id-ctrl-raw.out")]
        dt.make_fixture(self.root, log)
        self.assertEqual(log["coverage"]["identity"], "conflict")
        self.assertIsNone(json.loads((self.root / "fixture.json").read_bytes())["geometry"])

    def test_unknown_usb_and_non_disk(self):
        node = put(self.root / "sdz", "")
        base = self.root / "usb2/2-3/scsi/block/sdz"
        log = dict(linux_only=False, smart_type=None, errors=[], warnings=[], exclusions=[])
        calls = []
        def run(label, *argv):
            calls.append(label)
            return put(self.root / label, "")
        with patch.object(dt, "linux", return_value=(node, None, {})):
            put(base / "device/type", "0")
            dt.collect(node, base, self.root, log, run, {})
            self.assertEqual(calls, ["smart/detect", "scsi/inquiry-raw"])
            self.assertTrue(log["exclusions"])
            calls.clear()
            put(base / "device/type", "1")
            dt.collect(node, base, self.root, log, run, {})
            self.assertEqual(calls, [])

    def test_bad_return_does_not_trigger_retry(self):
        lane = dt.Schedule(2, 0).lane("test")
        for code in (1, 33, 110, 124):
            records = []
            lane.call(self.root, str(code), [sys.executable, "-c", f"exit({code})"], records)
            self.assertEqual([p["status"] for p in records], ["nonzero"])

    def test_timeout_checks_identity_again(self):
        records = []
        checks = []
        def changed():
            checks.append(True)
            if len(checks) == 3:
                raise InterruptedError("replacement")
        lane = dt.Schedule(.3, 0).lane("test")
        with self.assertRaises(InterruptedError):
            lane.call(self.root, "one", [sys.executable, "-c", "import time;time.sleep(5)"], records, changed)
        self.assertEqual(len(checks), 3)
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["status"], "timeout")
        self.assertTrue((self.root / records[0]["stdout"]).is_file())

    def test_unsettled_route_isolation(self):
        schedule = dt.Schedule(1, 0)
        def stuck(folder, record, *args):
            record.update(status="timeout", unsettled=True)
        with patch.object(dt, "execute", side_effect=stuck) as execute:
            for i in range(2):
                with self.assertRaises(InterruptedError):
                    schedule.lane("a").call(self.root, str(i), [sys.executable], [])
            self.assertEqual(execute.call_count, 1)
        row = schedule.lane("b").call(self.root, "other", [sys.executable, "-c", "pass"], [])
        self.assertEqual(row["status"], "ok")

    def test_shared_clock(self):
        schedule = dt.Schedule(2, .08)
        a = schedule.lane("controller", "drive")
        b = schedule.lane("controller", "drive")
        cmd = [sys.executable, "-IS", "-c", "pass"]
        first = a.call(self.root, "a", cmd, [])
        second = b.call(self.root, "b", cmd, [])
        self.assertGreaterEqual(second["monotonic"] - first["monotonic"] - first["seconds"], .08)

    def test_no_overwrite(self):
        dest = put(self.root / "dest", "old")
        with self.assertRaises(OSError):
            dt.publish(put(self.root / "temp", "new"), dest)
        self.assertEqual(dest.read_text(), "old")

    def test_libzstd_frames(self):
        raw = put(self.root / "raw", os.urandom(2 * 1024 * 1024 + 9))
        zst = self.root / "compressed"
        plain = self.root / "decoded"
        dt.libzstd(raw, zst, True)
        dt.libzstd(zst, plain, False)
        self.assertEqual(dt.digest(raw), dt.digest(plain))
        with self.assertRaises(ValueError):
            dt.libzstd(put(self.root / "short", zst.read_bytes()[:-1]), self.root / "other", False)

    def test_invalid_cli(self):
        for flags in (["--gap", "nan"], ["--gap", "-1"], ["--jobs", "0"], ["--timeout", "-1"],
                      ["/dev/null"], ["--station", "/dev/null"], ["--linux-only", "--diagnostics"]):
            process = subprocess.run([sys.executable, "-IB", SOURCE, *flags], input=b"q\n",
                                     capture_output=True, timeout=6)
            self.assertNotEqual(process.returncode, 0)
            self.assertNotIn(b"Traceback", process.stderr)


if __name__ == "__main__":
    unittest.main()
