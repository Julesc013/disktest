"""Shared exceptions fixtures. Test cases own the expected outcomes."""
import copy
import io
import json
from disktest import admission
from disktest import models
from disktest import capabilities
from disktest import simulation
from disktest import terminal_ui


class NativeShapeProbe(simulation.SimProbe):
    def _discover(self, reference, verbose=True):
        current = copy.deepcopy(self.runner.device)
        current.protocol, current.smart_type, current.sys_path = "unknown", "", ""
        self._enrich(current, verbose)
        return admission.normalize_admission_findings(current)

def setup(scenario="diagnostic-gap", telemetry=None, query_transform=None, **settings):
    ui = terminal_ui.UI("never", io.StringIO(), output="concise")
    runner = simulation.SimRunner(scenario, ui)
    if telemetry is not None:
        native = runner.telemetry
        runner.telemetry = lambda advance=True: telemetry(native(advance))
    if query_transform is not None:
        native_finish = runner.command_finished
        def transformed_query(result, provenance):
            argv = result.argv
            if argv[0] == "smartctl" and "--json=o" in argv:
                obj = query_transform(argv, json.loads(result.stdout), runner)
                result.stdout = json.dumps(obj)
            return native_finish(result, provenance)
        runner.command_finished = transformed_query
    probe = NativeShapeProbe(runner, ui)
    device = probe.discover(runner.device.path, verbose=False)
    config = models.Config(simulate=scenario, device=device.path, job_check="yes", audited=True,
                       log_level="none", expect_serial=device.serial, **settings)
    capabilities.snapshot_tool_availability(config, device, runner)
    return device, config, runner, probe, ui
