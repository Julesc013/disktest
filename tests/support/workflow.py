"""Synthetic workflow construction only. Test cases own their acceptance oracles."""
import contextlib
import io

from disktest_core import capabilities, execution_flow, models, plan_model, simulation, terminal_ui


def _approved(scenario, runner_type, ui, options, *, explicit_target):
    runner = runner_type(scenario, ui)
    probe = simulation.SimProbe(runner, ui)
    device = probe.discover(runner.device.path, verbose=False) if explicit_target else probe.discover(runner.device.path)
    selected = dict(simulate=scenario, allow_destructive=True, job_check="yes", audited=True)
    if explicit_target:
        selected.update(device=device.path, log_level="none", expect_serial=device.serial)
    config = models.Config(**selected, **options)
    capabilities.snapshot_tool_availability(config, device, runner)
    plan_model.approve_plan(device, config, plan_model.derive_policy(device, config))
    return device, config, runner, probe, ui


def environment(scenario, runner_type=simulation.SimRunner, **settings):
    ui = terminal_ui.UI("never", io.StringIO(), output="concise", progress="plain")
    return _approved(scenario, runner_type, ui, settings, explicit_target=True)


def complete(scenario, runner_type=simulation.SimRunner, **settings):
    workflow = execution_flow.Execution(*environment(scenario, runner_type, **settings))
    outcome = workflow.execute()
    return outcome, workflow, workflow.runner, workflow.ui.stream.getvalue()


def session(scenario="sata-hdd", runner_class=simulation.SimRunner, **options):
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        ui = terminal_ui.UI(color="never")
        flow = execution_flow.Execution(*_approved(scenario, runner_class, ui, options, explicit_target=False))
        outcome = flow.execute()
    return outcome, flow.runner, output.getvalue(), flow
