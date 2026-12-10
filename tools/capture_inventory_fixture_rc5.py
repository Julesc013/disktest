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
from disktest_core import inventory_entry
from disktest_core import admission, command_runner, control_state, models, operator_review, plan_model, runtime_errors, simulation, startup_inventory as inventory, terminal_ui


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("adaptive", "native-auto", "custom", "stock", "kernel", "fallback", "timeout", "none", "selector", "mounted-hold",
                                         "adaptive-select", "stock-failure", "stock-deadline", "pause-default", "pause-yes", "pause-eof", "pause-term", "receipt-unresolved",
                                         "stock-pause-default", "stock-pause-yes", "stock-pause-eof", "stock-pause-term"))
    parser.add_argument("--events", type=Path, required=True)
    parser.add_argument("--ready", type=Path, help="Private fixture process readiness marker for actual signal cases")
    args = parser.parse_args()
    stock_interrupt = args.mode.startswith("stock-pause-")
    interrupt_case = stock_interrupt or args.mode.startswith("pause-")
    signal_mode = args.mode[len("stock-"):] if stock_interrupt else args.mode
    if interrupt_case:
        if args.ready is None:
            raise RuntimeError("Actual signal fixture requires an owned readiness marker")
        control_state.CONTROL_MAILBOX = control_state.ControlMailbox()
        control_state.CONTROL_ACTIVE = True
    if os.geteuid() == 0: raise RuntimeError("Ordinary fixture provider required")
    with tempfile.TemporaryDirectory(prefix="disktest-provider-fixture-") as directory:
        root = Path(directory)
        ui = terminal_ui.UI("never", sys.stdout, input_mode="line", progress="plain")
        runner = command_runner.Runner(ui, heartbeat=.5)
        rows = []
        ui.events.add_sink(lambda event: rows.append(event.as_dict()))
        cfg = models.Config(interactive=True, log_level="none", inventory_mode="none")
        # The actual engine binds Runner.interactive from its control
        # terminal. Direct fixture entry must establish the same boundary;
        # a TTY file descriptor alone does not authorize interactive pause.
        runner.interactive = bool(cfg.interactive and sys.stdin.isatty())
        if interrupt_case and runner._interactive_input() is None:
            raise RuntimeError("Signal fixture lacks its actual interactive control channel")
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
            if selected is None or selected["serial"] != "FIXTURE-SERIAL-03-2":
                raise RuntimeError("Selector did not bind fresh displayed row")
        else:
            adaptive = root/"lsblk-auto"
            adaptive.write_text("#!"+sys.executable+"\nprint('FIXTURE ADAPTIVE TABLE\\nNAME SIZE TYPE\\nfixture-adaptive 4K disk')\n")
            adaptive.chmod(0o700)
            stock = root/"lsblk"
            structured = {"blockdevices": [{"name": "/dev/fixture-select", "maj:min": "240:9", "type": "disk",
                "size": 4096, "ro": False, "mountpoints": [None], "model": "FIXTURE MODEL INDEPENDENT", "serial": "FIXTURE-SELECT-SERIAL", "tran": "sas"}]}
            stock_payload = ("raise SystemExit(7)" if args.mode == "stock-failure" else
                             "import time\ntry: time.sleep(2)\nexcept KeyboardInterrupt: raise SystemExit(130)" if args.mode == "stock-deadline" else
                             "import sys; print(" + repr(json.dumps(structured)) + " if '--json' in sys.argv else " +
                             repr("FIXTURE STOCK TABLE\nNAME SIZE TYPE\nfixture-stock 4K disk") + ")")
            if stock_interrupt:
                stock_payload = ("import os,sys,time; from pathlib import Path\n"
                                 "if '--json' in sys.argv:\n print(" + repr(json.dumps(structured)) + ")\nelse:\n"
                                 " p=Path(" + repr(str(args.ready)) + "); q=p.with_suffix('.ready-tmp')\n"
                                 " q.write_text(str(os.getpid())); os.replace(str(q),str(p))\n"
                                 " deadline=time.monotonic()+3.0\n"
                                 " try:\n  while time.monotonic()<deadline: time.sleep(.01)\n"
                                 " except KeyboardInterrupt: raise SystemExit(130)\n"
                                 " raise SystemExit(125)  # never claim a successful unobserved interrupt")
            stock.write_text("#!" + sys.executable + "\n" + stock_payload + "\n")
            stock.chmod(0o700)
            kernel = root/"sys-block"; node = kernel/"fixture-kernel"
            node.mkdir(parents=True)
            (node/"uevent").write_text("MAJOR=240\nMINOR=1\nDEVNAME=fixture-kernel\nDEVTYPE=disk\n")
            (node/"size").write_text("8\n"); (node/"diskseq").write_text("17\n")
            kernel_reader = inventory.kernel_snapshot
            context = (None, {"HOME":str(root),"PATH":str(root)+":/usr/bin:/bin","LC_ALL":"C","TERM":"dumb"})
            cfg.inventory_mode = "adaptive" if args.mode in ("adaptive", "adaptive-select") else "auto" if args.mode == "native-auto" else (
                "stock" if stock_interrupt or args.mode in ("stock-failure", "stock-deadline") else
                "custom" if args.mode in ("fallback", "timeout", "receipt-unresolved") or interrupt_case else args.mode)
            cfg.inventory_origin = "release default" if args.mode == "native-auto" else "explicit invocation"
            if args.mode == "stock-deadline": cfg.inventory_timeout = .35
            if args.mode in ("custom","fallback","timeout"):
                script = ("print('FIXTURE CUSTOM TABLE')" if args.mode=="custom" else
                          "raise SystemExit(7)" if args.mode=="fallback" else "import time; time.sleep(30)")
                cfg.inventory_argv = (sys.executable,"-c",script)
                if args.mode=="timeout": cfg.inventory_timeout=.35
            if stock_interrupt:
                cfg.inventory_timeout = 3.0
            elif interrupt_case:
                # Hold the owned fixture at a witnessed boundary, rather
                # than hoping a fixed sleep exceeds parent scheduling delay.
                # Only the parent which observes the actual pause request may
                # release this provider. The unchanged route deadline applies.
                script = ("import os,sys,time\nfrom pathlib import Path\np=Path(sys.argv[1])\n"
                          "q=p.with_suffix('.ready-tmp'); q.write_text(str(os.getpid())); os.replace(str(q),str(p))\n"
                          "release=p.with_suffix('.release'); deadline=time.monotonic()+3.0\n"
                          "while not release.is_file() and time.monotonic()<deadline: time.sleep(.01)\n"
                          "if not release.is_file(): raise SystemExit(125)\n"
                          "print('FIXTURE PROVIDER SETTLED OUTPUT')")
                cfg.inventory_argv = (sys.executable, "-c", script, str(args.ready))
                cfg.inventory_timeout = 3.0
            if args.mode == "receipt-unresolved":
                cfg.inventory_argv = (sys.executable, "-c", "pass")
            # The internal selector is a separate actual subprocess observing a
            # different structured row. Its epoch query is explicitly confined
            # to the synthetic identity; no host /sys/dev/block lookup.
            def epoch(path, limit=8192):
                if str(path) == "/sys/dev/block/240:9/diskseq": return "17"
                raise AssertionError("Unexpected real kernel attribute: " + str(path))
            with mock.patch.object(inventory,"ordinary_provider_context",return_value=context), \
                 mock.patch.object(inventory,"stock_executable",return_value=None if args.mode in ("kernel","timeout") else str(stock)), \
                 mock.patch.object(inventory,"kernel_snapshot",side_effect=lambda: kernel_reader(kernel)):
                try:
                    if args.mode == "receipt-unresolved":
                        with mock.patch.object(inventory, "external_receipt", return_value={"settled":False}):
                            inventory_entry.show_advisory(cfg,runner,ui,human_terminal=True)
                    else:
                        inventory_entry.show_advisory(cfg,runner,ui,human_terminal=True)
                except (runtime_errors.SessionStopped, runtime_errors.SupervisionError) as error:
                    if signal_mode not in ("pause-default", "pause-eof", "pause-term", "receipt-unresolved"):
                        raise
                    ui.result("Inventory stopped; no target selected", str(error),
                              "No replacement provider or target work is permitted in this run.", verdict="NOT STARTED / HOLD")
                else:
                    if signal_mode in ("pause-default", "pause-eof", "pause-term", "receipt-unresolved"):
                        raise RuntimeError("A stopped or unresolved fixture continued")
                    if signal_mode in ("adaptive-select", "pause-yes"):
                        with mock.patch.object(inventory,"bounded_text", side_effect=epoch):
                            path, selected = operator_review.select_target(cfg,runner,ui)
                        if path != "/dev/fixture-select" or selected["serial"] != "FIXTURE-SELECT-SERIAL" or selected["diskseq"] != "17":
                            raise RuntimeError("Independent structured selection did not bind the observed row")
                if args.mode in ("pause-term", "receipt-unresolved"):
                    if not runner.blocked_reason or not runner.advisory_actor or runner.advisory_actor["state"] != "unresolved":
                        raise RuntimeError("Incomplete receipt did not retain its unresolved actor/hold")
                elif runner.active is not None or runner.advisory_actor is not None or runner.internal_actor is not None:
                    raise RuntimeError("Provider capture left an owned actor")
                if stock_interrupt and signal_mode == "pause-term" and "SIGTERM" not in runner.stop_reason:
                    raise RuntimeError("Stock TERM stop was not retained")
                if interrupt_case:
                    if not args.ready.is_file() or not args.ready.read_text().isdecimal() or Path("/proc", args.ready.read_text()).exists():
                        raise RuntimeError("Actual signal fixture provider did not settle")
        if any(r["payload"].get("authorization") is True for r in rows):
            raise RuntimeError("An advisory event granted authority")
        args.events.write_text("".join(json.dumps(row,sort_keys=True)+"\n" for row in rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
