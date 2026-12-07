"""Actual provider custody and selector rendering on fabricated device metadata.

The only external executables are owned disposable fixture scripts. No native
block-device discovery, real disk names, target approval or workload occurs.
"""
import argparse
import json
import os
from pathlib import Path
import sys
import tempfile
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from disktest_core import admission, command_runner, models, operator_review, plan_model, simulation, startup_inventory as inventory, terminal_ui


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("adaptive", "custom", "stock", "kernel", "fallback", "timeout", "none", "selector", "mounted-hold"))
    parser.add_argument("--events", type=Path, required=True)
    args = parser.parse_args()
    if os.geteuid() == 0: raise RuntimeError("Ordinary fixture provider required")
    with tempfile.TemporaryDirectory(prefix="disktest-provider-fixture-") as directory:
        root = Path(directory)
        ui = terminal_ui.UI("never", sys.stdout, input_mode="line", progress="plain")
        runner = command_runner.Runner(ui, heartbeat=.1)
        rows = []
        ui.events.add_sink(lambda event: rows.append(event.as_dict()))
        cfg = models.Config(interactive=True, log_level="none", inventory_mode="none")
        if args.mode == "mounted-hold":
            device = simulation.simulated_device("sata-hdd")
            device.mounts = ["/fixture-mount"]
            policy = plan_model.derive_policy(device, cfg)
            plan = plan_model.build_plan(device, cfg, policy)
            if {step.key for step in plan} != {"inventory", "post"} or admission.exception_candidates(device,cfg):
                raise RuntimeError("Mounted fixture was not hard-restricted")
            operator_review.show_blocked(device,cfg,policy,ui)
        elif args.mode == "selector":
            def snapshot(version):
                return inventory.selector_rows({"blockdevices":[{
                    "name": "/dev/fixture%02d" % i, "kname": "fixture%02d" % i, "type": "disk",
                    "size": 1048576*(i+1), "maj:min": "240:%d" % i, "model": "FIXTURE MODEL %02d" % i,
                    "serial": "FIXTURE-SERIAL-%02d-%d" % (i,version), "tran": "sas", "ro": i==2,
                    "mountpoints": ["/fixture-mount"] if i==1 else [None]}
                    for i in range(15)]})
            with mock.patch.object(operator_review, "target_inventory", side_effect=[snapshot(1), snapshot(2)]):
                path, selected = operator_review.select_target(cfg, runner, ui)
            if selected is None or selected["serial"] != "FIXTURE-SERIAL-01-2":
                raise RuntimeError("Selector did not bind fresh displayed row")
        else:
            adaptive = root/"lsblk-auto"
            adaptive.write_text("#!"+sys.executable+"\nprint('FIXTURE ADAPTIVE TABLE\\nNAME SIZE TYPE\\nfixture-adaptive 4K disk')\n")
            adaptive.chmod(0o700)
            stock = root/"lsblk"
            stock.write_text("#!/bin/sh\nprintf 'FIXTURE STOCK TABLE\\nNAME SIZE TYPE\\nfixture-stock 4K disk\\n'\n")
            stock.chmod(0o700)
            kernel = root/"sys-block"; node = kernel/"fixture-kernel"
            node.mkdir(parents=True)
            (node/"uevent").write_text("MAJOR=240\nMINOR=1\nDEVNAME=fixture-kernel\nDEVTYPE=disk\n")
            (node/"size").write_text("8\n"); (node/"diskseq").write_text("17\n")
            kernel_reader = inventory.kernel_snapshot
            context = (None, {"HOME":str(root),"PATH":str(root)+":/usr/bin:/bin","LC_ALL":"C","TERM":"dumb"})
            cfg.inventory_mode = "auto" if args.mode=="adaptive" else (
                "custom" if args.mode in ("fallback","timeout") else args.mode)
            cfg.inventory_origin = "release default" if args.mode == "adaptive" else "explicit invocation"
            if args.mode in ("custom","fallback","timeout"):
                script = ("print('FIXTURE CUSTOM TABLE')" if args.mode=="custom" else
                          "raise SystemExit(7)" if args.mode=="fallback" else "import time; time.sleep(30)")
                cfg.inventory_argv = (sys.executable,"-c",script)
                if args.mode=="timeout": cfg.inventory_timeout=.35
            with mock.patch.object(inventory,"ordinary_provider_context",return_value=context), \
                 mock.patch.object(inventory,"stock_executable",return_value=None if args.mode in ("kernel","timeout") else str(stock)), \
                 mock.patch.object(inventory,"kernel_snapshot",side_effect=lambda: kernel_reader(kernel)):
                inventory.show_advisory(cfg,runner,ui,human_terminal=True)
            if runner.active is not None or runner.advisory_actor is not None:
                raise RuntimeError("Provider capture left an owned actor")
        if any(r["payload"].get("authorization") is True for r in rows):
            raise RuntimeError("An advisory event granted authority")
        args.events.write_text("".join(json.dumps(row,sort_keys=True)+"\n" for row in rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
