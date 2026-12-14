"""Plan a fresh, linked review only after delivery of a closed decision.

The earlier execution has already released custody. Its observations stay
available in history but cannot supply current coverage, approval or health.
"""
import copy
import dataclasses
import json

from . import operation_catalog, runtime_errors, settings


# Facts constraining applicability survive a linked review. A positive
# attestation, exception grant, classification waiver or approval never does.
ORDER_FACTS = ("platform", "target_system", "brand", "order_ref", "part_number", "profile")
NEGATIVE_ATTESTATIONS = ("order_reviewed", "part_match", "system_match")


def linked_identity(device):
    """Keep the policy inputs a saved-settings lookup doesn't need."""
    from . import saved_settings
    facts = saved_settings.recovery_identity(device)
    facts.update(vendor=device.vendor, transport=device.transport, rpm=device.rpm,
                 kernel_vendor=device.kernel_identity.get("vendor", ""),
                 kernel_model=device.kernel_identity.get("model", ""))
    return facts


@dataclasses.dataclass(frozen=True)
class Review:
    arguments: tuple
    parent: str = ""
    identity: object = None
    policy: str = ""
    choices: object = None
    outstanding: tuple = ()
    unresolved: str = ""

    def check(self, device, config):
        if not self.parent:
            return
        if self.identity != linked_identity(device) or config.policy_digest != self.policy:
            raise runtime_errors.IdentityConflict("The target, format or policy differs from the previous decision. Start a separate test.")
        from . import admission
        prior = copy.copy(config)
        for name, value in self.choices.items():
            if name.startswith("expect_"):
                setattr(prior, name, value)
        admission.expect_identity(device, prior)

    def validate_scope(self, device, config):
        self.check(device, config)
        if not self.parent:
            return
        for name in ORDER_FACTS:
            previous = self.choices.get(name)
            if previous and getattr(config, name) != previous:
                raise runtime_errors.IdentityConflict("Linked work cannot change " + name + ". Start a separate test.")
        for name in NEGATIVE_ATTESTATIONS:
            if self.choices.get(name) == "no" and getattr(config, name) != "no":
                raise runtime_errors.AuthorityConflict("Previous work-order restriction changed. Start a separate test.")
        for name, required in (("preserve_data", True), ("full_write_required", "yes"),
                               ("full_read_required", True), ("full_compare", True), ("surface_minimum", "full")):
            if self.choices.get(name) == required and getattr(config, name) != required:
                raise runtime_errors.AuthorityConflict("Linked work cannot withdraw " + name)
        if self.choices.get("self_test_origin") != "default" and self.choices["self_test"] != config.self_test:
            raise runtime_errors.AuthorityConflict("Linked work cannot withdraw a mandatory firmware test")
        if config._prior_firmware_failure != self.unresolved or config._retry_parent != self.parent:
            raise runtime_errors.AuthorityConflict("Linked decision history changed")

    def apply(self, device, config):
        self.check(device, config)
        if not self.parent:
            return config
        # Keep this invocation's logging and control lifecycle. Reconstructing
        # Config from dataclass fields would discard the fresh deferred sinks.
        candidate = copy.copy(config)
        for key, value in copy.deepcopy(self.choices).items():
            setattr(candidate, key, value)
        candidate._selection_origins = dict(config._selection_origins)
        candidate.yes = candidate.audited = candidate.allow_destructive = False
        candidate.job_check, candidate.approved_plan_digest = "unknown", ""
        candidate._approved_procedure = None
        candidate.exceptions, candidate._exception_activation = [], {}
        candidate.hotplug_confirmed, candidate.slot = False, ""
        candidate._classification_review = {}
        for key in self.choices:
            if key in settings.SETTING_BY_NAME:
                settings.record_origin(candidate, key, "restored")
        candidate._retry_parent = self.parent
        candidate._prior_firmware_failure = self.unresolved
        self.validate_scope(device, candidate)
        settings.validate_config(candidate, device)
        return candidate


def pending(execution):
    """Never suggest an unnecessary firmware fallback as a failed test."""
    out = execution.outcome
    keys = set(out.skipped) | set(out.required_missing)
    keys.update(row["key"] for row in out.stage_results
                if row["status"] not in ("COMPLETE", "NOT NEEDED"))
    keys.update(row.get("step") for row in out.findings if row.get("state") not in ("resolved", "closed"))
    for key, row in out.surface.items():
        if row.get("cycles", 0) > row["completed"] or row.get("reason") == "operator skip":
            keys.add(key)
    return tuple(row.key for row in operation_catalog.OPERATIONS if row.key in keys)


def restriction(execution, runner, *, change=False):
    out = execution.outcome
    if not getattr(execution, "decision", None):
        return "The previous decision has no verified delivery receipt."
    if out.media_failed or out.stopped_unsafe or out.path_fault or out.thermal_fault:
        return "Review the recorded failure or restriction before a separate test."
    if out.partial_io_unknown or out.session_failures or out.internal_errors:
        return "The last operation needs reconciliation before further work."
    if getattr(runner, "firmware_actor", None) or getattr(runner, "blocked_reason", ""):
        return "Worker or device activity remains unresolved."
    attempted = {row["key"] for row in out.stage_results if row.get("attempted")}
    incomplete = {step.key for step in execution.plan if step.mutation and step.key in attempted
                  and step.key not in out.completed}
    if "zero" in incomplete and execution.evidence.shortened_zero == "not-started":
        incomplete.remove("zero")
    if "zero" in incomplete and execution.evidence.shortened_zero == "full":
        return "All zero-write ranges persisted. Review missing stage completion before further work."
    if "zero" in incomplete and execution.evidence.shortened_zero == "unverified":
        return "Reconcile the unverified zero-write effects before further work."
    if change and "zero" in incomplete and execution.evidence.needs_tail_sample() and "tail" in out.completed:
        incomplete.remove("zero")
    if incomplete and (change or incomplete != {"zero"}):
        return "Review unsettled or incomplete changes before a separate test. " + ", ".join(sorted(incomplete))
    if {"discard", "remove"}.intersection(out.completed):
        return "The drive was deallocated or detached. Start a separate test."
    if not change and "zero" in incomplete:
        return "A partial overwrite needs review. Retrying must not replay it automatically."
    if "compare" in pending(execution) and "zero" in out.completed:
        return "Persisted data needs a separate comparison. Repeating the write could mask the failure."
    if not pending(execution):
        return "No outstanding checks."
    from . import saved_settings
    try:
        saved_settings.recovery_identity(execution.device)
    except runtime_errors.CheckError as exc:
        return str(exc)
    return ""


def propose(execution, runner, action, selection=None):
    config = execution.base_config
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
    if action == "new":
        if config.preserve_data:
            args.append("--preserve-data")
        return Review(tuple(args))
    reason = restriction(execution, runner, change=action == "change")
    if reason or action not in ("retry", "full", "change"):
        raise runtime_errors.CheckError(reason or "Unsupported follow-up")
    outstanding = pending(execution)
    # Only run selections are copied. A previous order, authority, identity
    # attestation, tool snapshot or report destination is never imported.
    from . import saved_settings
    values, overrides, parameters = saved_settings._validated_recovery_settings(saved_settings.recovery_settings(config))
    for key in ("audit_output", "log_level", "color", "input_mode", "progress"):
        values.pop(key, None)
    values.update({key: getattr(config, key) for key in ORDER_FACTS})
    values.update({key: "no" for key in NEGATIVE_ATTESTATIONS if getattr(config, key) == "no"})
    values.update({key.name: getattr(config, key.name) for key in dataclasses.fields(config)
                   if key.name.startswith("expect_")})
    if config.full_write_required == "yes":
        values["full_write_required"] = "yes"
    for key in outstanding:
        if overrides.get(key) == "off":
            overrides.pop(key)
    values.update(profile=config.profile, step_overrides=overrides, step_parameters=parameters,
                  self_test_origin=config.self_test_origin, preserve_data=config.preserve_data)
    if action == "change":
        if selection not in settings.SETTING_BY_NAME["surface_action"].choices:
            raise runtime_errors.CheckError("Select an available surface action")
        if execution.evidence.shortened_zero == "partial" and selection not in ("read", "smart-long"):
            raise runtime_errors.CheckError("Review a settled partial overwrite without replaying it")
        if any(overrides.get(key) == "on" for key in ("read", "zero", "compare")):
            raise runtime_errors.CheckError("A required individual action must be reviewed in a separate test.")
        for key in ("read", "zero", "compare"):
            overrides.pop(key, None)
        values.update(surface_action=selection, surface_area="full", surface_cycles=1, surface_seconds=0)
    elif "zero" in outstanding and config.surface_action in ("skip", "smart-long"):
        # An unattempted order obligation must not silently propose another
        # omission. It is still a new destructive plan with no approval.
        values.update(surface_action="write-compare" if "compare" in outstanding else "write",
                      surface_area="full", surface_seconds=0, surface_cycles=1, surface_minimum="full")
    elif action == "full" or "read" in outstanding:
        if config.surface_action in ("skip", "smart-long"):
            values["surface_action"] = "read"
        values.update(surface_area="full", surface_seconds=0, surface_cycles=1, surface_minimum="full")
    unresolved = config._prior_firmware_failure
    if execution.outcome.unsuccessful_firmware:
        unresolved = unresolved or execution.decision["decision_id"]
    return Review(tuple(args), execution.decision["decision_id"],
                  linked_identity(execution.device), config.policy_digest, values, outstanding, unresolved)


def confirm(execution, runner, action, ui):
    if action == "new":
        return propose(execution, runner, action)
    issue = restriction(execution, runner, change=action == "change")
    if issue:
        ui.text(issue, role="warning")
        return None
    selection = None
    if action == "change":
        from . import operator_review
        selection = operator_review.surface_action_choice(execution.base_config, execution.device, ui, retry=True,
            read_only=execution.evidence.shortened_zero == "partial")
        ui.field("New surface request", selection)
    try:
        proposal = propose(execution, runner, action, selection)
    except runtime_errors.CheckError as exc:
        ui.text(str(exc), role="warning")
        return None
    ui.field("Outstanding", ", ".join(proposal.outstanding))
    if proposal.unresolved:
        ui.text("The prior firmware failure remains unresolved. A different surface test cannot clear it.", role="warning")
    ui.text("DiskTest released the drive. A new attempt will check identity and policy and repeat the reviewed procedure, including its prerequisites and final health. Earlier results remain in history.")
    if proposal.choices.get("surface_action") in ("write", "write-compare"):
        ui.text("The proposed attempt includes a destructive zero write. Check the area and verification before approval.", role="danger")
    if any(step.mutation for step in execution.plan):
        ui.text("Review all repeated writes and partition changes before Start. They may erase data.", role="danger")
    if ui.question("Review a fresh attempt", "no", ("yes", "no"),
                   help_text="No returns to the completed result. Yes opens target review without approving work.") == "yes":
        return proposal
    return None
