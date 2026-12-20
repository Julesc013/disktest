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
                    self.assertEqual(len(r["replies"]), count)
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
