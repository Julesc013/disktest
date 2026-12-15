"""Read and zero-comparison investigations for one approved execution.

Only the execution coordinator dispatches work. A true return from recover()
means the next checkpoint may run. The ledger independently decides whether
the original range and the complete stage have proof.
"""
import dataclasses
import time

from . import command_contracts, command_output, dispatch, incidents, pending_work, surface_recovery


@dataclasses.dataclass
class ReadObservations:
    """Keep owned result handles alive until the independent proof check."""
    accepted: list = dataclasses.field(default_factory=list)
    stable: list = dataclasses.field(default_factory=list)
    failed: list = dataclasses.field(default_factory=list)
    probes: list = dataclasses.field(default_factory=list)
    branch_failures: list = dataclasses.field(default_factory=list)


def separate_read_gap(engine, owner, result, start, length):
    """Attribute an independent failure without launching recursive recovery."""
    observed = surface_recovery.checked_extent(result.argv, engine.device.logical)
    if (observed is None or observed.mode != "read" or observed.endpoint != engine.target()
            or (observed.offset, observed.length) != (start, length)
            or not (start + length <= owner.start or owner.end <= start)
            or not surface_recovery.incident_read_eligible(result, engine.device.logical, engine.runner)):
        return False
    engine.evidence.source(result, successful=False)
    source = result.provenance.command_id
    # The parent paid for its issued request. The child records the
    # unproved interval and origin, with no independent launch or credit.
    other = engine.fault_budget.incident(owner.epoch, start, length, engine.device.size)
    other.sources.append(source)
    engine._stage_sources.append(result)
    reason = "Independent read remains unverified: bytes %d through %d" % (start, start + length - 1)
    engine.finding("surface-count" if result.returncode == 0 else "path-or-media",
                 reason, evidence=command_contracts.command_evidence(result))
    engine.outcome.limitations.append(reason)
    engine.incident_notice(other, "unresolved", reason, parent=owner.identifier, source=source)
    engine.gate()
    engine.kernel_evidence()
    return (owner.epoch == engine.evidence.target.epoch and not engine.outcome.path_fault
            and not engine.outcome.media_failed and not engine.outcome.stopped_unsafe
            and (engine.runner.simulated or getattr(engine, "_kernel_observation", None) is not None))


def continue_read_holes(engine, item, route, original, scope, start, length, target):
    """Preserve an unresolved range and prove only independent read spans.

    Ambiguous or explicit path/custody issues still terminate. A separate
    settled read of a disjoint range confers only its own coverage.
    """
    if scope.mode not in ("read", "compare") or engine.outcome.path_fault or engine.outcome.media_failed or engine.outcome.stopped_unsafe:
        return False
    if not engine.runner.simulated and getattr(engine, "_kernel_observation", None) is None:
        return False
    accepted = 0
    for offset, count in ((scope.offset, start - scope.offset),
                          (start + length, scope.offset + scope.length - start - length)):
        if count <= 0:
            continue
        if not engine.fault_budget.eligibility(item).allowed:
            break
        result, valid = engine.fault_read_attempt(item, route, original, offset, count)
        if not valid:
            if not separate_read_gap(engine, item, result, offset, count):
                return False
            continue
        accept_replacement(engine, result, target, scope.mode)
        accepted += count
    return retain_read_gap(engine, item, route, start, length, accepted)


def retain_read_gap(engine, item, route, start, length, accepted):
    if not engine.recovery.settled_read_observations(route, engine.evidence.target, item.sources):
        return False
    return _continue_after_gap(engine, item, route, start, length, accepted)


def _continue_after_gap(engine, item, route, start, length, accepted):
    """Retain a settled original range without crediting any missing bytes."""
    if (item.epoch != engine.evidence.target.epoch or item.writes or engine.runner.active is not None
            or engine.runner.firmware_actor or engine.runner.blocked_reason or engine.runner.stop_reason
            or engine.runner.quit_confirmed or engine.ui.audit_failed or engine._topology_pending):
        return False
    original = engine.evidence.source(route.original_command, successful=False)
    scope = surface_recovery.extent(original["argv"], engine.device.logical)
    end = scope.offset + scope.length
    if (scope.mode not in ("read", "compare") or scope.mode != engine.active_step.key
            or scope.endpoint != engine.target() or not scope.offset <= start
            or length <= 0 or start + length > end or engine.ui.output_failed or engine.ui.log_failed):
        return False
    generation = engine.evidence.generation
    if not gap_current(engine, item, generation, scope):
        return False
    probes = ()
    if accepted and item.trend == "relapse" and not item.linked:
        probes = investigate_relapse(engine, item, route, start, length)
        if probes and (not engine.recovery.settled_read_observations(route, engine.evidence.target, item.sources)
                       or not gap_current(engine, item, generation, scope)):
            return False
    engine._retained_reads[route.original_command] = (item.epoch, generation, end, scope.mode)
    credited = engine.checkpoint_credit(scope.mode, scope.offset, scope.length)
    label = "Comparison" if scope.mode == "compare" else "Read"
    message = "%s checkpoint %d through %d has %d unverified bytes" % (label, scope.offset, end - 1, scope.length - credited)
    message += "; suspect range %d through %d" % (start, start + length - 1) if accepted else "; no sibling earned coverage"
    if probes:
        message += "; fault recurred, %d of %d smaller probes succeeded without closing the gap" % (sum(probes), len(probes))
    review = {}
    if not item.linked and (accepted or scope.length == engine.device.logical) and item.rounds == len(item.sources):
        code, message = engine.evidence.retain_read_dispute(route.original_command, start, length, item.sources, message)
        if code:
            review = dict(reason_code=code, origin=route.original_command, attempts=list(item.sources),
                          generation=generation, pending_wakes=[], actor="settled",
                          alternatives={"split": "logical-block" if code == "logical-block" else "observed",
                                        "repeat": "no-new-evidence", "different-reader": "outside-bound-method",
                                        "correction": "no-isolated-medium-proof", "alternate-path": "external"},
                          confidence="candidate range only")
    engine.outcome.limitations.append(message)
    if review:
        action = "Complete remaining checks, then isolate the drive and controller path before retesting"
    elif end < engine.device.size:
        action = "Continue independent approved comparisons" if scope.mode == "compare" else "Continue independent approved reads"
    else:
        action = "Check remaining permitted work and final health"
    engine.incident_notice(item, "unresolved", message, next_action=action, **review)
    return True


def gap_current(engine, item, generation, scope):
    """Recheck the original target and generation before allowing more work."""
    engine.gate()
    engine.kernel_evidence()
    if (item.epoch != engine.evidence.target.epoch or generation != engine.evidence.generation
            or engine.outcome.path_fault or engine.outcome.media_failed or engine.outcome.stopped_unsafe
            or not engine.runner.simulated and getattr(engine, "_kernel_observation", None) is None):
        return False
    if scope.mode == "compare" and not engine.expected_zero_current(scope.offset, scope.length):
        return False
    return True


def investigate_relapse(engine, item, route, start, length):
    """Ask a different question after outside work. Never grant coverage."""
    pieces = pending_work.split_read(start, length, engine.device.logical)
    budget = engine.fault_budget
    if (not pieces or item.rounds + len(pieces) > budget.round_limit(item)
            or item.subrequests + len(pieces) > incidents.MAX_SUBREQUESTS
            or not budget.eligibility(item).allowed):
        return ()
    for argv in route.attempted_argv:
        prior = surface_recovery.extent(argv, engine.device.logical)
        if (prior.offset, prior.length) in pieces:
            return ()
    original = engine.runner.terminal_source(route.original_command)
    engine.incident_notice(item, "deferred", "Read fault recurred after a clean observation",
                         subdivisions=pieces, trend=item.trend,
                         next_action="Check smaller ranges without granting coverage")
    _, answers = probe_partition(engine, item, route, original, pieces, ReadObservations())
    return answers


def probe_partition(engine, item, route, original, pieces, observations):
    """Ask the same strictly descending questions on either recovery path.

    Only the deferred sequence may use a complete partition to schedule
    fresh whole-range validation. No diagnostic leaf supplies coverage.
    """
    pending = list(pieces)
    answers = []
    covered = True
    while pending:
        if not engine.fault_budget.eligibility(item).allowed:
            return None, tuple(answers)
        offset, count = pending.pop(0)
        result, valid = engine.fault_read_attempt(item, route, original, offset, count)
        answers.append(valid)
        generation = engine.evidence.generation
        engine.ui.event("incident.subdivision", {"id": item.identifier, "trend": item.trend,
            "source": result.provenance.command_id, "range_start": offset,
            "range_bytes": count, "exact": valid, "generation": generation}, "debug")
        if valid:
            observations.probes.append(result)
            continue
        observations.branch_failures.append(result)
        children = pending_work.split_read(offset, count, engine.device.logical)
        if not children or not engine.fault_budget.refine_read(
                item, result.provenance.command_id, offset, count, engine.device.logical):
            covered = False
            continue
        engine.incident_notice(item, "deferred", "Inspect both halves of the failed probe",
            origin=result.provenance.command_id, subdivisions=children, generation=generation)
        pending[:0] = children
    return covered, tuple(answers)


def check_suspect_range(engine, item, route, original, recipe, separation=""):
    """Retain each first observation, including a failed delayed challenge."""
    start, length = recipe.ranges[0]
    number = len(item.windows)
    engine.ui.event("incident.window-planned", {"id": item.identifier, "number": number,
        "recipe": dataclasses.asdict(recipe), "separation": separation}, "debug")
    result, valid = engine.fault_read_attempt(item, route, original, start, length)
    sample = incidents.Sample(0, 0, result.provenance.command_id, "exact" if valid else "error")
    window = incidents.Window(recipe, number, (sample,), separation)
    item.windows.append(window)
    item.trend = item.observed_trend(disqualified=engine.outcome.media_failed)
    engine.ui.event("incident.window-observed", {"id": item.identifier, "number": number,
        "sample": dataclasses.asdict(sample), "counts": incidents.exposure_counts(window),
        "trend": item.trend}, "debug")
    return result, valid


def accept_replacement(engine, result, target, mode):
    scope = surface_recovery.extent(result.argv, engine.device.logical)
    if mode == "compare":
        engine.record_range("compare", scope.offset, scope.length, result, target)
    engine.record_range("read", scope.offset, scope.length, result, target)
    engine._stage_sources.append(result)


def deferred_validation(engine, item, route, original, recipe, plan, observations):
    """Change the question once after two failed exact confirmations.

    Outside reads immediately earn only their own intervals. Neither half
    of a diagnostic split can stand in for a whole-window confirmation.
    A failed probe still leaves the reserved independent work reachable.
    """
    mode = recipe.mode
    start, length = recipe.ranges[0]
    engine.incident_notice(item, "deferred", "Verify independent bytes before returning to the gap",
                         schedule=dataclasses.asdict(plan), generation=recipe.generation,
                         origin=original.provenance.command_id, due_after="advance-and-revalidate")
    result, valid = engine.fault_read_attempt(item, route, original, *plan.advance)
    if not valid:
        engine.incident_notice(item, "unresolved", "Independent read failed before the deferred check")
        # The reserved control remains useful, but can no longer close
        # this incident. No subdivision or stable streak has been proved.
        return separate_read_gap(engine, item, result, *plan.advance)
    accept_replacement(engine, result, recipe.path, mode)
    observations.accepted.append(result)
    engine.gate()
    engine.kernel_evidence()
    if (item.epoch != engine.evidence.target.epoch or recipe.generation != engine.evidence.generation
            or engine.outcome.path_fault or engine.outcome.media_failed or engine.outcome.stopped_unsafe
            or not engine.runner.simulated and getattr(engine, "_kernel_observation", None) is None):
        engine.incident_notice(item, "unresolved", "Path or generation changed before deferred validation")
        return False
    covered, _ = probe_partition(engine, item, route, original, plan.subdivisions, observations)
    if covered is None:
        return False
    if covered:
        for _ in range(incidents.STABILITY):
            if not engine.fault_budget.eligibility(item).allowed:
                return False
            result, valid = check_suspect_range(engine, item, route, original, recipe)
            if not valid:
                break
            observations.stable.append(result)
    return True


def recover(engine, original, finding, target):
    """Re-prove a settled read failure without inferring a media defect."""
    if (not engine.active_step or engine.active_step.key not in ("read", "compare")
            or target != engine.target() or not engine.base_config.approved_plan_digest
            or engine._topology_pending or engine.partition is not None
            or engine.outcome.stopped_unsafe or engine.outcome.media_failed or engine.outcome.path_fault
            or not surface_recovery.incident_read_eligible(original, engine.device.logical, engine.runner)):
        return False
    engine.evidence.source(original, successful=False)
    scope = surface_recovery.extent(original.argv, engine.device.logical)
    if (scope.endpoint != target or scope.offset + scope.length > engine.device.size
            or scope.mode != engine.active_step.key):
        return False
    if scope.mode == "compare" and not engine.expected_zero_current(scope.offset, scope.length):
        engine.outcome.diagnostic_notes.append("Expected zero data is no longer backed by current persisted write evidence; comparison held")
        return False
    candidate = surface_recovery.fault_window(original, engine.device.logical)
    if candidate is None and original.argv[0] == "fio" and command_output.valid_short_read(original, scope.length):
        # Probe around the reported count. It grants neither localization
        # nor coverage, and never supplies a corrective write address.
        _, count, _ = command_output.fio_job_counts(command_output.parse_fio_result(original))
        offset = count // engine.device.logical * engine.device.logical
        candidate = (scope.offset + offset, min(scope.length - offset,
            max(1, surface_recovery.DIAGNOSTIC_BYTES // engine.device.logical) * engine.device.logical),
            "candidate near short transfer boundary")
    start, length, _ = candidate or (scope.offset, scope.length, "unlocalized full request")
    engine.evidence.dispute_read(start, length, original)
    item = engine.fault_budget.incident(engine.evidence.target.epoch, start, length, engine.device.size)
    engine._incident_origins.add(original.provenance.command_id)
    route = engine.recovery.route("fault-observation", original, engine.evidence.target.epoch,
         "Investigate the settled failed read with bounded exact observations; no new write is authorized")
    if route.kind != "fault-observation":
        return False
    with engine.fault_budget.investigation(item):
        route.deadline_monotonic = time.monotonic() + engine.fault_budget.remaining(item)
        choice = engine.fault_budget.eligibility(item)
        if not choice.allowed:
            engine.incident_notice(item, "unresolved", choice.reason, reason_code=choice.reason_code)
            # A limit can forbid every diagnostic. It never approves a
            # retry, and it need not suppress the next initial checkpoint.
            return (choice.reason_code in
                    ("round-limit", "region-limit", "deadline", "request-limit")
                    and engine.recovery.unstarted_read_observations(route, engine.evidence.target, original)
                    and _continue_after_gap(engine, item, route, start, length, False))
        try:
            engine.recovery.authorize(route)
        except dispatch.RecoveryDenied:
            return False
        engine.incident_notice(item, "diagnosing", "Original read failed; current drive and path cause unresolved",
                             causes=command_contracts.command_failure_causes(original))
        engine.kernel_evidence()
        if engine.outcome.path_fault or engine.outcome.media_failed or engine.outcome.stopped_unsafe:
            return False
        engine.gate()
        pre_health = getattr(engine.probe, "last_smart_result", None)
        if pre_health is None:
            return False
        recipe = incidents.Exposure(engine.evidence.target.epoch, scope.endpoint, engine.evidence.generation,
            scope.mode, original.argv[0], "simulated" if engine.runner.simulated else "unmeasured",
            engine.device.logical, ((start, length),))
        observations = ReadObservations()
        accepted, stable = observations.accepted, observations.stable
        failed = observations.failed
        while len(stable) < incidents.STABILITY and engine.fault_budget.eligibility(item).allowed:
            result, valid = check_suspect_range(engine, item, route, original, recipe)
            if not valid:
                if item.trend == "relapse":
                    engine.incident_notice(item, "unresolved", "Read relapsed after a clean observation")
                    return continue_read_holes(engine, item, route, original, scope, start, length, target)
                failed.append(result)
                stable.clear()
                if len(failed) >= 2:
                    break
            else:
                stable.append(result)
        remainder = ((scope.offset, start - scope.offset),
                     (start + length, scope.offset + scope.length - start - length))
        if len(stable) < incidents.STABILITY:
            from . import local_remedy
            if local_remedy.try_remedy(engine, item, route, original, finding, failed, target, pre_health):
                return True
            plan = pending_work.deferred_read(scope.offset, scope.length, start, length, engine.device.logical)
            # Never turn a corrective attempt or an extra medium diagnosis
            # into a generic read recovery. Keep explicitly selected limits.
            if (plan is None or len(failed) != 2 or item.writes or item.rounds != len(failed)
                    or item.trend != "persistent" or engine.outcome.path_fault or engine.outcome.media_failed
                    or engine.outcome.stopped_unsafe or engine.fault_budget.limits["fault_rounds"] - item.rounds
                        < len(plan.subdivisions) + incidents.STABILITY + 3):
                engine.incident_notice(item, "unresolved", "No eligible independent verification sequence remains")
                return continue_read_holes(engine, item, route, original, scope, start, length, target)
            if not deferred_validation(engine, item, route, original, recipe, plan, observations):
                return False
            remainder = (plan.control,)
        # Reserve a disjoint receipt between the last confirmation and
        # challenge even when subdivision failed and the gap must remain.
        for s, n in remainder:
            if n <= 0:
                continue
            if not engine.fault_budget.eligibility(item).allowed:
                return retain_read_gap(engine, item, route, start, length, bool(accepted))
            result, valid = engine.fault_read_attempt(item, route, original, s, n)
            if not valid:
                engine.incident_notice(item, "unresolved", "An independent remainder could not be verified")
                if not separate_read_gap(engine, item, result, s, n):
                    return False
                stable.clear()
                continue
            accept_replacement(engine, result, target, scope.mode)
            accepted.append(result)
        if len(stable) < incidents.STABILITY:
            engine.incident_notice(item, "unresolved", "Independent validation did not establish stability")
            return retain_read_gap(engine, item, route, start, length, bool(accepted))
        if not accepted or not engine.fault_budget.eligibility(item).allowed:
            engine.incident_notice(item, "unresolved", "No independent challenge control or remaining allowance")
            return retain_read_gap(engine, item, route, start, length, bool(accepted))
        separator = accepted[-1].provenance.command_id
        result, valid = check_suspect_range(engine, item, route, original, recipe, separator)
        if not valid or item.trend != "stable-candidate":
            engine.incident_notice(item, "unresolved", "Later verification did not establish sustained recovery")
            return retain_read_gap(engine, item, route, start, length, bool(accepted))
        accepted.append(result)
        engine.gate()
        post_health = getattr(engine.probe, "last_smart_result", None)
        engine.kernel_evidence()
        kernel = getattr(engine, "_kernel_observation", None)
        if (engine.outcome.path_fault or engine.outcome.media_failed or engine.outcome.stopped_unsafe
                or post_health is None or engine.fault_budget.remaining(item) <= 0
                or recipe.generation != engine.evidence.generation
                or item.epoch != engine.evidence.target.epoch
                or not engine.runner.simulated and kernel is None):
            engine.incident_notice(item, "unresolved", "Current health, path or collection evidence does not permit closure")
            return False
        earlier = {command for command, (epoch, generation, end, mode) in engine._retained_reads.items()
                   if mode == scope.mode and epoch == item.epoch and generation == recipe.generation and end <= scope.offset}
        decision = pending_work.read_challenge(scope.mode, item.epoch,
            (f for f in engine.open_findings() if f["id"] != finding["id"]), earlier)
        if decision.action == "retain-gap":
            # The clean challenge cannot close a separate target finding.
            # Never credit its window or use it to justify a correction.
            engine.incident_notice(item, "unresolved",
                "Other read evidence remains open after successful rereads",
                findings=decision.reasons, range_start=start, range_bytes=length)
            return retain_read_gap(engine, item, route, start, length, bool(accepted))
        if decision.action != "validate":
            engine.incident_notice(item, "unresolved", "Other evidence prevents read recovery",
                                 findings=decision.reasons)
            return False
        engine._stage_sources = [r for r in engine._stage_sources if r is not original]
        accept_replacement(engine, result, target, scope.mode)
        evidence = {"remedy": "incident-read-recovery", "incident_id": item.identifier,
                    "separation_id": separator, "challenge_id": result.provenance.command_id,
                    "prior_failure_ids": [r.provenance.command_id for r in failed],
                    "subdivision_ids": [r.provenance.command_id for r in observations.probes],
                    "failed_subdivision_ids": [r.provenance.command_id for r in observations.branch_failures],
                    "stable_ids": [r.provenance.command_id for r in stable],
                    "accepted_ids": [r.provenance.command_id for r in accepted],
                    "health_ids": [pre_health.provenance.command_id, post_health.provenance.command_id],
                    "kernel_id": kernel.provenance.command_id if kernel else "",
                    "range_start": start, "range_bytes": length}
        engine.resolve_finding(finding, "Three exact confirmations, an independent control and a later challenge proved the full read range; original fault retained",
                             evidence)
        engine.incident_notice(item, "recovered", "Stable exact read and restored coverage verified; continuing original procedure")
        return True
