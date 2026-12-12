"""Recorded field facts and explicitly synthetic Linux topology; no live disks.

Five responses are anonymized derivatives of captured JSON. The other 22 catalogue projections are
planning checks under stated safe-bench assumptions, never hardware outcomes.
"""
import copy
import hashlib
import json
from pathlib import Path
import unittest

from disktest_core import command_contracts
from disktest_core import disk_health
from disktest_core import models
from disktest_core import plan_model

from test_probe import LinuxFixture


ROOT = Path(__file__).parent / "fixtures" / "field_08"
CATALOG = json.loads((ROOT / "DRIVE_CASES.json").read_text(encoding="utf-8"))
REPLAY = json.loads((ROOT / "FIELD_REPLAY.json").read_text(encoding="utf-8"))


def project_case(row):
    """Not discovery: historically observed geometry + synthetic bench facts."""
    protocol = row["protocol"]
    size = row["observed_capacity_bytes"]
    logical, physical = row["logical_bytes"], row["physical_bytes"]
    dev = models.Device("/dev/nvme7n1" if protocol == "nvme" else "/dev/sdz",
                    kname="nvme7n1" if protocol == "nvme" else "sdz",
                    major_minor="240:0", diskseq="FIELD-SYNTHETIC-1",
                    sys_path="/sys/devices/FIELD-SYNTHETIC/block/sdz",
                    vendor=row["brand_label_or_QO"], model=row["model"], serial=row["serial"],
                    protocol=protocol, transport="pcie" if protocol == "nvme" else "sas",
                    media=row["media"], logical=logical, physical=physical, size=size,
                    controller="/dev/nvme7" if protocol == "nvme" else "",
                    nsid=1 if protocol == "nvme" else 0,
                    sg="" if protocol == "nvme" else "/dev/sg77",
                    selftest_supported=True, selftest_active=False,
                    health={"passed": True, "temperature": 25, "attributes": {}, "invalid": []})
    dev.block_geometry = {"logical": logical, "physical": physical, "size": size,
                          "ioctl_verified": True, "source": "SYNTHETIC bench assumption"}
    if row["serial"] == "FIELD08-007":
        dev.protection = disk_health.protection_observation({"scsi_protection_type": 2,
                                                    "scsi_protection_interval_bytes_per_lb": 8})
    cfg = models.Config(brand=row["brand_label_or_QO"], job_check="yes")
    policy = plan_model.derive_policy(dev, cfg)
    return dev, cfg, policy, plan_model.build_plan(dev, cfg, policy)


def replay_capture(row, recovery="auto"):
    """Run the actual Probe parser, replacing every Linux endpoint by fixtures."""
    source = json.loads(row["smart_raw_json"])
    missing_observations = []
    with LinuxFixture() as fixture:
        fixture.probe.recovery.configure(models.Config(recovery=recovery))
        node = copy.deepcopy(row["selected_lsblk"])
        node.update(name="/dev/sdz", kname="/dev/sdz", **{"maj:min": "240:0"})
        fixture.nodes = [node]
        fixture.size, fixture.smart, fixture.smart_status = node["size"], source, row["returncode"]
        for key, value in (("size", fixture.size // 512),
                           ("queue/logical_block_size", node["log-sec"]),
                           ("queue/physical_block_size", node["phy-sec"])):
            fixture.write(fixture.base / key, str(value))
        old_run = fixture.runner.run
        def run(argv, **kwargs):
            if argv[0] == "smartctl":
                captured = source.get("smartctl", {}).get("argv")
                if (not isinstance(captured, list) or list(argv[:-1]) != captured[:-1]
                        or argv[-1] != "/dev/sdz"):
                    # FIELD08-022 recorded an optional SCT Feature Control
                    # command failure even though smartctl exited zero. RC10
                    # requests an independently bound core observation. The
                    # historical corpus has no bytes for that narrower query.
                    # Simulate the absence of the observation, never its health
                    # values or a successful native response. All unrelated
                    # unexpected queries remain hard fixture errors.
                    if (row["serial"] == "FIELD08-022" and list(argv) == [
                            "smartctl", "--json=o", "-i", "-H", "-c", "-A", "-g", "security",
                            "-l", "xerror,error", "-l", "xselftest,selftest", "/dev/sdz"]):
                        fixture.runner.history.append(list(argv))
                        missing_observations.append({"argv": list(argv),
                            "scope": "synthetic unavailable response; no corresponding captured bytes"})
                        return models.CommandResult(list(argv), 2, "",
                            "SYNTHETIC fixture: no historical SMART response captured for this query")
                    raise AssertionError("No captured response for the requested SMART query; a synthetic alternate must be labeled separately: %r" % (argv,))
            if argv[0] == "sg_requests":
                if row["serial"] != "FIELD08-007":
                    raise AssertionError("No captured REQUEST SENSE for this serial")
                fixture.runner.history.append(list(argv))
                text = (ROOT.parent / "field_06" / "scsi_hdd_pi_requestsense.txt").read_text()
                return models.CommandResult(argv, 0, text)
            return old_run(argv, **kwargs)
        fixture.runner.run = run
        device = fixture.probe.discover("sdz")
        cfg = models.Config()
        policy = plan_model.derive_policy(device, cfg)
        steps = plan_model.build_plan(device, cfg, policy)
        return {"serial": device.serial, "model": device.model,
                "profile": policy.profile, "reasons": policy.reasons,
                "blocked": policy.blocked, "acceptance_gaps": policy.acceptance_gaps,
                "admission_findings": [finding.code for finding in device.admission_findings],
                "steps": [step.key for step in steps],
                "required": sorted(plan_model.plan_requirements(device, cfg, policy)),
                "commands": fixture.runner.history, "protection": device.protection,
                "captured_smart_sha256": hashlib.sha256(row["smart_raw_json"].encode()).hexdigest(),
                "missing_observations": missing_observations}


class Field08Tests(unittest.TestCase):
    def test_anonymized_manifest_preserves_27_sources_and_22_distinct_cases(self):
        self.assertEqual(REPLAY["original_text_files"], 27)
        self.assertEqual(REPLAY["original_text_bytes"], 6585353)
        self.assertEqual(CATALOG["case_count"], 22)
        serials = [row["serial"] for row in CATALOG["cases"]]
        self.assertEqual(len(serials), len(set(serials)))
        self.assertNotIn("FIXTURE-BOOT-EXCLUDED", serials)  # workshop boot disk

    def test_anonymized_capture_digest_matches_distributed_bytes(self):
        self.assertEqual(len(REPLAY["raw_discovery_replays"]), 5)
        for row in REPLAY["raw_discovery_replays"]:
            with self.subTest(serial=row["serial"]):
                self.assertEqual(hashlib.sha256(row["smart_raw_json"].encode()).hexdigest(),
                                 row["smart_raw_sha256"])
                self.assertEqual(json.loads(row["smart_raw_json"])["serial_number"], row["serial"])

    def test_five_raw_captures_reach_useful_plan_in_closed_linux_fixture(self):
        for row in REPLAY["raw_discovery_replays"]:
            with self.subTest(serial=row["serial"]):
                result = replay_capture(row)
                self.assertEqual(result["serial"], row["serial"])
                if row["serial"] == "FIELD08-022":
                    # An honest evidence limitation is useful: preserve
                    # identity and diagnose rather than invent an approved
                    # destructive plan from an unresolved optional query.
                    self.assertTrue(result["missing_observations"])
                    self.assertTrue(result["reasons"])
                    self.assertFalse({"prepare", "front", "tail", "read", "zero", "discard"}.intersection(result["steps"]))
                else:
                    self.assertEqual(result["missing_observations"], [])
                    self.assertEqual(result["reasons"], [])
                    self.assertIn(result["profile"], ("hdd", "ssd"))
                    self.assertTrue({"read", "zero"}.intersection(result["steps"]))
                self.assertFalse(any(command_contracts.command_effect(argv) in ("payload-write", "deallocate", "metadata")
                                     for argv in result["commands"]))

    def test_missing_narrower_smart_response_does_not_fabricate_field_evidence(self):
        row = next(row for row in REPLAY["raw_discovery_replays"]
                   if row["serial"] == "FIELD08-022")
        result = replay_capture(row)
        self.assertEqual(result["serial"], row["serial"])
        self.assertEqual(result["captured_smart_sha256"], row["smart_raw_sha256"])
        self.assertEqual(result["missing_observations"], [{
            "argv": ["smartctl", "--json=o", "-i", "-H", "-c", "-A", "-g", "security",
                     "-l", "xerror,error", "-l", "xselftest,selftest", "/dev/sdz"],
            "scope": "synthetic unavailable response; no corresponding captured bytes",
        }])
        self.assertTrue(result["reasons"])
        self.assertIn("H-DIAGNOSTIC-COMMAND", result["admission_findings"])
        self.assertTrue(result["acceptance_gaps"])
        self.assertFalse({"prepare", "front", "tail", "read", "zero", "discard"}.intersection(result["steps"]))
        self.assertFalse(any(command_contracts.command_effect(argv) in ("payload-write", "deallocate", "metadata")
                             for argv in result["commands"]))

    def test_declining_the_missing_narrower_query_does_not_clear_extended_failure(self):
        row = next(row for row in REPLAY["raw_discovery_replays"]
                   if row["serial"] == "FIELD08-022")
        result = replay_capture(row, recovery="stop")
        self.assertEqual(result["captured_smart_sha256"], row["smart_raw_sha256"])
        self.assertEqual(result["missing_observations"], [])  # alternate not dispatched
        self.assertEqual(len([argv for argv in result["commands"] if argv[0] == "smartctl"]), 1)
        self.assertTrue(result["acceptance_gaps"])
        self.assertTrue({"zero", "front", "prepare"} <= set(result["blocked"]))
        self.assertFalse({"prepare", "front", "tail", "zero", "discard"}.intersection(result["steps"]))

    def test_all_22_conditional_plans_keep_oem_and_geometry_constraints(self):
        for row in CATALOG["cases"]:
            with self.subTest(serial=row["serial"]):
                dev, cfg, policy, steps = project_case(row)
                keys = {step.key for step in steps}
                if dev.size == 0:
                    self.assertFalse(keys.intersection({"zero", "read", "prepare", "front", "tail", "discard"}))
                    continue
                self.assertTrue(keys.intersection({"read", "zero"}))
                if row["brand_label_or_QO"] in ("HPE", "HP"):
                    self.assertFalse(keys.intersection({"zero", "discard"}))
                    self.assertTrue({"front", "tail"} <= keys)
                    self.assertIn("read", keys)
                elif dev.media == "hdd":
                    self.assertIn("zero", keys)
                    self.assertNotIn("read", keys)  # no gratuitous second full pass
                else:
                    self.assertIn("read", keys)
                    self.assertNotIn("zero", keys)

    def test_dead_hpe_and_healthy_adjacent_hpe_remain_distinct(self):
        rows = {row["serial"]: row for row in CATALOG["cases"]}
        self.assertEqual(rows["FIELD08-008"]["observed_capacity_bytes"], 0)
        self.assertGreater(rows["FIELD08-006"]["observed_capacity_bytes"], 0)
        dead = project_case(rows["FIELD08-008"])
        good = project_case(rows["FIELD08-006"])
        self.assertNotEqual(dead[0].identity(), good[0].identity())
        self.assertNotIn("read", {s.key for s in dead[3]})
        self.assertIn("read", {s.key for s in good[3]})

    def test_physical_8192_and_pi2_do_not_invent_sector_conversion(self):
        for row in CATALOG["cases"]:
            if row["physical_bytes"] != 8192 and row["serial"] != "FIELD08-007":
                continue
            dev, cfg, policy, steps = project_case(row)
            self.assertEqual(disk_health.block_geometry_reason(dev), "")
            for stage in plan_model.command_plan(dev, cfg, policy, steps):
                for command in stage.rows:
                    if not command.argv:
                        continue
                    text = " ".join(command.argv)
                    self.assertNotIn("sg_format", text)
                    self.assertNotIn("--format", text)
                    self.assertNotIn("sanitize", text)


if __name__ == "__main__":
    unittest.main()
