"""Conditional, single-block correction inside a reviewed ordinary read plan.

The native medium request establishes an exposed logical interval, not a
physical root cause or firmware remapping. An unsuccessful correction retains
its original incident and incomplete evidence. No cross-invocation authority.
"""
import dataclasses

from . import command_builders, command_contracts, disk_health, health_observation
from . import job_history, plan_model, result_model, runtime_errors, storage_state, surface_recovery
from . import completion_checks


REMEDY = "incident-local-remedy"
MATERIAL = frozenset(("connection", "media", "path-or-media", "kernel-attribution",
                      "diagnostic-capability", "temperature", "firmware-temperature", "existing-operation"))


def need(condition, reason):
    if not condition:
        raise runtime_errors.CheckError("Local correction: " + reason)


def source_id(source):
    return source.provenance.command_id


def source(ledger, identifier, successful=True, since=None):
    result = ledger.runner.terminal_source(identifier)
    need(result is not None, "retained terminal result unavailable")
    record = ledger.source(result, successful=successful, since=since)
    need(record["complete"] and record["actor_state"] == "terminated" and not record["cleanup_causes"],
         "worker/observation settlement not established")
    return result, record


def history_for(ledger, digest=None):
    history = getattr(ledger.runner, "job_history", None)
    need(isinstance(history, job_history.JobHistory) and history.runner is ledger.runner and
         history.enabled and not history.closed and history.target_epoch == ledger.target.epoch and
         (digest is None or history.approved_plan_digest == digest),
         "required independent job history not active and bound to this review")
    need(not history.commands and not history.local_actors, "required job history reports outstanding activity")
    return history


def health(ledger, device, observation):
    record = ledger.source(observation, successful=True)
    argv = observation.argv
    need(command_builders.recovery_health_query(argv, device.protocol, (device.path,)),
         "health source does not belong to the parent device")
    obj = disk_health.smart_response(observation)
    disk_health.validate_smart_binding(device, obj)
    sample = health_observation.decode_health(obj)
    need(sample.get("passed") is True and not sample.get("invalid") and
         disk_health.selftest_state(obj, device.protocol)[0] is False,
         "fresh successful health and idle state are not established")
    if device.protocol == "ata":
        need(all(health_observation.ata_counter_known(sample, key)
                 for key in ("5", "197", "198", "199")), "required ATA media/path roles unknown")
    elif device.protocol == "scsi":
        need(all(type(sample.get("scsi_uncorrected_" + key)) is int
                 for key in ("read", "write", "verify")), "required SCSI media roles unknown")
    else:
        need(False, "unsupported health protocol for this correction route")
    need(not any(disk_health.absolute_health(sample)), "adverse or limited current health")
    return sample, record


def groups(ledger, device, kernel, endpoint):
    """Re-decode an actual retained cursor-bounded journal result."""
    ledger.source(kernel, successful=True)
    argv = kernel.argv
    need(len(argv) == 7 and argv[:2] == ["journalctl", "--dmesg"] and
         argv[2].startswith("--boot=") and argv[3].startswith("--after-cursor=") and
         argv[4:] == ["--no-pager", "-o", "json"] and not kernel.stderr.strip(),
         "complete structured boot/cursor kernel evidence required")
    boot = argv[2].split("=", 1)[1]
    records, gaps = storage_state.kernel_records(kernel.stdout, boot, None, True)
    need(not gaps, "structured kernel evidence incomplete")
    observations = list(ledger.runner.observations)
    if ledger.runner.simulated and kernel.provenance.simulated:
        # Simulation fixtures may model the native intervals; they remain
        # synthetic observations for presentation and all physical claims.
        observations = [dict(row, kind="captured") for row in observations
                        if row["provenance"]["simulated"]]
    decoded = storage_state.scsi_media_incidents(records, device, observations, boot,
                                                ledger.target.epoch, endpoint)
    return [(dataclasses.asdict(group), [records[i] for i in group.indices]) for group in decoded]


def current_medium(group, records, start, length, failed_ids, exact=False):
    request_start, request_length, reported = (group.get(k) for k in
        ("request_start", "request_bytes", "reported_byte"))
    if (group.get("attribution") != "command-interval-candidate" or
            group.get("command_id") not in failed_ids or tuple(group.get("causes", ())) != ("media",) or
            group.get("direction") != "read" or
            type(request_start) is not int or type(request_length) is not int or type(reported) is not int or
            not request_start <= start < start + length <= request_start + request_length or
            not start <= reported < start + length or
            exact and (request_start, request_length) != (start, length)):
        return False
    messages = "\n".join(row["message"] for row in records)
    return ("Sense Key : Medium Error [current]" in messages and
            "Add. Sense: Unrecovered read error" in messages and
            "FAILED Result: hostbyte=DID_OK driverbyte=DRIVER_OK" in messages)


def media_set(ledger, device, kernel, target, start, length, original_id, exact_id,
              failed_ids, finding_ids):
    decoded = groups(ledger, device, kernel, target)
    candidates = [(group, rows) for group, rows in decoded
                  if current_medium(group, rows, start, length, failed_ids, exact=group.get("command_id") == exact_id)]
    need({group["command_id"] for group, _rows in candidates} == set(failed_ids),
         "not every independently failed request has the same complete owned medium observation")
    need(original_id in failed_ids and exact_id in failed_ids and original_id != exact_id,
         "initial incident and separate precise reproduction must be attributable")
    matched = {}
    for finding in ledger._findings:
        if finding["id"] not in finding_ids:
            continue
        if finding["category"] != "media":
            continue
        evidence = finding["evidence"]
        selected = [(group, rows) for group, rows in candidates if all(evidence.get(key) == value
                    for key, value in group.items()) and evidence.get("records") == rows]
        need(len(selected) == 1, "media finding is not independently reproduced by the owned kernel capture")
        matched[finding["id"]] = selected[0][0]["command_id"]
    need(set(matched.values()) == set(failed_ids), "same-request media findings missing")
    # No independently reported fault elsewhere may be silenced by this repair.
    need(len(candidates) == len(decoded), "another current medium request is unresolved")
    need(len(matched) == len(candidates), "duplicate or missing media findings")
    return matched


def failed_range(ledger, command, endpoint, start, length, exact=False):
    record = ledger.source(command, successful=False)
    native = surface_recovery.checked_extent(command.argv, ledger.target.logical)
    need(command.returncode > 0 and record["complete"] and record["actor_state"] == "terminated" and
         not record["cleanup_causes"] and surface_recovery.incident_read_eligible(command, ledger.target.logical) and
         set(command_contracts.command_failure_causes(command)) == {"path-or-media"} and
         native is not None and native.mode == "read" and native.endpoint == endpoint and
         native.offset <= start < start + length <= native.offset + native.length,
         "failed native command is not an owned settled generic read of this interval")
    if exact:
        need((native.offset, native.length) == (start, length), "separate reproduction does not isolate the precise range")
    return native, record


@dataclasses.dataclass(frozen=True)
class Authority:
    incident_id: str
    plan_digest: str
    original_id: str
    exact_id: str
    failed_ids: tuple
    finding_ids: tuple
    kernel_id: str
    health_id: str
    target_epoch: str
    start: int
    length: int
    argv: tuple
    job_id: str


def active_envelope(engine):
    cfg = engine.base_config
    need(engine.active_step is not None and engine.active_step.key == "read" and
         cfg.approved_plan_digest and cfg.allow_destructive and cfg.audited and cfg.job_check == "yes" and
         not engine._topology_pending and engine.partition is None and engine._plans_mutation and
         engine.config.recovery == "auto" and not engine.config.preserve_data,
         "no deliberate ordinary destructive Start/auto read authority")
    plan_model.validate_approved_plan(engine.device, cfg, engine.policy, engine.plan)
    envelope = plan_model.local_remedy_envelope(engine.device, cfg, engine.policy, engine.plan)
    need(envelope is not None and "teardown" in engine.outcome.completed and "tail" in engine.outcome.completed and
         "prepare" in engine.outcome.completed and "filesystem" in engine.outcome.completed and
         "front" in engine.outcome.completed, "reviewed expendable parent and verified cleanup required")
    history = history_for(engine.evidence, cfg.approved_plan_digest)
    need(history.conditional_envelope == envelope, "job record did not retain this reviewed conditional effect")
    need(not (engine.outcome.stopped_unsafe or engine.outcome.path_fault or engine.outcome.media_failed or
              engine.outcome.thermal_fault), "independent unsafe, health or path evidence")
    return envelope, history


def guard(engine):
    envelope, history = active_envelope(engine)
    current = engine.gate()
    # The reviewed read is now a possible *write*; newly acquired telemetry
    # gaps, children or signatures cannot be treated as ordinary read limits.
    need(not current.children and not current.mounts and not current.holders and
         current.usage_checked and current.signature_probe_complete and not current.storage_signatures and
         current.selftest_active is False and not current.telemetry_limitations and not current.diagnostic_gap and not current.readonly and
         current.physical == engine.device.physical and current.block_geometry == engine.device.block_geometry,
         "fresh parent custody/telemetry/geometry differs")
    need(not plan_model.operation_gate_reasons(current, engine.base_config, "read"), "current read procedure disallowed")
    fresh, current_policy = current, plan_model.derive_policy(current, engine.base_config)
    need(plan_model.local_remedy_envelope(fresh, engine.base_config, current_policy, engine.plan) == envelope,
         "current conditional effect capability or policy differs from review")
    history.checkpoint()
    return envelope, history


def correction_checks(engine, item, original, target, start, length, *, charged=False):
    """Reject a known proof deficit before issuing an irreversible effect."""
    device = engine.device
    native = surface_recovery.extent(original.argv, device.logical)
    siblings = tuple((lo, count) for lo, count in (
        (native.offset, start - native.offset),
        (start + length, native.offset + native.length - start - length)) if count)
    need(engine.fault_budget.can_finish_correction(item, len(siblings), charged=charged),
         "insufficient remaining allowance or independent read space for correction and verification")
    for lo, count in ((start, length), *siblings):
        surface_recovery.incident_subread(original.argv, device.logical, lo, count)
    barriers = command_builders.flush_commands(device, target, target)
    completion_checks.validate_barrier_commands(
        barriers, {"endpoint": target, "parent_endpoint": target}, engine.evidence.target)
    for argv in barriers:
        command_contracts.validate_command_contract(argv)
    compares = command_builders.fio_commands(device, target, start, length, "compare", engine.config)
    need(len(compares) == 1 and compares[0][1] == length, "exact independent compare backend unavailable")
    compare = surface_recovery.checked_extent(compares[0][0], device.logical)
    need(compare and (compare.mode, compare.endpoint, compare.offset, compare.length) ==
         ("compare", target, start, length), "comparison differs from the isolated block")
    return barriers, compares[0][0], siblings


def validate_effect(engine, argv, authority):
    """Only the currently minted one-use exact command may cross read's effect cap."""
    need(isinstance(authority, Authority) and getattr(engine, "_local_remedy_authority", None) is authority,
         "conditional write lacks code-owned one-use authority")
    envelope, history = guard(engine)
    need(history.job_id == authority.job_id and engine.evidence.target.epoch == authority.target_epoch and
         authority.plan_digest == engine.base_config.approved_plan_digest and
         authority.length == envelope["physical_bytes"] and authority.start % authority.length == 0 and
         0 <= authority.start < authority.start + authority.length <= engine.device.size and
         tuple(argv) == authority.argv and argv == command_builders.zero_range_command(
             engine.device, engine.target(), authority.start, authority.length),
         "command/effect exceeds the reviewed precise scope")
    need(history.local_authorities.get(authority.incident_id) == dataclasses.asdict(authority),
         "durable local authority was not recorded before launch")
    # Recheck the actual retained proofs here, not merely the private token
    # that proposed them. A fabricated/copy-only intent is not a dispatch permit.
    ledger = engine.evidence
    original, original_record = source(ledger, authority.original_id, False)
    failed_range(ledger, original, engine.target(), authority.start, authority.length)
    exact, _ = source(ledger, authority.exact_id, False, original_record["provenance"]["finished_monotonic"])
    failed_range(ledger, exact, engine.target(), authority.start, authority.length, exact=True)
    receipt = exact.dispatch_receipt
    route = next((r for r in engine.recovery.routes.values() if r.identifier == exact.recovery_route_id), None)
    need(route is not None and route.kind == "fault-observation" and route.original_command == authority.original_id and
         receipt is not None and receipt.settled and exact.recovery_owner_id == engine.recovery.identifier and
         engine.recovery.dispatch_receipts.get(receipt.reservation_id) == receipt,
         "precise reproduction has no independently settled same-effect diagnostic receipt")
    for identifier in authority.failed_ids:
        failed, _ = source(ledger, identifier, False)
        failed_range(ledger, failed, engine.target(), authority.start, authority.length, exact=identifier == authority.exact_id)
    kernel, kernel_record = source(ledger, authority.kernel_id, since=exact.provenance.finished_monotonic)
    media_set(ledger, engine.device, kernel, engine.target(), authority.start, authority.length,
              authority.original_id, authority.exact_id, authority.failed_ids, authority.finding_ids)
    baseline, _ = source(ledger, authority.health_id, since=kernel_record["provenance"]["finished_monotonic"])
    previous, _ = health(ledger, engine.device, baseline)
    engine.kernel_evidence()
    latest = engine._kernel_observation
    need(latest is not None and not (engine.outcome.path_fault or engine.outcome.media_failed or engine.outcome.stopped_unsafe),
         "current kernel/path evidence no longer permits correction")
    media_set(ledger, engine.device, latest, engine.target(), authority.start, authority.length,
              authority.original_id, authority.exact_id, authority.failed_ids, authority.finding_ids)
    fresh, _ = health(ledger, engine.device, engine.probe.last_smart_result)
    need(not any(disk_health.compare_health(previous, fresh)),
         "new or incomparable telemetry at conditional launch boundary")
    need(all(row["id"] in authority.finding_ids or row["category"] not in MATERIAL for row in ledger.open_findings()),
         "another unresolved finding blocks local correction")
    item = next((r for r in engine.fault_budget.regions if r.identifier == authority.incident_id), None)
    need(item is not None and item.epoch == authority.target_epoch and
         item.start <= authority.start < authority.start + authority.length <= item.end,
         "correction incident lost or changed")
    correction_checks(engine, item, original, engine.target(), authority.start, authority.length, charged=True)
    engine._local_remedy_authority = None  # consumed even if a launch then fails


def try_remedy(engine, item, route, original, finding, failed, target, pre_health):
    """Return False before any mutation if the strict evidence cannot nominate it."""
    ledger = engine.evidence
    try:
        envelope, history = active_envelope(engine)
        need(item.writes == 0 and engine.fault_budget.eligibility(item, write=True).allowed,
             "conditional write allowance exhausted")
        engine.kernel_evidence()
        initial_kernel = engine._kernel_observation
        need(initial_kernel is not None, "no current owned structured kernel capture")
        failed_ids = {source_id(r) for r in [original] + failed}
        original_id = source_id(original)
        decoded = groups(ledger, engine.device, initial_kernel, target)
        related = [(g, rows) for g, rows in decoded if g.get("command_id") == original_id]
        need(len(related) == 1, "initial failure has no unique attributed medium request")
        reported = related[0][0].get("reported_byte")
        length = envelope["physical_bytes"]
        need(type(reported) is int and reported >= 0, "current request has no uniquely associated reported byte")
        start = reported // length * length
        candidate = surface_recovery.fault_window(original, engine.device.logical)
        # A native CDB may cover much more than one physical block. Its
        # uniquely associated sector can nominate a block *within* the
        # original candidate, but never authorizes writing it without the
        # independent exact failed request/medium observation below.
        need(0 <= start < start + length <= engine.device.size and
             candidate is not None and candidate[0] <= start < start + length <= candidate[0] + candidate[1] and
             item.start <= start < start + length <= item.end and current_medium(*related[0], start, length, {original_id}),
             "kernel request/independent candidate does not nominate one precise aligned physical-sized interval")
        for result in [original] + failed:
            failed_range(ledger, result, target, start, length)
        # An initial failed broad read is not sufficient. Independently fail
        # the exact isolated region and collect its own current medium sense.
        reproduced, valid = engine.fault_read_attempt(item, route, original, start, length)
        need(not valid, "precise re-read did not reproduce failure; no local write justified")
        failed_range(ledger, reproduced, target, start, length, exact=True)
        failed_ids.add(source_id(reproduced))
        engine.kernel_evidence()
        kernel = engine._kernel_observation
        need(kernel is not None, "isolated failure lacks a captured kernel observation")
        finding_ids = {finding["id"]}
        for row in engine.outcome.findings:
            if row["state"] not in ledger.CLOSED_STATES and row is not finding:
                if row["category"] == "media" and row["evidence"].get("command_id") in failed_ids:
                    finding_ids.add(row["id"])
                elif row["category"] in MATERIAL:
                    need(False, "another unresolved media/path/diagnostic finding")
        media_set(ledger, engine.device, kernel, target, start, length, original_id,
                  source_id(reproduced), failed_ids, finding_ids)
        guard(engine)
        fresh_health = engine.probe.last_smart_result
        old, _ = health(ledger, engine.device, pre_health)
        fresh, _ = health(ledger, engine.device, fresh_health)
        need(not any(disk_health.compare_health(old, fresh)), "health changed before correction")
        need(engine.fault_budget.eligibility(item, write=True).allowed, "write allowance lost before dispatch")
        flushes, comparison, siblings = correction_checks(engine, item, original, target, start, length)
    except runtime_errors.CheckError as exc:
        engine.incident_notice(item, "unresolved", str(exc))
        return False

    authority = Authority(item.identifier, engine.base_config.approved_plan_digest,
                          original_id, source_id(reproduced), tuple(sorted(failed_ids)),
                          tuple(sorted(finding_ids)), source_id(kernel), source_id(fresh_health),
                          ledger.target.epoch, start, length,
                          tuple(command_builders.zero_range_command(engine.device, target, start, length)),
                          history.job_id)
    # The independently backed journal acknowledges the exact conditioned
    # authority before an effect intent or native dispatch may enter.
    history.record_local_authority(dataclasses.asdict(authority))
    engine._local_remedy_authority = authority
    engine.fault_budget.charge(item, write=True)
    engine.incident_notice(item, "correcting", "One attributed aligned logical region; reviewed zero write and persistence/verification",
                           correction_start=start, correction_bytes=length)
    write = engine.required(list(authority.argv), timeout=engine.fault_budget.request(item, 120),
                            local_authority=authority)
    write_proof = engine.record_range("write", start, length, write, target)
    barriers = []
    for argv in flushes:
        guard(engine)
        barriers.append(engine.required(argv, timeout=engine.fault_budget.request(item, 120)))
    engine.record_range("persist", start, length, barriers, target, dependencies=(write_proof["id"],))
    guard(engine)
    compare = engine.required(comparison, timeout=engine.fault_budget.request(item, 120))
    engine.record_range("compare", start, length, compare, target)
    stable, accepted = [], []
    for _ in range(2):
        result, valid = engine.fault_read_attempt(item, route, original, start, length)
        need(valid, "post-correction stability read was unsuccessful")
        stable.append(result)
    for lo, count in siblings:
        result, valid = engine.fault_read_attempt(item, route, original, lo, count)
        need(valid, "remaining original request could not be independently proved")
        accepted.append(result)
    result, valid = engine.fault_read_attempt(item, route, original, start, length)
    need(valid, "later exact stability check failed")
    stable.append(result)
    accepted.append(result)
    guard(engine)
    post_health = engine.probe.last_smart_result
    engine.kernel_evidence()
    post_kernel = engine._kernel_observation
    need(post_kernel is not None and not (engine.outcome.path_fault or engine.outcome.media_failed or engine.outcome.stopped_unsafe),
         "post-correction kernel/health/custody evidence unresolved")
    after, _ = health(ledger, engine.device, post_health)
    need(not any(disk_health.compare_health(fresh, after)), "health or counter change after correction")
    media_set(ledger, engine.device, post_kernel, target, start, length, original_id,
              source_id(reproduced), failed_ids, finding_ids)
    for result in accepted:
        observed = surface_recovery.extent(result.argv, engine.device.logical)
        engine.record_range("read", observed.offset, observed.length, result, target)
        engine._stage_sources.append(result)
    proof = {"remedy": REMEDY, "incident_id": item.identifier,
             "authority": dataclasses.asdict(authority), "write_id": source_id(write),
             "barrier_ids": [source_id(r) for r in barriers], "compare_id": source_id(compare),
             "stable_ids": [source_id(r) for r in stable], "accepted_ids": [source_id(r) for r in accepted],
             "post_health_id": source_id(post_health), "post_kernel_id": source_id(post_kernel),
             "range_start": start, "range_bytes": length}
    # Verify every finding first, then close exactly those retaining each
    # original event; no other finding can borrow this proof.
    chosen = [row for row in engine.outcome.findings if row["id"] in finding_ids]
    for row in chosen:
        validate_closure(ledger, ledger._owned_finding(row), "resolved", proof)
    for row in chosen:
        engine.resolve_finding(row, "Authorized local logical overwrite, both barriers, independent zero comparison, three distinct stable reads and complete original read coverage verified; no remapping claim", proof)
    engine.outcome.final_state = "unpartitioned; authorized local zero correction verified at byte %d (%d bytes); not sanitized" % (start, length)
    engine.incident_notice(item, "remediated", "Localized correction and complete read coverage verified; original incident preserved",
                           correction_start=start, correction_bytes=length)
    history.checkpoint()
    return True


def validate_read_stage_mutation_proof(ledger, kind, start, length, sources):
    """A read stage cannot gain write/persist/compare credit by a generic result."""
    history = history_for(ledger)
    authorities = [a for a in history.local_authorities.values()
                   if (a.get("start"), a.get("length")) == (start, length)]
    need(len(authorities) == 1, "read-stage effect lacks a unique durable conditional authorization")
    authority = authorities[0]
    effects = [e for e in ledger._effects if e["step"] == "read" and
               (e["start"], e["end"]) == (start, start+length) and e["argv"] == authority["argv"] and
               e["command_id"]]
    need(len(effects) == 1, "read-stage effect lacks recorded predispatch mutation intent and settled matching write")
    if kind == "write":
        need(len(sources) == 1 and source_id(sources[0]) == effects[0]["command_id"], "unowned write proof")
    else:
        result = ledger.runner.terminal_source(effects[0]["command_id"])
        need(all(r.provenance.started_monotonic >= result.provenance.finished_monotonic for r in sources),
             "read-stage persistence/compare predates the own admitted write")


def validate_closure(ledger, finding, state, proof):
    """Validate *owned* terminal data, persisted authority and exact proofs.

    The closure cannot be obtained with another successful command, a
    candidate window, invented IDs or a historical journal. All receipts
    must belong to the active epoch and latest mutation generation.
    """
    need(state == "resolved" and finding["step"] == "read" and proof.get("remedy") == REMEDY,
         "closure not an eligible read incident")
    dat = proof.get("authority")
    need(isinstance(dat, dict), "conditional authority absent")
    history = history_for(ledger, dat.get("plan_digest"))
    identifier = proof.get("incident_id")
    envelope = history.conditional_envelope
    need(isinstance(envelope, dict) and identifier == dat.get("incident_id") and
         history.local_authorities.get(identifier) == dat and history.job_id == dat.get("job_id") and
         dat.get("target_epoch") == ledger.target.epoch and finding["id"] in dat.get("finding_ids", ()),
         "closure differs from the retained active reviewed conditional intent")
    need(finding["category"] in ("path-or-media", "media"), "another material cause cannot borrow a correction")
    device = history.device
    scope, base, capacity = ledger._obligations.get("read", ({}, -1, 0))
    target = scope.get("endpoint")
    start, length = dat.get("start"), dat.get("length")
    need(base == 0 and capacity == ledger.capacity and scope.get("parent_endpoint") == target and
         type(start) is int and type(length) is int and length == envelope["physical_bytes"] and
         start % length == 0 and 0 <= start < start + length <= capacity and
         (start, length) == (proof.get("range_start"), proof.get("range_bytes")),
         "precise block outside the approved parent obligation")
    original, original_record = source(ledger, dat["original_id"], False)
    native, _ = failed_range(ledger, original, target, start, length)
    exact, _ = source(ledger, dat["exact_id"], False, original_record["provenance"]["finished_monotonic"])
    failed_range(ledger, exact, target, start, length, exact=True)
    for identifier in dat["failed_ids"]:
        failed, _ = source(ledger, identifier, False)
        failed_range(ledger, failed, target, start, length, exact=identifier == dat["exact_id"])
    if finding["category"] == "path-or-media":
        record = ledger.command_record(finding["evidence"])
        need(record["command_id"] == dat["original_id"] and set(finding["evidence"].get("causes", ())) == {"path-or-media"},
             "original finding is not the owned generic read failure")
    kernel, kernel_record = source(ledger, dat["kernel_id"], since=exact.provenance.finished_monotonic)
    media_set(ledger, device, kernel, target, start, length, dat["original_id"], dat["exact_id"],
              dat["failed_ids"], dat["finding_ids"])
    before, before_record = source(ledger, dat["health_id"], since=kernel_record["provenance"]["finished_monotonic"])
    before_health, _ = health(ledger, device, before)

    def proof_row(kind, identifiers, lo, count):
        rows = [row for row in ledger._completions if row["step"] == "read" and row["kind"] == kind and
                row["scope"] == scope and row["source_observation_ids"] == list(identifiers) and
                (row["range_start"], row["range_bytes"]) == (lo, count) and
                ledger._current_fragments.get(row["id"]) == [(lo, lo+count)] and
                row["content_generations"] == ledger._content_generations(lo, count)]
        need(len(rows) == 1, "missing current independently validated " + kind + " interval")
        return rows[0]

    write, write_record = source(ledger, proof.get("write_id"), since=before_record["provenance"]["finished_monotonic"])
    need(tuple(write.argv) == dat.get("argv") and write.argv == command_builders.zero_range_command(device, target, start, length),
         "retained write exceeds one approved zero block")
    effect = ledger._effect_by_command.get(source_id(write))
    need(effect is not None and effect["step"] == "read" and effect["scope"] == scope and
         (effect["start"], effect["end"]) == (start, start+length), "retained write lacks exact effect generation")
    overlapping = [e for e in ledger._effects if e["started"] >= original.provenance.finished_monotonic
                   and ledger._overlap(native.offset, native.length, e)]
    need(overlapping == [effect], "unapproved additional overlapping mutation during correction")
    completion_checks.validate_range_completion("write", start, length, [write], scope, ledger.target, "read")
    wrote = proof_row("write", [source_id(write)], start, length)

    barrier_ids = proof.get("barrier_ids")
    need(isinstance(barrier_ids, list) and len(barrier_ids) == 2 and len(set(barrier_ids)) == 2,
         "two distinct persistence sources required")
    barrier1, _ = source(ledger, barrier_ids[0], since=write.provenance.finished_monotonic)
    barrier2, _ = source(ledger, barrier_ids[1], since=barrier1.provenance.finished_monotonic)
    completion_checks.validate_range_completion("persist", start, length, [barrier1, barrier2], scope, ledger.target, "read")
    persisted = proof_row("persist", barrier_ids, start, length)
    need(persisted["dependencies"] == [wrote["id"]], "persistence does not depend on this exact write")
    compare, _ = source(ledger, proof.get("compare_id"), since=barrier2.provenance.finished_monotonic)
    completion_checks.validate_range_completion("compare", start, length, [compare], scope, ledger.target, "read")
    proof_row("compare", [source_id(compare)], start, length)

    stable_ids, accepted_ids = proof.get("stable_ids"), proof.get("accepted_ids")
    need(isinstance(stable_ids, list) and len(stable_ids) == 3 and len(set(stable_ids)) == 3 and
         isinstance(accepted_ids, list) and len(set(accepted_ids)) == len(accepted_ids) > 1 and
         stable_ids[-1] in accepted_ids and not set(stable_ids[:-1]) & set(accepted_ids),
         "three distinct exact stable reads and independently accepted remainder required")
    controller = ledger.runner.recovery_controller
    def read_receipt(identifier):
        read, record = source(ledger, identifier, since=compare.provenance.finished_monotonic)
        extent = surface_recovery.checked_extent(read.argv, ledger.target.logical)
        need(extent is not None and extent.mode == "read" and extent.endpoint == target and
             read.argv == surface_recovery.incident_subread(original.argv, ledger.target.logical, extent.offset, extent.length),
             "later read differs from the original same-effect command and scope")
        receipt = read.dispatch_receipt
        route = next((r for r in controller.routes.values() if r.identifier == read.recovery_route_id), None)
        need(route is not None and route.kind == "fault-observation" and route.original_command == dat["original_id"] and
             read.recovery_owner_id == controller.identifier and receipt is not None and receipt.settled and
             controller.dispatch_receipts.get(receipt.reservation_id) == receipt,
             "later read lacks an independently settled same-effect dispatch receipt")
        completion_checks.validate_range_completion("read", extent.offset, extent.length, [read], scope, ledger.target, "read")
        return read, extent

    stability = [read_receipt(identifier) for identifier in stable_ids]
    need(all((r.offset, r.length) == (start, length) for _, r in stability) and
         all(a.provenance.finished_monotonic <= b.provenance.started_monotonic
             for (a, _), (b, _) in zip(stability, stability[1:])), "stability reads are not distinct exact sequential checks")
    accepted = [read_receipt(identifier) for identifier in accepted_ids]
    required = [(lo, count) for lo, count in (
        (native.offset, start - native.offset),
        (start + length, native.offset + native.length - start - length)) if count]
    need(required and [(extent.offset, extent.length) for _, extent in accepted] == required + [(start, length)],
         "expected disjoint remainder and final isolated confirmation")
    union = []
    for read, extent in accepted:
        proof_row("read", [source_id(read)], extent.offset, extent.length)
        union = result_model.merge_ranges(union, extent.offset, extent.length, capacity)
    need(union == [(native.offset, native.offset + native.length)] and
         all(stability[1][0].provenance.finished_monotonic <= r.provenance.started_monotonic and
             r.provenance.finished_monotonic <= stability[-1][0].provenance.started_monotonic
             for r, _ in accepted if source_id(r) != stable_ids[-1]),
         "later stability and accepted read proof do not restore every byte of the original failed range")
    health_after, _ = source(ledger, proof.get("post_health_id"), since=stability[-1][0].provenance.finished_monotonic)
    observed, _ = health(ledger, device, health_after)
    need(not any(disk_health.compare_health(before_health, observed)),
         "new adverse/incomparable health evidence after correction")
    kernel_after, _ = source(ledger, proof.get("post_kernel_id"), since=health_after.provenance.finished_monotonic)
    media_set(ledger, device, kernel_after, target, start, length, dat["original_id"], dat["exact_id"],
              dat["failed_ids"], dat["finding_ids"])
    need(not (ledger.outcome.path_fault or ledger.outcome.media_failed or ledger.outcome.stopped_unsafe or ledger.outcome.thermal_fault)
         and all(row["id"] in dat["finding_ids"] or row["category"] not in MATERIAL for row in ledger.open_findings()),
         "other material health/ownership/path evidence prevents closure")
