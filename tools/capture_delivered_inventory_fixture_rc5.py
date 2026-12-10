#!/usr/bin/env python3
"""Run the exact delivered pyz entry under an ordinary synthetic inventory fixture.

The production portable entry/bootstrap/common wizard executes from its verified
archive. The allowed public --simulate route supplies an explicitly injected
ordinary provider/selector and a probe which cannot discover/open any device.
No privileged entry, real hardware or qualifying workload is exercised.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import runpy
import sys
import tempfile
from unittest import mock
import zipfile


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--events", type=Path, required=True)
    args = parser.parse_args()
    if os.geteuid() == 0:
        raise RuntimeError("Delivered fixture requires an ordinary account")
    pyz = args.archive.resolve(strict=True)
    with zipfile.ZipFile(pyz) as archive:
        binding = json.loads(archive.read("disktest_core/_build.json"))
        files = binding["runtime_source_hashes"]
        if (not files or any(sha(archive.read("__main__.py" if name == "disktest.py" else name)) != digest
                             for name, digest in files.items()) or sha(json.dumps({"schema":1,"files":files},
                             sort_keys=True,separators=(",",":")).encode()) != binding["runtime_tree_sha256"]):
            raise RuntimeError("Portable fixture requires the exact declared authored archive")
    witness = {"archive_sha256": sha(pyz.read_bytes()), "runtime_tree_sha256": binding["runtime_tree_sha256"],
               "build_commit": binding["commit"], "ordinary_account": True, "physical_target_operations": 0,
               "target_authority": False, "fixture_scope": "injected synthetic provider/selector only"}
    # Ensure every application import comes from the exact portable archive,
    # never a checkout or globally installed package. The interpreter is -I -S.
    sys.path.insert(0, str(pyz))
    from disktest_core import command_runner, simulation, startup_inventory, terminal_ui
    rows, runners = [], []
    original_ui = terminal_ui.UI.__init__
    def attach_events(self, *a, **kw):
        original_ui(self, *a, **kw)
        self.events.add_sink(lambda event: rows.append(event.as_dict()))
        self.event("fixture.delivery.archive", witness, "debug")
    def runner_factory(scenario, ui, _heartbeat):
        # Actual ordinary subprocess supervisor for the private provider and
        # structured listing only. The engine's public --simulate guard is
        # unchanged; the probe below forbids even synthetic discovery.
        runner = command_runner.Runner(ui, heartbeat=.5)
        runner.device = simulation.simulated_device(scenario)
        runners.append(runner)
        return runner
    class NoDeviceProbe:
        def __init__(self, runner, ui):
            self.runner = runner
        def discover(self, *_a, **_kw):
            raise AssertionError("Delivered inventory fixture forbids all target discovery")
        def release(self):
            pass
    with tempfile.TemporaryDirectory(prefix="disktest-delivered-fixture-") as directory:
        root = Path(directory)
        adaptive = root / "lsblk-auto"
        adaptive.write_text("#!" + sys.executable + "\nprint('DELIVERED FIXTURE ADAPTIVE TABLE\\nNAME SIZE TYPE\\nfixture-adaptive 4K disk')\n")
        adaptive.chmod(0o700)
        stock = root / "lsblk"
        metadata = {"blockdevices":[{"name":"/dev/fixture-delivered", "maj:min":"240:15", "type":"disk",
            "size":4096, "ro":False, "mountpoints":[None], "model":"DELIVERED FIXTURE MODEL", "serial":"DELIVERED-FIXTURE-SELECT-SERIAL", "tran":"sas"}]}
        stock_text = "DELIVERED FIXTURE STOCK TABLE\nNAME SIZE TYPE\nfixture-native 4K disk"
        stock.write_text("#!" + sys.executable + "\nimport sys\nprint(" + repr(json.dumps(metadata)) +
                         " if '--json' in sys.argv else " + repr(stock_text) + ")\n")
        stock.chmod(0o700)
        environment = {"HOME":str(root), "PATH":str(root)+":/usr/bin:/bin", "LC_ALL":"C", "TERM":"dumb"}
        def epoch(path, limit=8192):
            if str(path) != "/sys/dev/block/240:15/diskseq":
                raise AssertionError("Delivered fixture forbids host kernel attribute access")
            return "21"
        print("DELIVERED PORTABLE FIXTURE; actual archive entry, private providers, no physical device access.", flush=True)
        with mock.patch.object(terminal_ui.UI,"__init__",attach_events), \
                mock.patch.object(simulation,"SimRunner",side_effect=runner_factory), \
                mock.patch.object(simulation,"SimProbe",NoDeviceProbe), \
                mock.patch.object(startup_inventory,"ordinary_provider_context",return_value=(None,environment)), \
                mock.patch.object(startup_inventory,"stock_executable",return_value=str(stock)), \
                mock.patch.object(startup_inventory,"kernel_snapshot",side_effect=AssertionError("Unexpected kernel fallback")), \
                mock.patch.object(startup_inventory,"bounded_text",side_effect=epoch), \
                mock.patch.object(sys,"argv",[str(pyz),"--simulate","sata-hdd","--interactive","--no-log",
                    "--color","never","--input-mode","line","--progress","plain"]):
            try:
                runpy.run_path(str(pyz), run_name="__main__")
            except SystemExit as exc:
                if exc.code != 130:
                    raise RuntimeError("Delivered actual entry did not reach deliberate pre-selection Quit: " + str(exc.code))
            else:
                raise RuntimeError("Portable entry returned without its actual exit")
    if (len(runners) != 1 or runners[0].active is not None or runners[0].internal_actor is not None or
            runners[0].advisory_actor is not None or runners[0].target_context is not None or
            any(row["payload"].get("authorization") is True for row in rows)):
        raise RuntimeError("Fixture did not preserve settled no-target authority")
    for name, module in sys.modules.copy().items():
        if name == "disktest_core" or name.startswith("disktest_core."):
            if module is not None and not str(getattr(module,"__file__", "")).startswith(str(pyz) + "/"):
                raise RuntimeError("Non-delivered runtime module used: " + name)
    args.events.write_text("".join(json.dumps(row,sort_keys=True)+"\n" for row in rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
