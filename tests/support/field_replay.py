"""Shared field replay fixtures. Test cases own the expected outcomes."""
import copy
import hashlib
import json
from pathlib import Path
from disktest import disk_health
from disktest import models
from disktest import plan_model
from support.linux_probe import LinuxFixture


ROOT = Path(__file__).parents[1] / "fixtures" / "field_08"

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
