"""Review live work before closure. Only New test starts another job."""
import copy
import dataclasses
import json

from . import runtime_errors


@dataclasses.dataclass(frozen=True)
class NewTest:
    arguments: tuple


def new_test(config):
    """Return only invocation preferences. No target, order or permission."""
    args = ["--interactive", "--output", config.audit_output, "--log-level", config.log_level]
    args += ["--inventory", config.inventory_mode, "--inventory-timeout", str(config.inventory_timeout)]
    if config.inventory_argv:
        args += ["--inventory-command", json.dumps(config.inventory_argv, ensure_ascii=True)]
    if config.control_terminal:
        args.append("--control-terminal")
    if config.simulate:
        args += ["--simulate", config.simulate]
    if config.policy_file:
        args += ["--policy-file", config.policy_file]
    if config.preserve_data:
        args.append("--preserve-data")
    return NewTest(tuple(args))


def live_preview(flow, selection=None):
    """Compile the difference without changing the approved job or its sinks."""
    from . import pending_work, plan_model, settings, surface_work
    config, out, runner = flow.base_config, flow.outcome, flow.runner
    if (getattr(flow, "decision", None) is not None or
            runner.job_history and runner.job_history.closed or
            config.exceptions or out.session_interrupted or not config.approved_plan_digest or out.media_failed or out.path_fault or
            out.stopped_unsafe or out.thermal_fault or out.partial_io_unknown or out.session_failures or
            out.internal_errors or out.unsuccessful_firmware or
            flow.open_findings() or flow.open_notices() or flow._topology_pending or flow.partition or
            runner.active is not None or runner.firmware_actor or runner.internal_actor or
            runner.blocked_reason or runner.quit_confirmed or runner.stop_reason or
            not flow.evidence.current_post() or flow.ui.audit_failed or flow.ui.output_failed):
        return None
    if flow.kernel_epoch != flow.device.identity():
        raise runtime_errors.AuthorityConflict("The reviewed drive identity changed before continuation")
    plan_model.validate_approved_plan(flow.device, config, flow.policy, flow.plan)
    proved = {k for k in out.completed if ":" not in k}
    missing = flow.required_steps - proved
    firmware = missing & pending_work.FIRMWARE_STEPS
    host = missing & pending_work.HOST_STEPS
    if (not missing or len(host) > 1 or missing - firmware - host or
            "short" in firmware and any(step.key == "short" for step in flow.plan) or
            firmware and (flow.device.selftest_supported is not True or
                          any(row["key"] in firmware and row["attempted"] for row in out.stage_results))):
        return None
    original = next(iter(host), None)
    key = original
    if selection is not None and selection != original:
        if not original:
            if selection not in firmware:
                return None
        elif firmware or not flow.evidence.fast_ready() or not plan_model.fast_allowed(flow.device, config, flow.policy):
            return None
        elif selection == "long":
            if (original != "read" or flow.device.selftest_supported is False or "long" in proved or
                    "long" in out.skipped or config.surface_action == "smart-long" or
                    config.step_overrides.get("long", "auto") != "auto"):
                return None
            key = selection
        elif (original, selection) == ("zero", "read"):
            key = selection
        else:
            return None
    if original == "zero":
        # Never turn Skip or an unapproved surface into a writer.
        # FULL-only zero plans deliberately omit the conditional FAST sample.
        # If a sample was in scope, its proof is still required for this offer.
        full_only = config.surface_minimum == "full" and not any(step.key == "tail" for step in flow.plan)
        if (not config.allow_destructive or flow.evidence.shortened_zero not in ("partial", "not-started") or
                not any(step.key == "zero" and step.mutation for step in flow.plan) or
                not full_only and "tail" not in proved):
            return None
    if key == "compare" and not ("zero" in proved and flow.evidence.current_host_pass("zero")):
        return None
    candidate = copy.copy(config)
    candidate._approved_procedure = None
    candidate.approved_plan_digest = ""
    work = firmware | ({key} if key else set())
    candidate.step_overrides = dict(config.step_overrides)
    for step in firmware:
        candidate.step_overrides[step] = "on"
        settings.record_origin(candidate, "step." + step, "editor")
    if key:
        individual = any(config.step_overrides.get(k, "auto") != "auto" for k in surface_work.STAGES)
        if not individual:
            candidate.surface_action = {"read": "read", "zero": "write", "compare": "write-compare", "long": "smart-long"}[key]
        candidate.surface_area, candidate.surface_cycles, candidate.surface_seconds = "full", 1, 0
        if key == "read" and candidate.step_overrides.get("read") == "off":
            candidate.step_overrides["read"] = "on"
            settings.record_origin(candidate, "step.read", "editor")
    # "No additional writes" includes optional local media correction.
    candidate.fault_write_rounds = 0
    for field in surface_work.FIELDS:
        if getattr(config, field) != getattr(candidate, field):
            settings.record_origin(candidate, field, "editor" if field == "surface_action" else "continuation")
    if candidate.fault_write_rounds != config.fault_write_rounds:
        settings.record_origin(candidate, "fault_write_rounds", "continuation")
    surface_work.check(candidate)
    policy = plan_model.derive_policy(flow.device, candidate)
    steps = plan_model.build_plan(flow.device, candidate, policy)
    if (not work <= {s.key for s in steps} or
            plan_model.local_remedy_envelope(flow.device, candidate, policy, steps) or
            policy.profile != flow.policy.profile):
        return None
    required = plan_model.plan_requirements(flow.device, candidate, policy)
    retired = {"zero"} if original == "zero" and key == "read" else set()
    if not flow.required_steps - retired <= required:
        return None
    digest = plan_model.plan_fingerprint(flow.device, candidate, policy, steps)
    gaps = () if key not in pending_work.HOST_STEPS else tuple(pending_work.outstanding_ranges(flow.device.size, flow.device.logical,
                  flow.evidence.stage_current_ranges(key, "persist" if key == "zero" else key)))
    delta = pending_work.continuation(steps, proved, required, work, gaps, flow.revision,
                                      config.approved_plan_digest, digest, flow.evidence.generation)
    if delta is not None:
        return delta, candidate, policy, steps


def ask(ui, label, choices, default, hint=""):
    from .terminal_ui import UIAction
    actions = tuple(UIAction(key, title, alias) for key, title, alias in choices)
    return ui.question(label, default, tuple(item.key for item in actions),
        actions=actions, aliases={item.mnemonic: item.key for item in actions},
        escape_value=default, back_value=default, hint=hint)


def review_live(flow):
    """The complete approval context is mandatory even on a quiet terminal."""
    previous = flow.ui.control_required
    flow.ui.control_required = True
    try:
        return _review_live(flow)
    finally:
        flow.ui.control_required = previous


def _review_live(flow):
    """The decision, report and resource release are all downstream of this review."""
    ui, config = flow.ui, flow.base_config
    if (not config.interactive or config.yes or not flow.runner.interactive or
            not ui.interactive_control_available() or not flow.runner.job_history):
        return None
    offer = live_preview(flow)
    if not offer:
        return None
    delta = offer[0]
    grade = flow.evidence.assess(flow.required_steps, flow.policy.profile)
    label = "FAST eligible" if grade.disposition == "pass-fast" else "Full proof pending"
    flow.checkpoint_session(stage="review")
    ui.event("procedure.review", {"revision": flow.revision, "eligibility": label,
                  "missing": list(delta.run)}, "debug")
    names = {"short": "SMART Short", "read": "Full read", "zero": "Zero write", "compare": "Compare", "long": "SMART Long"}
    choices = {delta.choice: delta}
    for alternative in ("read", "long"):
        if alternative not in choices and len(delta.run) == 2 and delta.choice != "short":
            preview = live_preview(flow, alternative)
            if preview:
                choices[alternative] = preview[0]
    while True:
        ui.field("Open job", label + " • " + ", ".join(names[k] for k in delta.run[:-1]) + " outstanding • no decision committed")
        try:
            action = ask(ui, "Review job", (("done", "Done", "e"), ("retry", "Retry outstanding work", "r"),
                ("details", "Details", "d"), ("save", "Finish and save report", "s"),
                ("new", "Finish and start a new test", "n")), "done",
                "Done, Save and New test commit the assessment and release the drive.")
            if action in ("done", "save", "new"):
                ui.live_review_done = action
                return None
            if action == "details":
                for row in flow.outcome.stage_results:
                    ui.field(row["title"], row["status"])
                continue
            proposal = delta
            while True:
                key = proposal.choice
                ui.field("Continue this job", " • ".join(v for v in (flow.device.path, flow.device.serial,
                         config.brand, config.order_ref) if v))
                ui.field("Keep", ", ".join(proposal.keep))
                ui.field("Next", "Run " + ", then ".join(names[k] for k in proposal.run[:-1]) + ", then fresh final health.")
                if any(k in proposal.run for k in ("short", "long")):
                    ui.field("Firmware", "Starts the listed firmware tests. Pausing does not stop them. No host read credit.")
                if key == "zero":
                    ui.field("Effects", "Destructive zero write to all unproved ranges, including changed sample data.", role="danger")
                else:
                    ui.field("Effects", "No additional writes. No repeated setup.")
                if delta.choice == "zero" and key == "read" and flow.evidence.shortened_zero == "partial":
                    ui.field("Change", "Leave the earlier partial overwrite in place. A read cannot prove erasure.")
                if proposal.gaps:
                    ui.field("Run", "%s • %d remaining bytes in %d range(s)" %
                             (names[key], sum(length for _, length in proposal.gaps), len(proposal.gaps)))
                    if len(proposal.gaps) <= 8:
                        ui.field("Byte ranges", ", ".join("%d–%d" % (lo, lo+n-1) for lo, n in proposal.gaps))
                options = [("go", "Go", "g")]
                if len(choices) > 1:
                    options.append(("change", "Change", "c"))
                options.append(("back", "Back", "b"))
                answer = ask(ui, "Continue", options, "back")
                if answer == "go":
                    return proposal
                if answer == "back":
                    break
                options = [(k, names[k], k[0]) for k in choices] + [("back", "Back", "b")]
                selected = ask(ui, "Change surface test", options, "back")
                if selected in choices:
                    proposal = choices[selected]
        except runtime_errors.Back:
            continue
        except (runtime_errors.Cancelled, KeyboardInterrupt):
            ui.live_review_done = "done"
            return None
