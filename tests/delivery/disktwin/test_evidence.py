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
