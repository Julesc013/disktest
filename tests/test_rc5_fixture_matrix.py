"""Curated RC5 synthetic discovery and fallback safety contracts.

Probe against fake proc/sys trees and a fake command runner. No host discovery,
external commands, physical block descriptors, or actual disk I/O is permitted.
"""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    sys.path.insert(0, str(ROOT / "source"))

from disktest import command_contracts, models, plan_model
from support.linux_probe import LinuxFixture
CATALOG = json.loads((ROOT / "tests/fixtures/rc5/drive_and_fio_matrix.json").read_text(encoding="utf-8"))
ARGV = ["fio", "--rw=read", "--ioengine=io_uring", "--filename=/SYNTHETIC-ONLY"]


def set_up(fixture, case):
    if case["media"] == "ssd":
        fixture.nodes[0]["rota"] = False
        fixture.smart["rotation_rate"] = 0
    spec = case["setup"]
    kind = spec["kind"]
    if kind == "blank":
        return
    if kind == "empty-partition":
        fixture.add_partition()
    elif kind == "signature":
        if spec["place"] == "child":
            fixture.add_partition(signature=spec["signature"])
        else:
            fixture.signatures["/dev/sdz"] = [{"type": spec["signature"]}]
    elif kind == "mounted-parent":
        fixture.nodes[0]["mountpoints"] = ["/mnt/synthetic"]
    elif kind == "mounted-child":
        fixture.add_partition(mounted=True)
    elif kind == "other-namespace":
        fixture.write(fixture.root / "proc/8/ns/mnt", "synthetic-other-namespace")
        fixture.write(fixture.root / "proc/8/mountinfo", "42 1 240:0 / /mnt rw - ext4 /dev/sdz rw\n")
    elif kind == "active-swapfile":
        fixture.add_partition()
        fixture.regular_numbers["/fixture-swapfile"] = (240, 1)
        fixture.write(fixture.root / "proc/swaps", "Filename Type Size Used Priority\n/fixture-swapfile file 1024 0 -2\n")
    elif kind == "mounted-btrfs-member":
        fixture.write(fixture.root / "sys/fs/btrfs/UUID/devices/sdz/dev", "240:0")
    elif kind == "fabric-ownership-unknown":
        fixture.nodes[0]["tran"] = "fc"
    elif kind == "zoned-host-managed":
        fixture.write(fixture.base / "queue/zoned", "host-managed")
    elif kind == "identity-conflict":
        fixture.smart["serial_number"] = "SYNTHETIC-REPLACEMENT"
    elif kind == "missing-diskseq":
        (fixture.base / "diskseq").unlink()
    elif kind == "signature-command-failed":
        fixture.signature_status = 1
    elif kind == "signature-command-missing":
        fixture.runner.available = lambda name: name != "wipefs"
    elif kind == "ioctl-geometry":
        fixture.ioctl_geometry = spec["values"]
    else:
        raise AssertionError("Unimplemented fixture setup: " + kind)


def classify_fio(case):
    result = models.CommandResult(list(ARGV), 1, stdout=case["stdout"], stderr=case["stderr"],
                                  actor_state="terminated")
    for name, value in case["flags"].items():
        setattr(result, name, value)
    return command_contracts.fio_read_initialization_rejected(ARGV, result)


class RC5SyntheticMatrix(unittest.TestCase):
    def test_catalog_has_unique_ids_known_states_and_is_generated(self):
        sys.path.insert(0, str(ROOT / "tools"))
        import generate_rc5_fixtures
        self.assertEqual(CATALOG, generate_rc5_fixtures.make_catalog())
        cases = CATALOG["discovery_cases"] + CATALOG["fio_rejection_cases"]
        ids = [case["id"] for case in cases]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(CATALOG["source"], "synthetic only")
        self.assertEqual({row["expected"] for row in CATALOG["discovery_cases"]},
                         {"work-eligible", "read-only", "inventory-only"})
        self.assertEqual([row["id"] for row in CATALOG["fio_rejection_cases"] if row["status"] != "enforced"],
                         [])

    def test_synthetic_discovery_and_operation_boundaries(self):
        original_open = os.open
        def forbid_device_open(path, *args, **kwargs):
            if isinstance(path, (str, bytes, os.PathLike)) and os.fsdecode(path).startswith("/dev/"):
                raise AssertionError("Fixture attempted to open a device: " + os.fsdecode(path))
            return original_open(path, *args, **kwargs)
        with mock.patch.object(subprocess, "Popen", side_effect=AssertionError("Native commands forbidden")), \
             mock.patch.object(os, "open", side_effect=forbid_device_open):
            for case in CATALOG["discovery_cases"]:
                with self.subTest(case=case["id"]), LinuxFixture() as fixture:
                    set_up(fixture, case)
                    device = fixture.probe.discover("sdz")
                    cfg = models.Config()
                    plan = plan_model.build_plan(device, cfg)
                    keys = {step.key for step in plan}
                    if case["expected"] == "inventory-only":
                        self.assertEqual(keys, {"baseline", "post"})
                        self.assertFalse(any(step.mutation for step in plan))
                    elif case["expected"] == "read-only":
                        self.assertIn("read", keys)
                        self.assertFalse(any(step.mutation for step in plan))
                        required = plan_model.plan_requirements(device, cfg)
                        self.assertIn("zero" if case["media"] == "hdd" else "front", required)
                    elif case["expected"] == "work-eligible":
                        self.assertTrue(any(step.mutation for step in plan))
                        if case["setup"]["kind"] == "empty-partition":
                            self.assertTrue(fixture.nodes[0].get("children"))
                    else:
                        self.fail("Unknown expected safety state")
                    self.assertTrue(fixture.runner.simulated)

    def test_fio_only_enforced_cases(self):
        for case in CATALOG["fio_rejection_cases"]:
            if case["status"] == "enforced":
                with self.subTest(case=case["id"]):
                    self.assertEqual(classify_fio(case), case["expected_fallback"])

    def test_historical_replay_cli_runs_standalone_with_complete_source_binding(self):
        # This launches the repository's synthetic-only replay helper, not a
        # host inventory or workload. A clean import path catches stale aliases.
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "replay.json"
            env = os.environ.copy()
            env.pop("PYTHONPATH", None)
            result = subprocess.run([sys.executable, "-B", str(ROOT / "tools/replay_field08.py"),
                                     "--output", str(output)], cwd=str(ROOT), env=env,
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                    universal_newlines=True, timeout=60)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            report = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(len(report["raw_replays"]), 5)
            self.assertEqual(report["missing_observation_count"], 1)
            limited = next(row for row in report["raw_replays"] if row["serial"] == "FIELD08-022")
            self.assertEqual(len(limited["missing_observations"]), 1)
            self.assertTrue(limited["acceptance_gaps"])
            self.assertNotIn("zero", limited["steps"])
            self.assertEqual(len(report["conditional_projections"]), 22)
            self.assertEqual(len(report["kernel_replay"]), 22)
            self.assertEqual(len(report["conditional_final_assessments"]), 3)
            sys.path.insert(0, str(ROOT / "tools"))
            from source_metadata import runtime_binding
            self.assertEqual(report["runtime_tree_sha256"], runtime_binding(ROOT)["runtime_tree_sha256"])
            self.assertIn("no hardware workload or qualification", report["scope"])


def audit_pending():
    pending = [case for case in CATALOG["fio_rejection_cases"] if case["status"] != "enforced"]
    failures = []
    if not pending:
        print("No pending classifier cases; run the enforced fixture tests for current acceptance.")
    for case in pending:
        observed = classify_fio(case)
        okay = observed == case["expected_fallback"]
        print("{}: {} (expected fallback={}, observed={})".format(
            case["id"], "PASS" if okay else "OPEN", case["expected_fallback"], observed))
        if not okay:
            failures.append(case["id"])
    return 1 if failures else 0


if __name__ == "__main__":
    if sys.argv[1:] == ["--audit-pending"]:
        raise SystemExit(audit_pending())
    unittest.main()
