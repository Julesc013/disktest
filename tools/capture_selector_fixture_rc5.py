#!/usr/bin/env python3
"""Actual independent selection and review through private synthetic topology.

Only explicitly owned regular-file provider executables and fabricated Linux
metadata can be read. No real /dev node, native storage workload or approval.
"""
import argparse
import errno
import json
import os
from pathlib import Path
import sys
import tempfile
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "source"))
sys.path.insert(0, str(ROOT / "tests"))
from disktest import admission, command_runner, engine, journal, linux_discovery, models
from disktest import operator_review, plan_model, runtime_errors, simulation, startup_inventory, terminal_ui
from support.linux_probe import LinuxFixture

MODES = ("stable-empty", "stable-unavailable", "stable-malformed", "stale-retry", "change-target", "layout-signature",
         "layout-unknown", "layout-unrecognized", "system-root", "swap", "active-member", "namespace-unknown",
         "specialist-read", "security-locked", "native-unsupported", "media-unknown", "health-gap-recheck",
         "health-gap-refused")


def require(value, message):
    if not value:
        raise RuntimeError(message)


def review(device, cfg, ui, hard_hold=False):
    """Render actual card, operation policy and plan without an approval call."""
    operator_review.print_device_card(device, ui)
    policy = plan_model.derive_policy(device, cfg)
    steps = plan_model.build_plan(device, cfg, policy)
    if hard_hold:
        require(policy.profile == "inventory" and {step.key for step in steps} == {"baseline", "post"}
                and not admission.exception_candidates(device, cfg), "Fixture hard current-use hold was weakened")
    if policy.profile == "inventory":
        operator_review.show_blocked(device, cfg, policy, ui)
    operator_review.print_plan(device, cfg, policy, steps, ui)
    require(not cfg.approved_plan_digest and not cfg.allow_destructive, "Review unexpectedly gained authority")
    return policy, steps


def fixture_discovery(mode, ui):
    with LinuxFixture() as fixture:
        fixture.runner.ui = ui
        probe = linux_discovery.Probe(fixture.runner, ui)
        cfg = models.Config(log_level="none")
        if mode == "layout-signature":
            fixture.add_partition(signature="ext4")
        elif mode == "layout-unknown":
            fixture.signature_status = 1
        elif mode == "system-root":
            fixture.write(fixture.root / "proc/8/ns/mnt", "synthetic-other-namespace")
            fixture.write(fixture.root / "proc/8/mountinfo", "42 1 240:0 / / rw - ext4 /dev/sdz rw\n")
        elif mode == "swap":
            fixture.add_partition()
            fixture.regular_numbers["/fixture-swapfile"] = (240, 1)
            fixture.write(fixture.root / "proc/swaps", "Filename Type Size Used Priority\n/fixture-swapfile file 1024 0 -2\n")
        elif mode == "active-member":
            fixture.write(fixture.root / "sys/fs/btrfs/FIXTURE-UUID/devices/sdz/dev", "240:0")
            fixture.signatures["/dev/sdz"] = [{"type": "btrfs"}]
        elif mode == "namespace-unknown":
            fixture.write(fixture.root / "proc/7/mountinfo", "malformed synthetic mount record\n")
        device = probe.discover("/dev/sdz", verbose=True)
        usage, layout = admission.target_facts(device)
        expected = {"layout-signature": ("inactive", "detected"), "layout-unknown": ("inactive", "unknown"),
                    "layout-unrecognized": ("inactive", "unrecognized"), "system-root": ("active", "unrecognized"),
                    "swap": ("active", "detected"), "active-member": ("active", "detected"),
                    "namespace-unknown": ("unknown", "unrecognized")}[mode]
        require((usage.state, layout.state) == expected, "Fixture usage/layout failed exact disposition")
        review(device, cfg, ui, hard_hold=usage.state != "inactive")
        require(all(argv[0] in ("lsblk", "wipefs", "smartctl", "blockdev", "fuser")
                    for argv in fixture.runner.history), "Fixture attempted a non-observation operation")
        probe.release()


def direct_after_listing(mode, ui):
    """Use actual structured-selector failure and separately resolve synthetic by-id."""
    with tempfile.TemporaryDirectory(prefix="disktest-selector-fixture-") as temporary:
        root = Path(temporary)
        stock = root / "lsblk"
        stock.write_text("#!" + sys.executable + "\nprint(" + repr(
            '{"blockdevices":[]}' if mode == "stable-empty" else '{"blockdevices":{}}') + ")\n")
        stock.chmod(0o700)
        native = command_runner.Runner(ui, heartbeat=.1)
        cfg = models.Config(interactive=True, log_level="none")
        with mock.patch.object(startup_inventory, "stock_executable", return_value=None if mode == "stable-unavailable" else str(stock)), \
                mock.patch.object(startup_inventory, "kernel_snapshot", side_effect=OSError(errno.ENOENT, "Synthetic kernel metadata unavailable")):
            path, selected = operator_review.select_target(cfg, native, ui)
        require(path == "/dev/disk/by-id/FIXTURE-SNA" and selected is None, "Selector did not retain exact direct-reference entry")
        require(native.active is None and native.internal_actor is None, "Unsettled selector fixture")
    with LinuxFixture() as fixture:
        fixture.mapping[path] = "/dev/sdz"
        fixture.runner.ui = ui
        probe = linux_discovery.Probe(fixture.runner, ui)
        device = probe.discover(path, verbose=True)
        require(device.path == "/dev/sdz" and device.serial == "SNA" and device.usage_checked,
                "Fresh synthetic stable-reference identity was not established")
        operator_review.check_target_selection(device, selected)
        operator_review.print_device_card(device, ui)
        probe.release()


def stale_retry(ui):
    """Actual engine retry and Back path; inject only the stale/fresh displayed rows."""
    dev = simulation.simulated_device("sata-hdd")
    current = {"path": dev.path, "model": dev.model, "serial": dev.serial, "wwn": dev.wwn, "size": dev.size,
               "major_minor": dev.major_minor, "diskseq": dev.diskseq, "transport": dev.transport,
               "use": "SYNTHETIC; independent discovery required"}
    stale = dict(current, serial="STALE-FIXTURE-NOT-THIS-DRIVE")
    with mock.patch.object(operator_review, "target_inventory", side_effect=[[stale], [current], [current], [current]]):
        code = engine._run_main(["--simulate", "sata-hdd", "--interactive", "--no-log", "--inventory", "none",
                                "--color", "never", "--input-mode", "line", "--progress", "plain"], ui)
    require(code == 130, "Stale/invalid retry journey did not stop before qualification")


def change_target(ui):
    """Two genuinely distinct synthetic targets through the actual engine."""
    actual = engine.new_target_runtime
    seen = []
    def new_runtime(config, ui):
        prior = config.simulate
        if seen:
            config.simulate = "sata-ssd"
        try:
            runner, probe = actual(config, ui)
        finally:
            config.simulate = prior
        if seen:
            runner.device.path, runner.device.kname = "/dev/sdy", "sdy"
        seen.append(runner)
        return runner, probe
    with tempfile.TemporaryDirectory(prefix="disktest-change-target-") as directory:
        report = Path(directory) / "never.json"
        with mock.patch.object(engine, "new_target_runtime", side_effect=new_runtime):
            code = engine._run_main(["--simulate", "sata-hdd", "--interactive", "--no-log",
                "--inventory", "none", "--color", "never", "--input-mode", "line",
                "--progress", "plain", "--report", str(report)], ui)
        require(code == 130 and len(seen) == 2 and all(not runner.payload_mutations for runner in seen)
                and not report.exists(), "Target change escaped the review-only fixture boundary")


def synthetic_restriction(mode, ui):
    case = {"specialist-read": "sun-disk", "security-locked": "sed-locked", "native-unsupported": "emc-520",
            "media-unknown": "unknown-media", "health-gap-recheck": "diagnostic-gap", "health-gap-refused": "diagnostic-gap"}[mode]
    runner = simulation.SimRunner(case, ui)
    probe = simulation.SimProbe(runner, ui)
    cfg = models.Config(log_level="none", recovery="stop" if mode == "health-gap-refused" else "ask")
    device = probe.discover(runner.device.path, verbose=True)
    policy, steps = review(device, cfg, ui)
    if mode in ("specialist-read", "media-unknown"):
        require("read" in {step.key for step in steps} and not any(step.mutation for step in steps), "Preserved read was not retained")
    elif mode in ("security-locked", "native-unsupported"):
        require(not any(step.mutation for step in steps), "Restricted drive gained mutation")
    else:
        try:
            latest = operator_review.investigate_setup(device, cfg, probe, ui)
        except runtime_errors.CheckError as exc:
            require(mode == "health-gap-refused", "Permitted synthetic health recheck rejected: " + str(exc))
            ui.result("Recheck not started", str(exc), "Retain the existing observations and review a new procedure if needed.",
                      verdict="RECHECK UNAVAILABLE")
        else:
            require(mode == "health-gap-recheck" and latest.identity() == device.identity() and not cfg.approved_plan_digest,
                    "Fresh health investigation did not preserve its identity/authority boundary")
    probe.release()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=MODES)
    parser.add_argument("--events", type=Path, required=True)
    args = parser.parse_args()
    if os.geteuid() == 0:
        raise RuntimeError("Ordinary fixture account required")
    ui = terminal_ui.UI("never", sys.stdout, input_mode="line", progress="plain", log=journal.EvidenceLog())
    rows = []
    ui.events.add_sink(lambda event: rows.append(event.as_dict()))
    ui.text("SYNTHETIC fixture review; no real device access or qualification workload.", role="warning")
    if args.mode.startswith("stable-"):
        direct_after_listing(args.mode, ui)
    elif args.mode == "stale-retry":
        stale_retry(ui)
    elif args.mode == "change-target":
        change_target(ui)
    elif args.mode.startswith("layout-") or args.mode in ("system-root", "swap", "active-member", "namespace-unknown"):
        fixture_discovery(args.mode, ui)
    else:
        synthetic_restriction(args.mode, ui)
    require(not any(row["payload"].get("authorization") is True for row in rows), "Fixture review granted work authority")
    args.events.write_text("".join(json.dumps(row, sort_keys=True) + "\n" for row in rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
