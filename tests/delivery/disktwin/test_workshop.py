"""Run against either the authored entry or a built portable file. No actual drives."""
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
PROGRAM = Path(os.environ.get("DISKTWIN_TEST_PROGRAM", ROOT / "source/disktwin/disktwin.py")).resolve()
spec = importlib.util.spec_from_file_location("twin", PROGRAM)
dt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dt)


class Workshop(unittest.TestCase):
    def test_view(self):
        rows = [(Path("/dev/loop" + str(n)), "loop 0B") for n in range(8)]
        rows += [(Path("/dev/" + s), "part" if s.startswith("sda") and len(s) > 3 else "disk")
                 for s in ("sda", "sda1", "sda2", "sda3", "sdb", "nvme0n1")]
        for answers in (["2-3"], ["h", "13,14"], ["H", "H", "r", "2,3"]):
            err = io.StringIO()
            with patch.object(dt, "list_devices", return_value=rows) as ls, \
                    patch.object(dt, "identify", side_effect=lambda path: path), \
                    patch("builtins.input", side_effect=answers), contextlib.redirect_stderr(err):
                devices = dt.select_devices(dt.Schedule())
            self.assertEqual([p.name for p, _ in devices], ["sdb", "nvme0n1"])
            self.assertEqual(ls.call_count, 1 + answers.count("r"))
            self.assertIn("11 hidden", err.getvalue())

    def test_resolver(self):
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ, PATH=""):
            tool = Path(d) / "smartctl"
            tool.write_text("#!/bin/sh\nexit 4\n")
            tool.chmod(0o755)
            with patch.object(dt, "SYSTEM_PATH", d):
                s = dt.Schedule()
                r = s.lane("demo").call(Path(d), "probe", ["smartctl"], [])
                self.assertEqual(r["returncode"], 4)
                self.assertTrue(dt.usable(r))
                self.assertFalse(dt.usable(dict(r, returncode=1)))
                r = s.lane("demo").call(Path(d), "absent", ["not-a-dt-tool"], [])
                self.assertEqual((r["status"], r["attempt"]), ("missing", 0))

    def test_transcript(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stderr(io.StringIO()) as out:
            lane = dt.Schedule(gap=0).lane("demo")
            record = lane.call(Path(tmp), "log-0d-ff-decoded",
                               [sys.executable, "-c", "print('Unable to decode page, displaying hex')"], [])
            self.assertEqual(record.get("quality"), "hex-only")
            reply = lane.call(Path(tmp), "smart", [sys.executable, "-c",
                              "import sys; print('den'+'ied'+chr(27)+'[2J', file=sys.stderr); sys.exit(2)"], [])
            self.assertEqual(reply["status"], "nonzero")
            self.assertNotIn(chr(27), out.getvalue())
            for detail in ("hex-only", "denied", "demo", "attempt 1", "exit 2", "B err"):
                self.assertIn(detail, out.getvalue())

    def test_facts_without_smartctl(self):
        f = {"linux/sysfs/disk/nsid": b"17", "linux/sysfs/queue/physical_block_size": b"4096",
             "scsi/log-11-00.out": bytes.fromhex("110000080001030400000006")}
        good = {"scsi/log-11-00.out"}
        self.assertEqual(dt.observations(f.get, good)["sas"]["endurance_used_pct"], 6)
        self.assertEqual(dt.observations(f.get, good)["linux_nsid"], 17)
        f["scsi/log-11-00.out"] += b"x"
        self.assertFalse(dt.observations(f.get, good)["sas"])

    def test_verify_disagreement(self):
        g = {"size_bytes": 1024, "logical_sector_bytes": 512, "source": "linux"}
        f = {"geometry": g.copy(), "observations": [g], "coverage": {"geometry": "observed"}}
        log = {"coverage": f["coverage"]}
        dt.consistency(log, f)
        f["geometry"]["size_bytes"] = 512
        with self.assertRaises(ValueError):
            dt.consistency(log, f)

    def test_ambiguous_health(self):
        for value in (True, False, None):
            dt.consistency({}, {"smart_passed": value})
        for value in ("false", 1, 0):
            with self.assertRaises(ValueError):
                dt.consistency({}, {"smart_passed": value})

    def test_routing(self):
        with patch.object(dt, "run_batch") as batch, patch.object(dt, "verify") as verify, \
                patch.object(dt, "select_devices", side_effect=AssertionError):
            with patch.object(sys, "argv", ["disktwin", "setup", "--help"]), \
                    contextlib.redirect_stdout(io.StringIO()) as output, self.assertRaises(SystemExit):
                dt.main()
            self.assertIn("--user", output.getvalue())
            batch.assert_not_called()
            with patch.object(sys, "argv", ["disktwin", "--", "setup"]):
                dt.main()
            self.assertEqual(batch.call_args.args[1], [(Path("setup"), None)])
            with patch.object(sys, "argv", ["disktwin", "--verify", "fake.tar.zst"]):
                dt.main()
            verify.assert_called_once()

    def test_install_without_station(self):
        with tempfile.TemporaryDirectory() as d:
            prefix = Path(d) / "portable root"
            env = dict(os.environ, PATH="/usr/bin:/bin")
            result = subprocess.run([sys.executable, "-IBS", PROGRAM, "setup", "--portable", prefix,
                                     "--apply", "--json"], cwd=d, env=env, capture_output=True, timeout=10)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)["outcome"], "applied")
            command = prefix / "bin/disktwin"
            self.assertIn(b"DiskTwin", subprocess.check_output([command, "--version"]))
            self.assertFalse(list(Path(d).rglob("*.tar.zst")))


if __name__ == "__main__":
    unittest.main()
