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

SOURCE = Path(__file__).resolve().parents[1] / "source/disktwin/disktwin.py"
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


if __name__ == "__main__":
    unittest.main()
