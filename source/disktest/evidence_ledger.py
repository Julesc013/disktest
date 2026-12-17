"""Authoritative finding, completion and disposition ledger."""
import copy
import datetime
import hashlib
import json
import math
import re
import time
from pathlib import Path

from . import command_builders
from . import command_contracts
from . import command_output
from . import completion_checks
from . import disk_health
from . import health_observation
from . import incidents
from . import dispatch
from . import models
from . import result_model
from . import runtime_errors
from . import surface_recovery
from . import storage_state


class _FindingWarning(str):
    """Distinct occurrence for the string-compatible presentation list."""
    __slots__ = ()


class EvidenceLedger:
    """Own findings, exact coverage and disposition independently of execution.

    Device probing and native operations cannot grant PASS through presentation.
    The ledger reads only recorded facts and the independently derived required
    steps. Original evidence is copied before retention, so a caller's mutable
    argv or observation dictionary cannot rewrite an earlier finding.
    """
    CLOSED_STATES = frozenset(("resolved", "not-applicable", "unsupported-optional", "observed"))
    CLOSURE_STATES = frozenset(("resolved", "not-applicable", "unsupported-optional"))
    COVERAGE_FIELDS = {"read": "read_bytes", "write": "written_bytes",
                       "compare": "compared_bytes", "persist": "persisted_bytes",
                       "deallocate": None}

    def __init__(self, outcome, capacity, runner=None, target=None):
        self.outcome = outcome
        self.capacity = capacity
        self.runner, self.target = runner, target
        self.strict = runner is not None
        self._findings = []
        self._finding_views = []
        self._finding_by_view = {}
        self._warning_owners = {}
        self._shortened = set()
        self.shortened_zero = ""
        self._fast_order = False
        self._ranges = {}
        self._stage_ranges = {}
        self._current_stage_ranges = {}
        self._current_ranges = {}
        self._current_fragments = {}
        self._obligations = {}
        self._effects = []
        self._effect_by_command = {}
        self._source_steps = {}
        self._completions = []
        self._completion_by_id = {}
        self._range_sources = set()
        self._stages = {}
        self._gpt = {}
        self._retained = {}
        self._read_disputes = {}
        self.verification_gap = ()
        self._verification_cleanup_scope = None
        self._post_values = None
        self.not_before = time.monotonic()

    def bind(self, runner, target):
        if self._completions or self._stages:
            raise runtime_errors.CheckError("Completed evidence cannot be rebound to another invocation or target")
        self.runner, self.target, self.strict = runner, target, True

    @property
    def generation(self):
        return len(self._effects)

    def cycle_cursor(self):
        return len(self._completions)

    def fresh_checkpoint(self, cursor, step, offset, length):
        """Use only accepted current fragments created for this traversal."""
        kind = {"read": "read", "zero": "persist", "compare": "compare"}[step]
        intervals = []
        for row in self._completions[cursor:]:
            if row["step"] == step and row["kind"] == kind:
                for lo, hi in self._current_fragments.get(row["id"], ()):
                    lo, hi = max(offset, lo), min(offset + length, hi)
                    if lo < hi:
                        intervals = result_model.merge_ranges(intervals, lo, hi - lo, self.capacity)
        return result_model.coverage_bytes(intervals)

    def shorten(self, step, permitted, *, before_first=False):
        if step not in ("read", "compare", "zero"):
            raise runtime_errors.CheckError("Only a host surface traversal can be shortened")
        self._shortened.add(step)
        if step == "zero":
            self.shortened_zero = self._zero_state()
        self._fast_order = permitted and (self._shortened == {"read"} or
            self._shortened == {"zero"} and (self.shortened_zero == "partial" or
                before_first and self.shortened_zero == "not-started"))

    def _zero_state(self):
        """Snapshot the original zero footprint before a permitted sample can change it."""
        writes = self.stage_current_ranges("zero", "write")
        persisted = self.stage_current_ranges("zero", "persist")
        affected = []
        for event in self._effects:
            if event["step"] == "zero":
                affected = result_model.merge_ranges(affected, event["start"], event["end"] - event["start"], self.capacity)
        # Comparing surviving receipts to one another misses the loss of
        # both receipts for a command. Reconcile against admitted effects.
        if self.outcome.partial_io_unknown or not (tuple(affected) == writes == persisted):
            return "unverified"
        if not affected:
            return "not-started"
        return "full" if persisted == ((0, self.capacity),) else "partial"

    def needs_tail_sample(self):
        return (self._shortened == {"zero"} and self._fast_order and self.deliberate_finish()
                and not self.outcome.partial_io_unknown and not self.completed_host_pass())

    def deliberate_finish(self):
        return bool(self._shortened) and not self.open_findings() and not self.open_notices()

    def fast_ready(self):
        # A deliberate omission is never itself evidence. Only an ordinary
        # sampled order with independently proved core stages may use FAST.
        core = ("baseline", "prepare", "front", "filesystem", "teardown", "tail", "post")
        return (self.strict and self._fast_order and self.current_post()
                and all(key in self._stages and not self._stages[key]["limited"] for key in core)
                and not self.outcome.partial_io_unknown and self.deliberate_finish())

    def current_host_pass(self, step):
        kinds = {"zero": ("write", "persist"), "read": ("read",), "compare": ("compare",)}
        return all(self.stage_current_ranges(step, kind) == ((0, self.capacity),) for kind in kinds[step])

    def completed_host_pass(self):
        kinds = {"zero": ("write", "persist"), "read": ("read",), "compare": ("compare",)}
        return any(key in self._stages and not self._stages[key]["limited"] and self._stage_full(key, values)
                   for key, values in kinds.items())

    def source(self, value, successful=True, since=None):
        if not self.strict or self.target is None or not callable(getattr(self.runner, "terminal_observation", None)):
            raise runtime_errors.CheckError("Completion needs an observed target and owned terminal provenance")
        return self.runner.terminal_observation(value, self.target, successful=successful, since=since)

    def command_record(self, evidence, successful=False, since=None):
        provenance = evidence.get("provenance") if isinstance(evidence, dict) else None
        identifier = provenance.get("command_id") if isinstance(provenance, dict) else None
        record = self.source(identifier, successful=successful, since=since)
        raw = json.dumps({"stdout": evidence.get("stdout"), "stderr": evidence.get("stderr")},
                         sort_keys=True, ensure_ascii=False).encode("utf-8")
        if (evidence.get("argv") != record["argv"] or evidence.get("status") != record["status"] or
                provenance != record["provenance"] or hashlib.sha256(raw).hexdigest() != record["raw_reference"]["sha256"]):
            raise runtime_errors.CheckError("Finding evidence differs from its retained native observation")
        return record

    def publish_completion(self):
        self.outcome.completion_records[:] = copy.deepcopy(self._completions)
        if self.strict:
            self.outcome.coverage = copy.deepcopy(self._ranges)
            self.outcome.current_coverage = copy.deepcopy(self._current_ranges)
            for kind, counter in self.COVERAGE_FIELDS.items():
                if counter is not None:
                    setattr(self.outcome, counter, result_model.coverage_bytes(self._ranges.get(kind, [])))
            self.outcome.completed[:] = [key + (":limited" if row["limited"] else "") for key, row in self._stages.items()]
            self.outcome.full_written_bytes = self.capacity if self._stage_full("zero", ("write", "persist")) else 0
            self.outcome.full_compared_bytes = self.capacity if self._stage_full("compare", ("compare",)) else 0

    def verified_prefix(self, step, kind):
        ranges = self.stage_current_ranges(step, kind)
        return ranges[0][1] if ranges and ranges[0][0] == 0 else 0

    def stage_current_ranges(self, step, kind):
        """Current accepted intervals as an immutable copy, separate from phase history."""
        return tuple(self._current_stage_ranges.get((step, kind), ()))

    def _validated_scope(self, start, length, scope):
        logical = self.target.logical if self.target is not None else 0
        if (type(logical) is not int or logical <= 0 or type(start) is not int or type(length) is not int
                or start % logical or length <= 0 or length % logical):
            raise runtime_errors.CheckError("Completion range is not aligned to the observed logical geometry")
        if not isinstance(scope, dict) or set(scope) != {"endpoint", "parent_endpoint", "base_offset", "extent"}:
            raise runtime_errors.CheckError("Completion requires an explicit parent or child endpoint scope")
        base, extent = scope["base_offset"], scope["extent"]
        if (any(not isinstance(scope[name], str) or not scope[name] for name in ("endpoint", "parent_endpoint")) or
                type(base) is not int or type(extent) is not int or base < 0 or extent <= 0 or
                base % logical or extent % logical or base + extent > self.capacity or
                not base <= start < start + length <= base + extent):
            raise runtime_errors.CheckError("Completion exceeds the validated endpoint scope")

    def begin_obligation(self, step, scope, start, length):
        """Bind this phase's exact reviewed interval before accepting its native results.

        This is evidence validation, not a dispatch permit. Actual authority is
        separately checked by Execution and the target supervisor.
        """
        self._validated_scope(start, length, scope)
        if step in self._obligations or step in self._stages:
            raise runtime_errors.CheckError("Stage obligation is already bound")
        if step not in ("front", "tail", "zero", "read", "compare", "discard"):
            raise runtime_errors.CheckError("Unknown range obligation")
        if step == "front":
            if scope["endpoint"] == scope["parent_endpoint"] or start != scope["base_offset"]:
                raise runtime_errors.CheckError("Front sample needs the beginning of the verified scratch child")
        elif (scope["endpoint"] != scope["parent_endpoint"] or scope["base_offset"] != 0 or scope["extent"] != self.capacity
              or step == "tail" and start + length != self.capacity
              or step != "tail" and (start != 0 or length != self.capacity)):
            raise runtime_errors.CheckError("Parent surface obligation differs from its required device interval")
        self._obligations[step] = (copy.deepcopy(scope), start, length)

    def _obligation_ranges(self, step, kind):
        return self._stage_ranges.get((step, kind), ())

    def _rebuild_current(self):
        self._current_ranges = {}
        self._current_stage_ranges = {}
        for identifier, fragments in self._current_fragments.items():
            row = self._completion_by_id[identifier]
            stage_key = (row["step"], row["kind"])
            for lo, hi in fragments:
                for mapping, key in ((self._current_ranges, row["kind"]),
                                     (self._current_stage_ranges, stage_key)):
                    mapping[key] = result_model.merge_ranges(mapping.get(key, []), lo, hi - lo, self.capacity)
        # Completed phases retain proof of the state at their defined boundary.
        # Later planned effects (e.g. cleanup after a scratch sample) supersede
        # current byte contents without rewriting that historical fact.
        self._stage_ranges = {key: value for key, value in self._stage_ranges.items() if key[0] in self._stages}
        for key, value in self._current_stage_ranges.items():
            if key[0] not in self._stages:
                self._stage_ranges[key] = list(value)
        self.outcome.current_coverage = copy.deepcopy(self._current_ranges)

    @staticmethod
    def _overlap(start, length, effect):
        return start < effect["end"] and start + length > effect["start"]

    def note_effect(self, step, start, length, scope, argv, when=None):
        """Invalidate old proof before an admitted mutation may launch.

        The interval is conservative for metadata whose exact modified bytes
        cannot be established. No failure or ambiguous effect restores credit.
        """
        self._validated_scope(start, length, scope)
        if step in self._obligations:
            expected, lo, count = self._obligations[step]
            if scope != expected or not lo <= start < start + length <= lo + count:
                raise runtime_errors.CheckError("Mutation exceeds the independently bound stage obligation")
        if step in self._stages:
            raise runtime_errors.CheckError("A completed stage cannot acquire a new effect")
        generation = len(self._effects) + 1
        event = {"generation": generation, "step": step, "start": start,
                 "end": start + length, "scope": copy.deepcopy(scope),
                 "argv": tuple(argv), "started": time.monotonic() if when is None else when,
                 "command_id": ""}
        self._effects.append(event)
        self._invalidate(start, length, generation)
        return generation

    def dispute_read(self, start, length, source):
        """Withdraw current read-dependent proof, preserving earlier cycle history."""
        self.source(source, successful=False)
        self._invalidate(start, length, self.generation, disputed_by=source.provenance.command_id)

    def _invalidate(self, start, length, generation, *, disputed_by=""):
        notifications = []
        for identifier, fragments in self._current_fragments.items():
            row = self._completion_by_id[identifier]
            if disputed_by and row["kind"] not in ("read", "compare"):
                continue
            for lo, hi in fragments:
                overlap_lo, overlap_hi = max(start, lo), min(start + length, hi)
                if overlap_hi > overlap_lo:
                    notifications.append({"kind": row["kind"], "step": row["step"],
                        "range_start": overlap_lo, "range_bytes": overlap_hi - overlap_lo,
                        "target_epoch": self.target.epoch, "generation": generation,
                        "previous_proof_id": identifier})
            self._current_fragments[identifier] = result_model.subtract_range(fragments, start, length)
        self._rebuild_current()
        if self.runner is not None:
            for event in notifications:
                if disputed_by:
                    event["disputed_by"] = disputed_by
                self.runner.ui.event("coverage.invalidated", event, "debug")

    def bind_effect(self, generation, source):
        """Associate an already recorded intent with its immutable terminal result."""
        record = self.source(source, successful=False, since=self.not_before)
        effect = self._effects[generation - 1]
        identifier = record["command_id"]
        if (effect["generation"] != generation or effect["command_id"] or identifier in self._effect_by_command
                or tuple(record["argv"]) != effect["argv"] or
                record["provenance"]["started_monotonic"] < effect["started"]):
            raise runtime_errors.CheckError("Effect intent differs from captured mutation")
        effect["command_id"] = identifier
        self._effect_by_command[identifier] = effect

    def _content_generations(self, start, length):
        """Piecewise last-effect generations for exact disjoint byte segments."""
        regions = [(start, start + length, 0)]
        for effect in self._effects:
            if not self._overlap(start, length, effect):
                continue
            replaced = []
            for lo, hi, generation in regions:
                a, b = max(lo, effect["start"]), min(hi, effect["end"])
                if a >= b:
                    replaced.append((lo, hi, generation))
                    continue
                if lo < a:
                    replaced.append((lo, a, generation))
                replaced.append((a, b, effect["generation"]))
                if b < hi:
                    replaced.append((b, hi, generation))
            regions = replaced
        return regions

    def _stage_full(self, step, kinds):
        if type(self.capacity) is not int or self.capacity <= 0:
            return False
        return all(self._stage_ranges.get((step, kind)) == [(0, self.capacity)] for kind in kinds)

    def _owned_finding(self, finding):
        pair = self._finding_by_view.get(id(finding))
        if pair is None or pair[0] is not finding:
            raise runtime_errors.CheckError("Finding transition must refer to an event owned by this invocation")
        view, record = pair
        if view != record:
            raise runtime_errors.CheckError("Finding projection changed outside its recorded lifecycle")
        return record

    def publish_findings(self):
        # The dictionaries exposed for presentation are copies, never the
        # authority for closure. Restore them from retained event history.
        for view, record in zip(self._finding_views, self._findings):
            view.clear()
            view.update(copy.deepcopy(record))
        self.outcome.findings[:] = self._finding_views

    @staticmethod
    def timestamp():
        return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="microseconds")

    def finding(self, category, summary, state="unresolved", resolution="", evidence=None,
                step="setup", requirement=""):
        states = self.CLOSED_STATES | {"unresolved", "investigating", "open-required"}
        if (not isinstance(category, str) or not category or state not in states or
                state in self.CLOSURE_STATES and not resolution):
            raise runtime_errors.CheckError("Finding needs a known lifecycle state and an explicit closure reason")
        initial_closed = {"not-applicable": "kernel-context", "unsupported-optional": "optional-capability", "observed": "diagnostic"}
        if state in self.CLOSED_STATES and initial_closed.get(state) != category:
            raise runtime_errors.CheckError("A finding cannot be created with an unsupported closed lifecycle")
        stamp = self.timestamp()
        item = {"id": "F%03d" % (len(self._findings) + 1), "category": category,
                "step": step, "summary": str(summary), "state": state,
                "resolution": str(resolution), "evidence": copy.deepcopy(evidence or {}),
                "requirement": requirement,
                "events": [{"state": state, "resolution": str(resolution), "time": stamp}],
                "time": stamp, "created_monotonic": time.monotonic(),
                "target_epoch": self.target.epoch if self.target is not None else "",
                "source_observation_ids": [evidence["provenance"]["command_id"]]
                    if isinstance(evidence, dict) and isinstance(evidence.get("provenance"), dict)
                    and evidence["provenance"].get("command_id") else []}
        owned = copy.deepcopy(item)
        self._findings.append(owned)
        self._finding_views.append(item)
        self._finding_by_view[id(item)] = (item, owned)
        self.outcome.findings.append(item)
        if self.runner is not None:
            self.runner.ui.event('finding.created', item, 'debug')
        return item

    def warn(self, finding, message):
        """Attach exactly one warning to this live finding, independent of its label."""
        record = self._owned_finding(finding)
        if (record["state"] in self.CLOSED_STATES or "warning" in record
                or not isinstance(message, str) or not message):
            raise runtime_errors.CheckError("A warning requires a live finding without an existing warning")
        occurrence = _FindingWarning(message)
        warning = {"id": "W-" + record["id"], "finding_id": record["id"], "message": str(message)}
        record["warning"] = warning
        finding["warning"] = dict(warning)
        self._warning_owners[id(occurrence)] = (occurrence, record)
        self.outcome.warnings.append(occurrence)
        if self.runner is not None:
            self.runner.ui.event("finding.warning", dict(warning), "debug")

    def warning_for_command(self, command_id):
        """Return the sole open warning owner for an exact failed observation."""
        if not command_id:
            return None
        matches = [view for view, record in zip(self._finding_views, self._findings)
                   if "warning" in record and record["state"] not in self.CLOSED_STATES
                   and record["source_observation_ids"] == [command_id]]
        return matches[0] if len(matches) == 1 else None

    def resolve(self, finding, resolution, evidence=None, state="resolved"):
        self._owned_finding(finding)
        if state not in self.CLOSURE_STATES or not resolution:
            raise runtime_errors.CheckError("Finding closure needs an explicit supported state and resolution")
        return self.transition(finding, state, resolution, evidence)

    def transition(self, finding, state, resolution, evidence=None):
        record = self._owned_finding(finding)
        if state not in self.CLOSURE_STATES | {"unresolved", "investigating", "open-required"}:
            raise runtime_errors.CheckError("Unsupported finding transition")
        if record.get("state") in self.CLOSURE_STATES:
            raise runtime_errors.CheckError("A closed finding cannot be closed again or rewritten")
        if state in self.CLOSURE_STATES:
            if not resolution:
                raise runtime_errors.CheckError("Finding closure needs an explicit resolution")
            causes = set(record.get("evidence", {}).get("causes", ())) | {record.get("category")}
            if evidence and evidence.get("remedy") == "compatibility" and causes - {"capability", "command", "access"}:
                raise runtime_errors.CheckError("Compatibility evidence cannot close another material cause")
            if causes & {"path-or-media", "media", "connection"} and not (
                    self.strict and evidence and evidence.get("remedy") == "incident-read-recovery"
                    and record.get("category") == "path-or-media") and not (
                    self.strict and evidence and evidence.get("remedy") == "incident-local-remedy"
                    and record.get("category") in ("path-or-media", "media")
                    and causes <= {"path-or-media", "media"}):
                raise runtime_errors.CheckError("A later successful command cannot close a recorded path/media fault")
            if self.strict:
                self.validate_closure(record, state, evidence or {})
        event = {"state": state, "resolution": str(resolution),
                 "evidence": copy.deepcopy(evidence or {}), "time": self.timestamp()}
        record["events"].append(copy.deepcopy(event))
        record.update(state=state, resolution=str(resolution))
        finding.clear()
        finding.update(copy.deepcopy(record))
        if self.runner is not None:
            self.runner.ui.event('finding.transition', {'finding_id': record['id'], 'transition': event}, 'debug')
        return copy.deepcopy(event)

    def accept_gpt(self, finding, proof, expected):
        """Bind independent media proof to the last admitted, now settled writer."""
        original = self.command_record(finding["evidence"])
        effect = self._effects[-1]
        argv = original["argv"]
        if (finding["category"] != "timeout" or finding["step"] != "prepare" or
                original["stop_kind"] != "timeout" or original["actor_state"] != "terminated" or
                original["cleanup_causes"] or original["capture_truncated"] or
                set(original["causes"]) != {"timeout"} or effect["step"] != "prepare" or
                tuple(argv) != effect["argv"] or effect["command_id"] or
                effect["generation"] != proof["generation"] or original["command_id"] != proof["failed"] or
                original["provenance"]["started_monotonic"] < effect["started"] or
                proof["scratch"] != list(expected or ()) or proof["capacity"] != self.capacity or
                proof["sector"] != self.target.logical or len(proof["media_sha256"]) != 64 or
                (expected is None) != ("mklabel" in argv)):
            raise runtime_errors.CheckError("GPT proof does not match the settled metadata writer")
        if expected and (argv[-2:] != [str(expected[0]) + "B", str(sum(expected)-1) + "B"] or "mkpart" not in argv):
            raise runtime_errors.CheckError("GPT proof has the wrong child extent")
        issued = original["provenance"]["finished_monotonic"]
        commands = []
        for identifier in proof["barriers"]:
            record = self.source(identifier, since=issued)
            issued = record["provenance"]["finished_monotonic"]
            commands.append(record["argv"])
        completion_checks.validate_barrier_commands(commands, effect["scope"], self.target)
        self._gpt[original["command_id"]] = copy.deepcopy(proof)
        self.resolve(finding, "Timed-out effect verified independently on the pinned medium and in kernel topology", proof)

    def validate_closure(self, finding, state, evidence):
        category, remedy = finding["category"], evidence.get("remedy")
        if category == "timeout" and remedy == "cleanup-observed" and state == "resolved":
            original = self.command_record(finding["evidence"])
            proof = self._stages.get("teardown", {})
            if (finding["step"] != "teardown" or proof.get("limited") is not False
                    or proof.get("id") != evidence.get("stage_receipt")
                    or proof["details"].get("refresh_timeout") != original["command_id"]):
                raise runtime_errors.CheckError("No accepted cleanup proof for this notification deadline")
            return
        if category == "timeout" and remedy == "gpt-observed" and state == "resolved":
            command = self.command_record(finding["evidence"])
            if finding["step"] != "prepare" or self._gpt.get(command["command_id"]) != evidence:
                raise runtime_errors.CheckError("No independent GPT observation for this deadline")
            return
        if remedy == "incident-local-remedy":
            from . import local_remedy
            local_remedy.validate_closure(self, finding, state, evidence)
            return
        if remedy == "incident-read-recovery":
            self.validate_incident_read_recovery(finding, state, evidence)
            return
        if category == "surface-interruption":
            if remedy != "settled-surface-resume" or state != "resolved":
                raise runtime_errors.CheckError("Surface interruption needs its own accepted replay evidence")
            original = self.command_record(finding["evidence"])
            replacement = self.command_record(evidence, successful=True,
                                              since=original["provenance"]["finished_monotonic"])
            before = self.runner._terminal_sources[original["command_id"]]
            after = self.runner._terminal_sources[replacement["command_id"]]
            controller = vars(self.runner).get("recovery_controller")
            route = next((item for item in getattr(controller, "routes", {}).values()
                          if item.identifier == after.recovery_route_id and item.kind == "surface-resume"), None)
            receipt = after.dispatch_receipt
            if (route is None or after.recovery_owner_id != controller.identifier
                    or not isinstance(receipt, dispatch.DispatchReceipt) or not receipt.settled
                    or controller.dispatch_receipts.get(receipt.reservation_id) != receipt
                    or (route.original_command != original["command_id"] and before.recovery_route_id != route.identifier)
                    or not surface_recovery.retryable(before, self.target.logical)
                    or not surface_recovery.allowed_resume(before.argv, after.argv, self.target)):
                raise runtime_errors.CheckError("Replay closure needs this settled, admitted same-scope replacement")
            scope = surface_recovery.extent(after.argv, self.target.logical)
            rows = [row for row in self._completions if row["kind"] != "stage"
                    and row["step"] == finding["step"] and after.provenance.command_id in row["source_observation_ids"]]
            kinds = {row["kind"] for row in rows}
            needed = {"read": {"read"}, "compare": {"read", "compare"},
                      "sample": {"read", "compare", "write"}, "zero": {"write"}}[scope.mode]
            if not needed <= kinds:
                raise runtime_errors.CheckError("Replay has no independently accepted replacement coverage")
            if scope.mode in ("sample", "zero"):
                write_ids = {row["id"] for row in rows if row["kind"] == "write"}
                if not any(row["kind"] == "persist" and write_ids.intersection(row["dependencies"])
                           for row in self._completions):
                    raise runtime_errors.CheckError("Replayed write has no accepted device persistence evidence")
            return
        if remedy in dispatch.EXACT_REPEATS and state == "resolved":
            original = self.command_record(finding["evidence"])
            replacement = self.command_record(evidence, successful=True,
                                              since=original["provenance"]["finished_monotonic"])
            before = self.runner._terminal_sources.get(original["command_id"])
            after = self.runner._terminal_sources.get(replacement["command_id"])
            controller = vars(self.runner).get("recovery_controller")
            route = next((item for item in getattr(controller, "routes", {}).values()
                if item.identifier == getattr(after, "recovery_route_id", "") and item.kind == remedy), None)
            receipt = getattr(after, "dispatch_receipt", None)
            if (route is None or not command_contracts.exact_repeat_allowed(remedy, before)
                    or after.recovery_owner_id != controller.identifier
                    or not isinstance(receipt, dispatch.DispatchReceipt) or not receipt.settled
                    or controller.dispatch_receipts.get(receipt.reservation_id) != receipt
                    or (route.original_command != original["command_id"] and before.recovery_route_id != route.identifier)
                    or replacement["argv"] != original["argv"]):
                raise runtime_errors.CheckError("Closure needs this exact admitted successful repeat")
            if remedy == "verification-repeat":
                step = command_contracts.verification_step(before.argv)
                if category != "timeout" or finding["step"] != step or command_output.native_warning_lines(after):
                    raise runtime_errors.CheckError("Repeated check does not establish this observation")
                if step == "teardown":
                    completion_checks.require_empty_signatures(after)
            elif category not in ("capability", "access", "command"):
                raise runtime_errors.CheckError("Persistence repeat cannot resolve an unrelated finding")
            return
        if category in ("capability", "access", "command"):
            original = self.command_record(finding["evidence"])
            if remedy == "compatibility" and state == "resolved":
                replacement = self.command_record(evidence, successful=True,
                                                  since=original["provenance"]["finished_monotonic"])
                if replacement["command_id"] == original["command_id"]:
                    raise runtime_errors.CheckError("A failed observation cannot serve as its own successful replacement")
                controller = vars(self.runner).get("recovery_controller")
                source = self.runner._terminal_sources.get(replacement["command_id"])
                route = next((item for item in getattr(controller, "routes", {}).values()
                              if item.original_command == original["command_id"] and
                              item.identifier == getattr(source, "recovery_route_id", "")), None)
                receipt = getattr(source, "dispatch_receipt", None)
                if (route is None or getattr(source, "recovery_owner_id", "") != controller.identifier
                        or not isinstance(receipt, dispatch.DispatchReceipt)
                        or controller.dispatch_receipts.get(receipt.reservation_id) != receipt):
                    raise runtime_errors.CheckError("Compatibility closure needs this failure's admitted replacement route")
                original_result = models.CommandResult(original["argv"], original["status"],
                    finding["evidence"]["stdout"], finding["evidence"]["stderr"], actor_state=original["actor_state"])
                if route.kind == "read-engine":
                    if not command_contracts.fio_read_initialization_rejected(original["argv"], original_result):
                        raise runtime_errors.CheckError("Equivalent read closure has no pure pre-transfer initialization rejection")
                    wanted = ["--ioengine=psync" if item.startswith("--ioengine=") else
                              "--iodepth=1" if item.startswith("--iodepth=") else item for item in original["argv"]]
                    options = {part.split("=", 1)[0]: part.split("=", 1)[1] for part in wanted if "=" in part}
                    if any(not re.fullmatch(r"\d+", options.get(name, "")) for name in ("--offset", "--size")):
                        raise runtime_errors.CheckError("Equivalent read closure has malformed original byte bounds")
                    if (replacement["argv"] != wanted or evidence.get("range_start") != int(options.get("--offset", "-1")) or
                            evidence.get("range_bytes") != int(options.get("--size", "-1"))):
                        raise runtime_errors.CheckError("Equivalent read closure changed its original range or command contract")
                    command_builders.fio_coverage(command_output.parse_fio_result(source), evidence["range_bytes"], "read")
                elif route.kind == "optional-syntax":
                    if command_contracts.compatibility_rejection(original_result, original["argv"]):
                        raise runtime_errors.CheckError("The original optional failure has a disqualifying cause")
                    def scope(argv):
                        forms = {("id", "ctrl"): "id-ctrl", ("id", "ns"): "id-ns", ("log", "smart"): "smart-log",
                                 ("log", "error"): "error-log", ("log", "fw"): "fw-log", ("log", "self-test"): "self-test-log"}
                        parts = list(argv)
                        if tuple(parts[1:3]) in forms:
                            parts[1:3] = [forms[tuple(parts[1:3])]]
                        return [item for item in parts if item not in ("-H", "--human-readable")]
                    if original["argv"][0] != "nvme" or scope(original["argv"]) != scope(replacement["argv"]):
                        raise runtime_errors.CheckError("Optional compatibility closure changed the native report or endpoint scope")
                elif route.kind == "kernel-syntax" and command_contracts.compatibility_rejection(original_result, original["argv"]):
                    raise runtime_errors.CheckError("The original kernel query has a disqualifying cause")
                elif route.kind != "kernel-syntax":
                    raise runtime_errors.CheckError("This recovery route cannot close a command compatibility finding")
            elif remedy == "classified-capability" and evidence.get("requirement_preserved") is True:
                current = self.command_record(evidence)
                if current["command_id"] != original["command_id"]:
                    raise runtime_errors.CheckError("Capability classification must retain its own failed attempt")
            elif state == "unsupported-optional" and remedy == "unsupported-optional":
                self.command_record(evidence)
                result = models.CommandResult(evidence["argv"], evidence["status"], evidence["stdout"], evidence["stderr"], actor_state=evidence.get("actor_state", "unobserved"))
                if not command_contracts.optional_diagnostic_unsupported(result) or set(evidence.get("causes", ())) - {"capability", "command"}:
                    raise runtime_errors.CheckError("An optional gap cannot absorb another command fault")
            else:
                raise runtime_errors.CheckError("Command finding closure has no supported cause-specific proof")
            return
        if category not in ("temperature", "firmware-temperature", "existing-operation"):
            raise runtime_errors.CheckError("No supported closure rule for this finding category")
        observation = self.command_record(evidence, since=finding["created_monotonic"])
        source = self.runner._terminal_sources.get(observation["command_id"])
        if source is None or Path(source.argv[0]).name != "smartctl" or "--json=o" not in source.argv:
            raise runtime_errors.CheckError("Current-state closure needs the fresh matching SMART result")
        if not observation["complete"] or observation["actor_state"] != "terminated":
            raise runtime_errors.CheckError("Incomplete current-state evidence cannot close a finding")
        obj, health = disk_health.smart_response(source), health_observation.decode_health(disk_health.smart_response(source))
        if category == "firmware-temperature":
            if type(health.get("critical_warning")) is not int or health["critical_warning"] != 0 or health.get("passed") is not True:
                raise runtime_errors.CheckError("Firmware temperature closure needs a fresh clear critical flag and passed health")
        elif category == "temperature":
            value, limit = health.get("temperature"), evidence.get("threshold")
            if (type(value) not in (int, float) or type(limit) not in (int, float) or
                    not math.isfinite(value) or not math.isfinite(limit) or value >= limit - 3.0 or evidence.get("temperature") != value):
                raise runtime_errors.CheckError("Cooling closure lacks fresh sufficient thermal margin")
        else:
            sense_id = evidence.get("sense_observation_id")
            if sense_id:
                self.source(sense_id, since=observation["provenance"]["finished_monotonic"])
                sense = self.runner._terminal_sources.get(sense_id)
                if sense is None or Path(sense.argv[0]).name != "sg_requests":
                    raise runtime_errors.CheckError("Firmware idle closure has no matching REQUEST SENSE evidence")
                running, summary = disk_health.scsi_sense_state(sense)
                if "activity_ids" in evidence:
                    ids = evidence["activity_ids"]
                    if len(ids) != 3 or ids[0] != sense_id:
                        raise runtime_errors.CheckError("Firmware activity evidence is incomplete")
                    for identifier in ids:
                        self.source(identifier, since=observation["provenance"]["finished_monotonic"])
                    sources = [self.runner.terminal_source(identifier) for identifier in ids]
                    combined = disk_health.scsi_correlated_activity(obj, *sources, self.target.path)
                    running, summary = combined.running, combined.summary
                obj["_disktest_scsi_sense"] = {"running": running, "summary": summary}
            if disk_health.selftest_state(obj, self.target.protocol)[0] is not False:
                raise runtime_errors.CheckError("Firmware activity closure needs fresh current idle evidence")

    def validate_incident_read_recovery(self, finding, state, evidence):
        """Independent closure proof for generic read failure/short transfer.

        No kernel medium, reset, confirmed path, write failure or other cause
        is waived here. The original and every accepted receipt are retained.
        """
        def need(condition, reason):
            if not condition:
                raise runtime_errors.CheckError("Incident read recovery: " + reason)

        step = finding["step"]
        need(state == "resolved" and step in ("read", "compare")
             and finding["category"] in ("path-or-media", "command", "verification", "surface-proof", "surface-count")
             and isinstance(evidence.get("incident_id"), str) and bool(evidence["incident_id"]),
             "only a generic owned read incident can close through this route")
        need(not self.outcome.media_failed and not self.outcome.stopped_unsafe and not self.outcome.thermal_fault,
             "independent adverse health or safety evidence is unresolved")
        original_record = self.command_record(finding["evidence"])
        original = self.runner._terminal_sources.get(original_record["command_id"])
        need(original is not None, "original terminal result is no longer retained")
        self.source(original, successful=False)
        need(original_record["complete"] and original_record["actor_state"] == "terminated"
             and not original_record["cleanup_causes"] and not (original.interrupted or original.timed_out
                or original.skipped or original.truncated or original.stop_kind),
             "original worker/effect has not settled cleanly")
        scope, planned_start, planned_length = self._obligations.get(step, ({}, -1, 0))
        native = surface_recovery.checked_extent(original.argv, self.target.logical)
        need(native is not None and native.mode == step and native.endpoint == scope.get("endpoint")
             and scope.get("base_offset") == 0 and planned_start == 0 and planned_length == self.capacity,
             "original read does not match the bound full-read obligation")
        start, length = native.offset, native.length
        need(0 <= start < start + length <= self.capacity, "original extent is invalid")
        if step == "compare":
            # An expected-zero comparison is not interchangeable with an
            # ordinary read or historical CRC sample. The persisted original
            # zero-write obligation must still cover these exact current bytes.
            for kind in ("write", "persist"):
                need(any(lo <= start and start + length <= hi
                         for lo, hi in self.stage_current_ranges("zero", kind)),
                     "comparison lacks current persisted zero-pattern proof")
        window, window_bytes = evidence.get("range_start"), evidence.get("range_bytes")
        need(type(window) is int and type(window_bytes) is int and window_bytes > 0
             and window % self.target.logical == 0 and window_bytes % self.target.logical == 0
             and start <= window < window + window_bytes <= start + length,
             "stable verification window exceeds original reviewed bytes")
        text = command_contracts.command_failure_text(original)
        need(step != "compare" or not surface_recovery.pattern_discrepancy(original),
             "original comparison reported a data-integrity discrepancy")
        # A generic EIO/ENODATA candidate and an exact short count are the
        # only initial questions. Explicit reset/path/medium evidence is not
        # reclassified merely because a later read happens to complete.
        if original.returncode != 0:
            need(type(original.returncode) is int and original.returncode > 0
                 and set(command_contracts.command_failure_causes(original)) == {"path-or-media"},
                 "original failure has another material cause")
            need(not re.search(r"\b(?:medium error|unrecovered (?:read|write)|reset|no such device|remote i/o|transport|timeout|timed out)\b", text, re.I),
                 "original native text indicates a separate unresolved media/path cause")
            if original.argv[0] == "dd":
                diagnostics = [line.strip() for line in original.stderr.splitlines() if line.startswith("dd:")]
                need(len(diagnostics) == 1 and bool(re.fullmatch(
                    r"dd: error reading ['‘]?" + re.escape(native.endpoint) + r"['’]?: (?:Input/output error|No data available)",
                    diagnostics[0])), "original dd error is not an exact generic read diagnostic")
            elif original.argv[0] == "fio":
                need(surface_recovery.fio_read_fault(original, native),
                     "original fio error does not match the reviewed read request")
            else:
                need(False, "unreviewed original read backend")
        else:
            need(command_output.valid_short_read(original, length),
                 "status-zero command does not contain a valid short read count")

        stable_ids, accepted_ids, health_ids = (evidence.get(name) for name in ("stable_ids", "accepted_ids", "health_ids"))
        for name, identifiers in (("stable", stable_ids), ("accepted", accepted_ids), ("health", health_ids)):
            need(isinstance(identifiers, (list, tuple)) and bool(identifiers)
                 and all(isinstance(identifier, str) and identifier for identifier in identifiers)
                 and len(set(identifiers)) == len(identifiers), name + " receipts are missing or duplicated")
        challenge = evidence.get("challenge_id")
        need(len(stable_ids) == 3 and len(health_ids) == 2 and challenge in accepted_ids
             and not set(stable_ids).intersection(accepted_ids),
             "three distinct confirmations, two health receipts and a separate accepted challenge are required")
        started_after = original_record["provenance"]["finished_monotonic"]
        need(not any(effect["started"] >= started_after and self._overlap(start, length, effect)
                     for effect in self._effects),
             "read-only incident encountered a new overlapping effect")
        controller = vars(self.runner).get("recovery_controller")
        need(controller is not None, "recovery owner is unavailable")

        def terminal(identifier, after=started_after):
            source = self.runner._terminal_sources.get(identifier)
            need(source is not None, "unknown owned terminal source")
            return source, self.source(source, successful=True, since=after)

        def owned_read(identifier, successful=True):
            source = self.runner._terminal_sources.get(identifier)
            need(source is not None, "missing retained incident read")
            record = self.source(source, successful=successful, since=started_after)
            native = surface_recovery.checked_extent(source.argv, self.target.logical)
            need(native is not None and native.mode == step and native.endpoint == scope["endpoint"]
                 and start <= native.offset < native.offset + native.length <= start + length,
                 "read receipt changed the original reviewed extent")
            route = next((row for row in controller.routes.values()
                          if row.identifier == source.recovery_route_id and row.kind == "fault-observation"), None)
            receipt = source.dispatch_receipt
            need(route is not None and route.original_command == original_record["command_id"]
                 and route.target_epoch == self.target.epoch and route.decision is True
                 and source.recovery_owner_id == controller.identifier
                 and isinstance(receipt, dispatch.DispatchReceipt) and receipt.entered and receipt.settled
                 and receipt.command_id == identifier and receipt.argv == tuple(source.argv)
                 and receipt.invocation_id == self.runner.invocation_id
                 and receipt.owner_id == controller.identifier and receipt.route_id == route.identifier
                 and (receipt.simulated is True and self.runner.simulated is True or
                      receipt.simulated is False and receipt.spawn_attempted is True and receipt.launched is True)
                 and controller.dispatch_receipts.get(receipt.reservation_id) == receipt,
                 "read receipt was not a settled admitted route of this incident")
            return source, native, record

        def recovered_read(identifier):
            source, native, record = owned_read(identifier)
            completion_checks.validate_range_completion(step, native.offset, native.length, [source],
                                                         scope, self.target, step)
            if step == "compare":
                completion_checks.validate_range_completion("read", native.offset, native.length, [source],
                                                             scope, self.target, step)
            need(not command_output.native_warning_lines(source), "read receipt contains a fresh warning")
            return native, record

        stable_records = []
        for identifier in (*stable_ids, challenge):
            observed, record = recovered_read(identifier)
            need((observed.offset, observed.length) == (window, window_bytes),
                 "stable check covered a different window")
            stable_records.append(record)
        need(all(a["provenance"]["finished_monotonic"] <= b["provenance"]["started_monotonic"]
                 for a, b in zip(stable_records, stable_records[1:])),
             "stable checks are not sequential distinct observations")
        separator = evidence.get("separation_id")
        need(isinstance(separator, str) and separator in accepted_ids and separator not in stable_ids and separator != challenge,
             "the later challenge needs a distinct accepted intervening read")
        control, receipt = recovered_read(separator)
        need((control.offset + control.length <= window or control.offset >= window + window_bytes)
             and stable_records[-2]["provenance"]["finished_monotonic"] <= receipt["provenance"]["started_monotonic"]
             and receipt["provenance"]["finished_monotonic"] <= stable_records[-1]["provenance"]["started_monotonic"],
             "the independent control must be disjoint and between validation and challenge")
        # Reconstruct the route from independent reservations. A closure
        # cannot suppress a failure, select a favourable streak or credit a
        # diagnostic half as a full-window validation.
        prior = evidence.get("prior_failure_ids", ())
        probes = evidence.get("subdivision_ids", ())
        failed_splits = evidence.get("failed_subdivision_ids", ())
        need(all(isinstance(ids, (list, tuple)) and all(isinstance(i, str) and i for i in ids)
                 for ids in (prior, probes, failed_splits)), "invalid attempt ledger")
        routes = [r for r in controller.routes.values() if r.kind == "fault-observation"
                  and r.original_command == original_record["command_id"] and r.target_epoch == self.target.epoch]
        need(len(routes) == 1, "missing or competing incident route")
        route = routes[0]
        actual = [r.command_id for r in controller.dispatch_receipts.values()
                  if r.route_id == route.identifier and r.entered]
        listed = [*prior, *failed_splits, *probes, *stable_ids, *accepted_ids]
        need(len(set(listed)) == len(listed) == len(actual) == route.attempts
             and set(listed) == set(actual) and actual[:len(prior)] == list(prior)
             and actual[-1] == challenge, "attempts differ from the admitted request history")
        extra_records = []
        for identifier in prior:
            source, attempted, record = owned_read(identifier, successful=False)
            need((attempted.offset, attempted.length) == (window, window_bytes)
                 and surface_recovery.incident_read_eligible(source, self.target.logical),
                 "prior observation was not a settled generic failure on this window")
            extra_records.append(record)
        if len(prior) >= 2 or probes or failed_splits:
            advance = [i for i in accepted_ids if i not in (separator, challenge)]
            observed_probes = actual[len(prior)+1:-(len(stable_ids)+2)]
            need(len(prior) == 2 and len(probes) == 2 + len(failed_splits) and len(advance) == 1
                 and actual == [*prior, *advance, *observed_probes, *stable_ids, separator, challenge]
                 and [i for i in observed_probes if i in probes] == list(probes)
                 and [i for i in observed_probes if i in failed_splits] == list(failed_splits),
                 "deferred proof lacks ordered independent work")
            need(not failed_splits or "fault_rounds" not in incidents.read_restrictions(controller.config),
                 "refinement exceeds the selected investigation rounds")
            outside, _ = recovered_read(advance[0])
            need(outside.offset + outside.length <= window or outside.offset >= window + window_bytes,
                 "deferred work overlaps the suspect range")
            attempts = []
            for identifier in observed_probes:
                if identifier in failed_splits:
                    source, piece, record = owned_read(identifier, successful=False)
                    need(surface_recovery.incident_read_eligible(source, self.target.logical),
                         "failed subdivision lacks a settled generic read receipt")
                else:
                    piece, record = recovered_read(identifier)
                attempts.append((piece.offset, piece.length, identifier in probes))
                extra_records.append(record)
            completion_checks.verify_subdivision(window, window_bytes, self.target.logical, attempts)
        else:
            need(actual[len(prior):len(prior)+3] == list(stable_ids),
                 "the first confirmations are not consecutive")
        ordered = [self.source(i, successful=False)["provenance"] for i in actual]
        need(all(a["finished_monotonic"] <= b["started_monotonic"] for a, b in zip(ordered, ordered[1:])),
             "recovery observations overlap or disagree with dispatch order")
        first_stable = stable_records[0]["provenance"]["started_monotonic"]
        last_stable = stable_records[-1]["provenance"]["finished_monotonic"]
        for row in self.runner._terminal_observations.values():
            provenance = row.get("provenance") or {}
            other_start, other_end = provenance.get("started_monotonic"), provenance.get("finished_monotonic")
            if (row.get("command_id") in (*stable_ids, challenge) or type(other_start) not in (int, float)
                    or type(other_end) not in (int, float) or other_start > last_stable or other_end < first_stable):
                continue
            extent = surface_recovery.checked_extent(row.get("argv") or [], self.target.logical)
            target_context = row.get("target_context") or {}
            if (extent is not None and target_context.get("epoch") == self.target.epoch
                    and extent.endpoint == scope["endpoint"] and extent.offset < window + window_bytes
                    and extent.offset + extent.length > window):
                need(row.get("complete") is True and row.get("actor_state") == "terminated"
                     and type(row.get("status")) is int and row["status"] == 0 and not row.get("cleanup_causes"),
                     "a failed intervening read invalidates consecutive stability")
                source = self.runner._terminal_sources.get(row["command_id"])
                need(source is not None and extent.mode == step and not command_output.native_warning_lines(source),
                     "an unverified intervening overlap cannot supply consecutive stability")
                self.source(source, successful=True)
                completion_checks.validate_range_completion(step, extent.offset, extent.length, [source],
                                                             scope, self.target, step)
        union, accepted_records = [], []
        for identifier in accepted_ids:
            observed, terminal_record = recovered_read(identifier)
            accepted_records.append(terminal_record)
            rows = [row for row in self._completions if row["kind"] in (("read", "compare") if step == "compare" else ("read",))
                    and row["step"] == step
                    and row["source_observation_ids"] == [identifier] and row["scope"] == scope
                    and (row["range_start"], row["range_bytes"]) == (observed.offset, observed.length)
                    and self._current_fragments.get(row["id"]) == [(observed.offset, observed.offset + observed.length)]
                    and row["content_generations"] == self._content_generations(observed.offset, observed.length)]
            need(len(rows) == (2 if step == "compare" else 1)
                 and {row["kind"] for row in rows} == ({"read", "compare"} if step == "compare" else {"read"}),
                 "receipt has no exact current accepted mode-specific proof")
            union = result_model.merge_ranges(union, observed.offset, observed.length, self.capacity)
        need(union == [(start, start + length)] and any(lo <= start < start + length <= hi
                  for lo, hi in self.stage_current_ranges(step, step)),
             "accepted read proofs do not cover the entire original failed range")

        # The immutable target context retains the independently selected
        # serial/model/WWN/geometry and security fingerprint.
        identity = self.target.identity
        need(len(identity) >= 14, "target identity has no complete health binding")
        device = models.Device(path=self.target.path, kname=Path(self.target.path).name,
            serial=identity[0], model=identity[1], wwn=identity[2], size=self.capacity,
            logical=self.target.logical, physical=self.target.physical, protocol=self.target.protocol,
            major_minor=self.target.major_minor, diskseq=self.target.diskseq, sg=self.target.sg,
            sys_path=self.target.sys_path, controller=self.target.controller, nsid=self.target.nsid,
            protection={"type": identity[10], "bytes_per_logical_block": identity[11]},
            security=dict(identity[13]))
        samples, health_records = [], []
        for identifier in health_ids:
            source = self.runner.terminal_source(identifier)
            # Inspect a nonzero health bit only after proving this worker
            # settled. This exception never applies to a data command.
            record = self.source(source, successful=False, since=started_after)
            need(record["complete"] and record["actor_state"] == "terminated"
                 and not record["cleanup_causes"] and not source.interrupted and not source.skipped
                 and not source.timed_out and not source.truncated and not source.stop_kind
                 and type(record["status"]) is int and record["status"] in (0, 8),
                 "SMART query did not settle with an interpretable health status")
            need(command_builders.recovery_health_query(source.argv, device.protocol,
                                                        (device.path, scope["endpoint"], device.sg)),
                 "health receipt is not a read-only SMART observation of this target")
            obj = disk_health.smart_response(source)
            disk_health.validate_smart_binding(device, obj)
            health = health_observation.decode_health(obj)
            advisory = (self.target.protocol == "nvme" and controller.config.max_temperature == 0
                        and disk_health.thermal_only_health(health))
            need(not health.get("invalid") and (
                record["status"] == 0 and health.get("passed") is True or
                record["status"] == 8 and advisory and health.get("passed") is False
                and obj.get("smartctl", {}).get("exit_status") == 8),
                "current SMART health is incomplete or adverse")
            if self.target.protocol == "ata":
                need(all(key in health.get("attributes", {}) and health_observation.ata_counter_known(health, key)
                         for key in ("5", "197", "198")), "ATA media-counter roles are unknown")
            elif self.target.protocol == "scsi":
                need(all(type(health.get("scsi_uncorrected_" + key)) is int
                         for key in ("read", "write", "verify")), "SCSI uncorrected-counter roles are unknown")
            elif self.target.protocol == "nvme":
                need(all(type(health.get(key)) is int for key in ("critical_warning", "media_errors", "num_err_log_entries")),
                     "NVMe media/error-counter roles are unknown")
            else:
                need(False, "unsupported SMART protocol")
            failures, warnings = disk_health.absolute_health(health)
            need(not failures and all(advisory and isinstance(note, disk_health.TemperatureAdvisory)
                                      for note in warnings)
                 and disk_health.selftest_state(obj, self.target.protocol)[0] is not True,
                 "independent health/activity questions are unresolved")
            samples.append(health)
            health_records.append(record)
        earliest_read = min(row["provenance"]["started_monotonic"] for row in stable_records + accepted_records + extra_records)
        latest_read = max(row["provenance"]["finished_monotonic"] for row in stable_records + accepted_records + extra_records)
        need(health_records[0]["provenance"]["finished_monotonic"] <= earliest_read
             and latest_read <= health_records[-1]["provenance"]["started_monotonic"],
             "health observations do not bracket recovery")
        failures, warnings = disk_health.compare_health(*samples)
        # Each individual observation above already checked that any
        # TemperatureAdvisory belongs to an unguarded NVMe-only indication.
        need(not failures and all(isinstance(note, disk_health.TemperatureAdvisory) for note in warnings),
             "new or uncomparable health evidence prevents closure")

        other = [row for row in self.open_findings() if row["id"] != finding["id"] and
                 row["category"] in ("path-or-media", "media", "connection", "kernel-attribution", "diagnostic-capability",
                                     "temperature", "firmware-temperature", "existing-operation")]
        need(not other, "another material incident remains open")
        kernel_id = evidence.get("kernel_id")
        if not kernel_id:
            need(kernel_id == "" and self.runner.simulated is True and original.provenance.simulated is True
                 and all(row["provenance"]["simulated"] is True for row in stable_records + accepted_records + extra_records + health_records),
                 "live incident requires a complete structured kernel observation")
        else:
            source, record = terminal(kernel_id, health_records[-1]["provenance"]["finished_monotonic"])
            argv = source.argv
            need(Path(argv[0]).name == "journalctl" and argv[1:2] == ["--dmesg"] and len(argv) == 7
                 and argv[2].startswith("--boot=") and argv[3].startswith("--after-cursor=")
                 and argv[4:] == ["--no-pager", "-o", "json"] and not source.stderr.strip(),
                 "kernel receipt is not a complete structured interval query")
            boot, cursor = argv[2].partition("=")[2], argv[3].partition("=")[2]
            need(bool(re.fullmatch(r"[0-9a-f]{32}", boot)) and bool(cursor),
                 "kernel boot or cursor is missing")
            # Verify cursor came from this invocation before original read.
            boundary = ["journalctl", "--dmesg", "--no-pager", "--show-cursor", "-n", "0", "-o", "json"]
            matches = []
            for candidate in self.runner._terminal_sources.values():
                if candidate.argv != boundary or command_output.journal_cursor(candidate.stdout) != cursor:
                    continue
                try:
                    row = self.source(candidate, successful=True)
                except runtime_errors.CheckError:
                    continue
                if row["provenance"]["finished_monotonic"] <= original_record["provenance"]["started_monotonic"]:
                    matches.append(row)
            need(bool(matches), "kernel cursor is not tied to the pre-fault boundary")
            records, gaps = storage_state.kernel_records(source.stdout, boot, structured=True)
            need(not gaps and all(not storage_state.kernel_fault_line(row["message"])
                 or storage_state.kernel_event_scope(row["message"], device) in ("other", "boilerplate")
                 for row in records), "kernel interval contains unresolved fault or evidence gaps")

    def open_findings(self):
        return [copy.deepcopy(item) for item in self._findings if item["state"] not in self.CLOSED_STATES]

    def record_range(self, kind, start, length, source=None, step="", scope=None, dependencies=()):
        if kind not in self.COVERAGE_FIELDS:
            raise runtime_errors.CheckError("Unknown coverage kind: " + str(kind))
        ranges = result_model.merge_ranges(self._ranges.get(kind, []), start, length, self.capacity)
        if self.strict:
            self._validated_scope(start, length, scope)
            logical = self.target.logical
            if step in self._obligations:
                expected, lo, count = self._obligations[step]
                if scope != expected or not lo <= start < start + length <= lo + count:
                    raise runtime_errors.CheckError("Completion differs from the bound stage interval or endpoint")
            if step in self._stages:
                raise runtime_errors.CheckError("A completed stage cannot acquire new proof")
            sources = list(source) if isinstance(source, (list, tuple)) else [source]
            records = [self.source(item, since=self.not_before) for item in sources]
            ids = [item["command_id"] for item in records]
            if not ids or len(set(ids)) != len(ids):
                raise runtime_errors.CheckError("Completion sources are missing or duplicated")
            if any(previous["provenance"]["finished_monotonic"] > current["provenance"]["started_monotonic"]
                   for previous, current in zip(records, records[1:])):
                raise runtime_errors.CheckError("Completion commands were not captured in their required sequence")
            source_key = (kind, tuple(ids))
            if source_key in self._range_sources:
                raise runtime_errors.CheckError("This command already supplied that completion kind")
            predicate = completion_checks.validate_range_completion(kind, start, length, sources, scope, self.target, step)
            if step == "read" and kind in ("write", "persist", "compare"):
                from . import local_remedy
                local_remedy.validate_read_stage_mutation_proof(self, kind, start, length, sources)
            if any(identifier in self._source_steps and self._source_steps[identifier] != step for identifier in ids):
                raise runtime_errors.CheckError("A native observation cannot supply evidence to another stage")
            observed_at = records[0]["provenance"]["started_monotonic"]
            # A delayed proof cannot be applied to content already changed by
            # another admitted effect. A combined sample's own generation
            # legitimately proves its write, read and CRC comparison together.
            if any(self._overlap(start, length, effect) and effect["started"] > observed_at for effect in self._effects):
                raise runtime_errors.CheckError("Completion source predates a newer overlapping effect generation")
            mutation = (predicate in ("fio-crc32c-write-and-readback", "dd-exact-zero-write",
                                     "explicit-deallocation-and-device-barriers"))
            if mutation and ids[0] not in self._effect_by_command:
                # Strict ledger fixtures can present captured mutations
                # directly. Live Execution registers all effect intents first.
                generation = self.note_effect(step, start, length, scope, records[0]["argv"], observed_at)
                self.bind_effect(generation, sources[0])
            if mutation:
                effect = self._effect_by_command[ids[0]]
                if (effect["step"] != step or effect["scope"] != scope or
                        (effect["start"], effect["end"]) != (start, start + length)):
                    raise runtime_errors.CheckError("Captured effect differs from stage or range proof")
            dependency_ids = []
            for dependency in dependencies:
                match = self._completion_by_id.get(dependency)
                if (match is None or match["kind"] != "write" or match["range_start"] != start or
                        match["range_bytes"] != length or match["step"] != step or match["scope"] != scope or
                        self._current_fragments.get(dependency) != [(start, start + length)] or
                        match["content_generations"] != self._content_generations(start, length)):
                    raise runtime_errors.CheckError("Persistence must reference the accepted write of this exact range")
                if match["completed_monotonic"] > records[0]["provenance"]["started_monotonic"]:
                    raise runtime_errors.CheckError("Persistence barrier predates its write completion")
                dependency_ids.append(dependency)
            if kind == "persist" and len(dependency_ids) != 1:
                raise runtime_errors.CheckError("Persistence needs one exact accepted-write dependency")
            record = {"id": "E%04d" % (len(self._completions) + 1), "kind": kind,
                "step": step, "predicate": predicate, "range_start": start, "range_bytes": length,
                "logical": logical, "capacity": self.capacity, "target_epoch": self.target.epoch,
                "scope": copy.deepcopy(scope), "source_observation_ids": ids,
                "dependencies": dependency_ids, "completed_monotonic": records[-1]["provenance"]["finished_monotonic"],
                "content_generations": self._content_generations(start, length),
                "time": self.timestamp()}
            self._range_sources.add(source_key)
            for identifier in ids:
                self._source_steps[identifier] = step
            self._completion_by_id[record["id"]] = record
            self._completions.append(record)
            self._current_fragments[record["id"]] = [(start, start + length)]
            key = (step, kind)
            for mapping, map_key in ((self._current_ranges, kind),
                                     (self._current_stage_ranges, key),
                                     (self._stage_ranges, key)):
                mapping[map_key] = result_model.merge_ranges(mapping.get(map_key, []), start, length, self.capacity)
            self.outcome.current_coverage = copy.deepcopy(self._current_ranges)
        else:
            record = None
        self._ranges[kind] = ranges
        self.outcome.coverage[kind] = copy.deepcopy(ranges)
        counter = self.COVERAGE_FIELDS[kind]
        if counter is not None:
            setattr(self.outcome, counter, result_model.coverage_bytes(ranges))
        if record is not None:
            if len(self.outcome.completion_records) == len(self._completions) - 1:
                self.outcome.completion_records.append(copy.deepcopy(record))
            else:
                self.publish_completion()
            if self.runner is not None:
                self.runner.ui.event("coverage.accepted", record, "debug")
        return copy.deepcopy(record)

    def record_stage(self, key, predicate, sources, details, limited=False, since=None, *, temperature_policy=None):
        if key in self._stages or completion_checks.STAGE_PREDICATES.get(key) != predicate or type(limited) is not bool or not isinstance(details, dict):
            raise runtime_errors.CheckError("Stage completion is duplicated or has no supported evidence predicate")
        observations = [self.source(item, successful=False,
            since=None if key == "baseline" else since) for item in sources]
        identifiers = [item["command_id"] for item in observations]
        if len(set(identifiers)) != len(identifiers):
            raise runtime_errors.CheckError("Stage completion contains duplicate sources")
        if any(not item["complete"] or item["actor_state"] != "terminated" or item["cleanup_causes"] for item in observations):
            raise runtime_errors.CheckError("Stage completion has incomplete or unresolved native evidence")
        if not limited:
            needed = {"zero": ("write", "persist"), "compare": ("compare",), "read": ("read",), "discard": ("deallocate",)}.get(key)
            if needed and (not self._stage_full(key, needed)
                           or key in ("zero", "read", "compare") and not self.current_host_pass(key)):
                raise runtime_errors.CheckError("Stage completion lacks its exact independently recorded full range")
            if key in ("front", "tail"):
                if key not in self._obligations:
                    raise runtime_errors.CheckError("Sample completion lacks a bound planned interval")
                _scope, start, length = self._obligations[key]
                if any(self._obligation_ranges(key, kind) != [(start, start + length)]
                       for kind in ("write", "read", "compare", "persist")):
                    raise runtime_errors.CheckError("Sample completion lacks exact current write, readback, comparison or persistence evidence")
            proof_ids = {identifier for row in self._completions if row["kind"] != "stage" and row["step"] == key
                         and self._current_fragments.get(row["id"])
                         for identifier in row["source_observation_ids"]}
            for identifier in sorted(proof_ids & self._retained.get(key, set())):
                # Only a still-current range of this invocation can supply
                # an earlier source. New observations still obey "since".
                self.source(identifier, since=self.not_before)
                if identifier not in identifiers:
                    identifiers.append(identifier)
            if not proof_ids.issubset(identifiers):
                raise runtime_errors.CheckError("Stage completion omits its accepted native range proof")
            if key not in ("baseline", "post", "remove") and not observations:
                raise runtime_errors.CheckError("Stage completion has no owned command observations")
            if key == "prepare" and details.get("reconciled_gpt", []) != list(self._gpt.values()):
                raise runtime_errors.CheckError("Preparation evidence differs from retained GPT observations")
            cleanup_scope = None
            if key == "teardown":
                cleanup_scope = (self._obligations.get("front", (None,))[0] or
                                 self._stages.get("filesystem", {}).get("details") or
                                 self._verification_cleanup_scope)
                if not cleanup_scope or not cleanup_scope.get("endpoint") or not cleanup_scope.get("parent_endpoint"):
                    raise runtime_errors.CheckError("Cleanup lacks the previously bound scratch range")
            completion_checks.validate_stage_completion(key, sources, details, self.target, cleanup_scope,
                                                        temperature_policy=temperature_policy)
            if key == "teardown" and "refresh_timeout" in details:
                failed = self.runner.terminal_source(details["refresh_timeout"])
                self.source(failed, successful=False, since=sources[7].provenance.finished_monotonic)
                if (len(sources) != 11 or failed.provenance.finished_monotonic > sources[-3].provenance.started_monotonic
                        or not completion_checks.clean_refresh_timeout(failed, cleanup_scope["parent_endpoint"])):
                    raise runtime_errors.CheckError("Cleanup deadline is incomplete or out of order")
        row = {"id": "E%04d" % (len(self._completions) + 1), "kind": "stage", "step": key,
            "predicate": predicate, "target_epoch": self.target.epoch, "limited": limited,
            "source_observation_ids": identifiers, "details": copy.deepcopy(details), "time": self.timestamp()}
        if key == "post" and details.get("health_source_id"):
            self._post_values = copy.deepcopy(self.outcome.final_health)
            row["details"]["generation"] = len(self._effects)
        self._stages[key] = copy.deepcopy(row)
        self._completion_by_id[row["id"]] = row
        self._completions.append(row)
        self.publish_completion()
        if self.runner is not None:
            self.runner.ui.event("stage.accepted", row, "debug")
        return copy.deepcopy(row)

    def reopen(self, run):
        """Retire current post once. Only unfinished work may be reopened."""
        from . import pending_work
        if (not pending_work.valid_revision(run) or any(k in self._stages for k in run[:-1])
                or not self.current_post()):
            raise runtime_errors.AuthorityConflict("Stale or unsupported continuation")
        del self._stages["post"]
        self._post_values = None
        self.outcome.final_health = {}
        self.outcome.final_observation = {}
        for key in run[:-1]:
            if key in pending_work.HOST_STEPS:
                self._retained[key] = {identifier for row in self._completions if row["kind"] != "stage"
                    and row["step"] == key and self._current_fragments.get(row["id"])
                    for identifier in row["source_observation_ids"]}
                self._obligations.pop(key, None)
                self._shortened.discard(key)
                if key == "read" and self.shortened_zero in ("partial", "not-started"):
                    self._shortened.discard("zero")
                self._fast_order = False
            self.outcome.surface.pop(key, None)
        self.outcome.skipped[:] = [k for k in self.outcome.skipped if k not in run]
        self.publish_completion()

    def current_post(self):
        post = self._stages.get("post")
        if not post or not self.strict or not self._post_values:
            return False
        details = post["details"]
        if (post["target_epoch"] != self.target.epoch or details.get("generation") != len(self._effects)
                or self._post_values != self.outcome.final_health):
            return False
        source = details.get("health_source_id")
        if not source or source not in post["source_observation_ids"]:
            return False
        position, material = completion_checks.final_observation_order(
            self.runner.observations, source, detached="remove" in self._stages)
        return (position > material and position == details.get("source_sequence")
                and material == details.get("last_material_sequence"))

    def post_receipt(self, attempted, reason):
        if self.current_post():
            post = self._stages["post"]
            return dict(post["details"], state="current", target_epoch=post["target_epoch"])
        return {"state": "attempted-unavailable" if attempted else "prohibited",
                "reason": str(reason), "target_epoch": self.target.epoch if self.target else ""}

    def missing_requirements(self, required, ignore_remove=False):
        if self.strict:
            self.publish_completion()
        complete = {key for key in self.outcome.completed if ":" not in key}
        required = set(required) - ({"remove"} if ignore_remove else set())
        missing = required - complete
        if self.strict and "post" in required and not self.current_post():
            missing.add("post")
        def exact_capacity(value):
            return type(value) is int and type(self.capacity) is int and self.capacity > 0 and value == self.capacity
        checks = (("zero", exact_capacity(self.outcome.full_written_bytes) and exact_capacity(self.outcome.persisted_bytes)),
                  ("read", exact_capacity(self.outcome.read_bytes)),
                  ("compare", exact_capacity(self.outcome.full_compared_bytes)))
        missing.update(key for key, satisfied in checks if key in required and not satisfied)
        return sorted(missing)

    def open_notices(self):
        # Labels may be repeated in any bucket. Only the original occurrence
        # can be settled, once, by the invocation that issued it.
        pending = list(self.outcome.failures)
        settled = set()
        for message in self.outcome.warnings:
            if isinstance(message, disk_health.TemperatureAdvisory) and not self.outcome.thermal_fault:
                continue
            owner = self._warning_owners.get(id(message))
            if owner is not None and owner[0] is message:
                record = owner[1]
                if (record["id"] not in settled and record["state"] in self.CLOSURE_STATES
                        and record["resolution"]):
                    settled.add(record["id"])
                    continue
            pending.append(message)
        return pending + list(self.outcome.limitations)

    def read_dispute(self, origin, start, size, sources):
        """Reconstruct a settled, inconclusive read from owned dispatches."""
        target = self.target
        owner = getattr(self.runner, "recovery_controller", None)
        route = owner.routes.get((origin, target.epoch)) if owner else None
        original = self.runner._terminal_sources.get(origin)
        if (not route or route.original_command != origin or route.attempts != len(sources)
                or not owner.settled_read_observations(route, target, list(sources))
                or not surface_recovery.incident_read_eligible(original, target.logical, self.runner)):
            return ""
        record = self.source(original, successful=False)
        parent = surface_recovery.extent(original.argv, target.logical)
        mode = parent.mode
        scope, base, capacity = self._obligations.get(mode, ({}, -1, 0))
        end = parent.offset + parent.length
        if (mode not in ("read", "compare") or mode == "compare" and not self.current_host_pass("zero")
                or parent.endpoint != scope.get("endpoint") or base != 0
                or not 0 <= parent.offset <= start < start + size <= end <= capacity == self.capacity
                or start % target.logical or size % target.logical):
            return ""
        attempts, controls = [], []
        after = record["provenance"]["finished_monotonic"]
        for identifier in sources:
            result = self.runner._terminal_sources.get(identifier)
            if (result is None or result.recovery_route_id != route.identifier
                    or result.recovery_owner_id != owner.identifier or result.dispatch_receipt is None
                    or result.dispatch_receipt != owner.dispatch_receipts.get(result.dispatch_receipt.reservation_id)):
                return ""
            row = self.source(result, successful=False, since=after)
            after = row["provenance"]["finished_monotonic"]
            native = surface_recovery.extent(result.argv, target.logical)
            lo, count = native.offset, native.length
            if (native.mode != mode or native.endpoint != parent.endpoint
                    or result.argv[0] != original.argv[0] or lo < parent.offset or lo + count > end):
                return ""
            exact = not surface_recovery.incident_read_eligible(result, target.logical)
            if exact:
                self.source(result)
                for kind in ("read", "compare") if mode == "compare" else ("read",):
                    completion_checks.validate_range_completion(kind, lo, count, [result], scope, target, mode)
                if command_output.native_warning_lines(result):
                    return ""
            if lo + count <= start or lo >= start + size:
                controls.append((lo, lo + count))
            attempts.append((lo, count, exact))
        # Both outside intervals must be observed exactly once. At a device
        # edge two distinct adjacent controls may partition a single side.
        cursor = parent.offset
        for lo, hi in sorted([*controls, (start, start + size)]):
            if lo != cursor:
                return ""
            cursor = hi
        if cursor != end:
            return ""
        return completion_checks.read_dispute_reason(start, size, target.logical, attempts)

    def _read_digest(self, origin, sources):
        digest = hashlib.sha256()
        for identifier in (origin, *sources):
            row = self.source(identifier, successful=False)
            digest.update(json.dumps(row, sort_keys=True, ensure_ascii=True).encode("ascii"))
        return digest.hexdigest()

    def retain_read_dispute(self, origin, start, size, sources, message):
        """Bind the reviewed route to immutable observations before releasing native handles."""
        code = self.read_dispute(origin, start, size, sources)
        if code:
            if code == "no-control":
                message += ". The one-block request has no independent in-scope control."
            elif code == "logical-block":
                message += ". A read failed at one logical block. No smaller aligned probe exists."
            elif code == "failed-validation":
                message += ". The whole range failed validation after smaller probes."
            else:
                message += ". An exact read failed after earlier success on the same path."
            self._read_disputes[origin] = (start, size, tuple(sources), self.generation, message,
                                          self._read_digest(origin, sources), code)
        return code, message

    def _only_read_dispute(self, missing, notices):
        if (missing not in (("read",), ("compare",)) or len(self._read_disputes) != 1 or len(notices) != 1
                or self.outcome.partial_io_unknown or self.outcome.failures or not self.current_post()
                or self.runner.active is not None or self.runner.firmware_actor or self.runner.internal_actor):
            return False
        origin, (start, size, sources, generation, message, digest, code) = next(iter(self._read_disputes.items()))
        mode = missing[0]
        expected = tuple((a, b) for a, b in ((0, start), (start + size, self.capacity)) if a < b)
        findings = self.open_findings()
        if (generation != self.generation or notices[0] is not message or len(findings) != 1
                or self.stage_current_ranges(mode, mode) != expected or self.stage_current_ranges(mode, "read") != expected
                or mode == "compare" and not self.current_host_pass("zero")
                or any(row["status"] != ("LIMITED" if row["key"] == mode else "COMPLETE")
                       and row["status"] != "NOT NEEDED" for row in self.outcome.stage_results)):
            return False
        finding = findings[0]
        owner = getattr(self.runner, "recovery_controller", None)
        route = owner.routes.get((origin, self.target.epoch)) if owner else None
        return (finding["step"] == mode and finding["target_epoch"] == self.target.epoch
                and finding["category"] in ("path-or-media", "surface-count") and finding["state"] == "unresolved"
                and finding["source_observation_ids"] == [origin]
                and self.command_record(finding["evidence"])["command_id"] == origin
                and route is not None and route.original_command == origin and route.attempts == len(sources)
                and owner.settled_read_observations(route, self.target, list(sources))
                and self._read_digest(origin, sources) == digest and code)

    def record_check_limit(self, sources, checks, child, endpoint, parent):
        """Only a proved format and persistence followed by silent read deadlines."""
        prepared = self._stages.get("prepare", {})
        if (self.verification_gap or not prepared or prepared["limited"]
                or prepared["details"].get("child") != child or not self._effects
                or self._effects[-1]["step"] != "filesystem" or len(sources) != 3
                or Path(sources[0].argv[0]).name not in ("mkfs.ext4", "mke2fs")
                or sources[0].argv[-1] != endpoint or len(checks) < 2):
            return False
        recorded = [self.source(row, since=self.not_before) for row in sources]
        if recorded[0]["command_id"] != self._effects[-1]["command_id"]:
            return False
        completion_checks.validate_barrier_commands([row.argv for row in sources[1:]],
            {"endpoint": endpoint, "parent_endpoint": parent}, self.target)
        ids = []
        for result in checks:
            if (result.argv != ["e2fsck", "-f", "-n", endpoint]
                    or not command_contracts.exact_repeat_allowed("verification-repeat", result)):
                return False
            ids.append(self.source(result, successful=False, since=self.not_before)["command_id"])
        # A valid earlier flush of this same endpoint cannot persist a later format.
        expected = [row["command_id"] for row in recorded] + ids
        wanted = set(expected)
        observed = [key for key, _ in self.runner.observations.command_order() if key in wanted]
        if len(wanted) != len(expected) or observed != expected or not self._only_check_timeouts(ids):
            return False
        self.verification_gap = tuple(ids)
        self._verification_cleanup_scope = {"endpoint": endpoint, "parent_endpoint": parent}
        self.runner.ui.event("procedure.unverified", {"step": "filesystem", "checks": ids,
            "effects": [row["command_id"] for row in recorded], "remaining": ["teardown", "post"]}, "debug")
        return True

    def _only_check_timeouts(self, ids):
        rows = self.open_findings()
        return (len(rows) == len(ids) and all(row["step"] == "filesystem" and row["category"] == "timeout"
                and row["state"] == "unresolved" and row["source_observation_ids"] == [source]
                and self.command_record(row["evidence"])["command_id"] == source
                for row, source in zip(rows, ids)))

    def _initial_health_restriction(self, reviewed, notices):
        """Explain a refusal before testing only from two owned reports and a settled post."""
        rows, out = self.open_findings(), self.outcome
        if (len(rows) != 1 or rows[0]["category"] != "health-admission" or rows[0]["step"] != "setup"
                or not reviewed or not self.strict or self._effects or out.partial_io_unknown or out.mutation_attempted
                or self.runner.active or self.runner.internal_actor or self.runner.firmware_actor
                or set(self._stages) != {"post"} or not self.current_post() or not out.stage_results
                or any(row["key"] != "post" and (row["attempted"] or row["status"] != "NOT RUN")
                       for row in out.stage_results)):
            return False
        problem = rows[0]
        pair = [problem["evidence"].get("intake_command_id")] + problem["source_observation_ids"]
        if len(pair) != 2 or pair[0] == pair[1]:
            return False
        try:
            intake, current = (self.runner.terminal_source(i) for i in pair)
            earlier, later = (self.source(r)["provenance"] for r in (intake, current))
            if (later != problem["evidence"].get("provenance")
                    or earlier["finished_monotonic"] > later["started_monotonic"]
                    or any(Path(r.argv[0]).name != "smartctl" or "--json=o" not in r.argv for r in (intake, current))):
                return False
            first, second = (disk_health.smart_response(r) for r in (intake, current))
        except runtime_errors.CheckError:
            return False
        before, after = map(health_observation.decode_health, (first, second))
        failures, warnings = disk_health.compare_health(before, after)
        if failures or list(notices) != list(warnings) + [problem["summary"]]:
            return False
        return bool(warnings or command_output.current_smart_conflict(second, current, ()))

    def _start_health_restriction(self):
        """Require the actual conflicting start, settled test and current post."""
        rows = self.open_findings()
        if (len(rows) != 1 or rows[0]["category"] != "firmware-start-health"
                or self.outcome.partial_io_unknown or not self.current_post()
                or self.outcome.failures != [rows[0]["summary"]]):
            return False
        problem, step = rows[0], rows[0]["step"]
        stage = self._stages.get(step)
        if not stage or stage["limited"] or step not in ("short", "long"):
            return False
        evidence = problem["evidence"]
        record = self.command_record(evidence)
        result = models.CommandResult(record["argv"], record["status"], evidence["stdout"], evidence["stderr"])
        return (record["command_id"] in stage["source_observation_ids"]
                and command_contracts.firmware_test_kind(result.argv) == step
                and bool(disk_health.firmware_start_health(result)))

    def _explained_restrictions(self, reviewed, missing, notices, telemetry_limits):
        """Require positive evidence for each refusal. Never excuse lost proof."""
        out = self.outcome
        if (not reviewed or not self.current_post() or out.failures or out.partial_io_unknown or
                not out.stage_results or any(f["category"] not in ("capability", "required-capability")
                                             for f in self.open_findings())):
            return False
        states = {step.key: step.state for step in reviewed.operations()}
        terminals = {row["key"]: row["status"] for row in out.stage_results}
        if any(status not in ("COMPLETE", "NOT NEEDED", "LIMITED", "UNAVAILABLE")
               for status in terminals.values()):
            return False
        for key in missing:
            if key in terminals:
                if terminals[key] not in ("LIMITED", "UNAVAILABLE"):
                    return False
            elif states.get(key) not in ("OFF", "UNSUPPORTED", "BLOCKED", "PROHIBITED"):
                return False
        if missing:
            return True
        # An arbitrary late warning cannot become a known workshop limit.
        # Reproduce each notice from the accepted health or bound telemetry.
        health = disk_health.compare_health(out.final_health, out.final_health)[1]
        return bool(notices) and all(item in health or item in telemetry_limits for item in notices)

    def assess(self, required, profile, transfer_required=False, intended_system_pending=(),
               diagnostics_requested=False, reviewed=None, telemetry_limits=()):
        self.publish_findings()
        missing = tuple(self.missing_requirements(required))
        fast = (len(missing) == 1 and self._shortened == set(missing)
                and profile in ("hdd", "ssd") and self.fast_ready())
        if fast:
            missing = ()
        notices = tuple(self.open_notices())
        # Required system acceptance is retained in the assessment, but it is
        # distinct from a failed/incomplete local operation. Only a declared
        # transfer can use this distinction; no acceptance gap becomes PASS.
        blocking_notices = tuple(item for item in notices if not (
            transfer_required is True and item in intended_system_pending))
        findings = tuple(item["id"] for item in self.open_findings())
        out = self.outcome
        skipped_surface = {row.get("key") for row in out.stage_results
                           if row.get("status") == "SKIPPED" and row.get("attempted") is True
                           and row.get("key") in ("zero", "read", "compare")}
        skip_gaps = skipped_surface | ({"compare"} if "zero" in skipped_surface else set())
        deliberate_skip_only = (bool(skipped_surface) and bool(findings) and not out.failures
                                and not blocking_notices and not self.verification_gap and self.current_post()
                                and set(missing) <= skip_gaps
                                and all(f["category"] == "operator" for f in self.open_findings()))
        dispute = ""
        if out.session_failures or out.internal_errors:
            verdict, disposition = "DISKTEST ERROR — INTERNAL ERROR", "error-incomplete"
        elif out.session_interrupted or out.disposition == "interrupted":
            verdict, disposition = "INCOMPLETE — INTERRUPTED", "interrupted"
        elif out.stopped_unsafe:
            verdict, disposition = "STOPPED UNSAFE", "stopped-unsafe"
        elif out.media_failed:
            verdict, disposition = "FAIL DRIVE", "fail-drive"
        elif out.thermal_fault:
            verdict, disposition = "BLOCKED — THERMAL", "error-thermal"
        elif out.path_fault:
            verdict, disposition = "BLOCKED — CONNECTION", "error-connection"
        elif (profile == "inventory" and diagnostics_requested and not transfer_required and
              not out.failures and not out.mutation_attempted and
              [(row["key"], row["status"] in ("COMPLETE", "LIMITED")) for row in out.stage_results]
              == [("baseline", True), ("post", True)]):
            verdict, disposition = "DIAGNOSTICS COMPLETE", "diagnostics-complete"
        elif profile == "inventory":
            verdict = ("STOP — DIAGNOSTICS ONLY" if transfer_required is True
                       else "BLOCKED — DIAGNOSTICS ONLY")
            disposition = "stop-diagnostics" if transfer_required is True else "error-diagnostics"
        elif out.unsuccessful_firmware:
            verdict, disposition = "HOLD — FIRMWARE RESULT REQUIRES REVIEW", "hold"
        elif any(item["category"] == "scsi-non-medium" for item in self.open_findings()) and not out.failures:
            verdict, disposition = "HOLD — SCSI COMMAND OR PATH REVIEW REQUIRED", "hold"
        elif deliberate_skip_only:
            verdict, disposition = "BLOCKED — OPERATOR SKIPPED SURFACE EVIDENCE", "blocked-requirements"
        elif out.partial_io_unknown and not (missing or blocking_notices or findings):
            verdict, disposition = "HOLD — UNRESOLVED I/O EFFECTS", "hold"
        elif (self.verification_gap and "filesystem" in missing and not out.failures and not out.partial_io_unknown
              and self._only_check_timeouts(self.verification_gap) and self.current_post()
              and "teardown" in self._stages and not self._stages["teardown"]["limited"]):
            verdict, disposition = "BLOCKED — FILESYSTEM CHECK UNAVAILABLE", "blocked-requirements"
        elif self._shortened and (missing or blocking_notices or findings or out.partial_io_unknown):
            verdict, disposition = "HOLD — REQUIRED EVIDENCE OUTSTANDING", "hold"
        elif missing or blocking_notices or findings:
            dispute = self._only_read_dispute(missing, blocking_notices) or ""
            if dispute:
                verdict, disposition = "HOLD — READ CAUSE UNRESOLVED", "hold"
            elif self._initial_health_restriction(reviewed, blocking_notices):
                verdict, disposition = "BLOCKED — INITIAL HEALTH EVIDENCE REQUIRES REVIEW", "blocked-requirements"
            elif self._start_health_restriction():
                verdict, disposition = "BLOCKED — CURRENT FIRMWARE HEALTH WARNING", "blocked-requirements"
            elif self._explained_restrictions(reviewed, missing, blocking_notices, telemetry_limits):
                verdict, disposition = "BLOCKED — REQUIRED EVIDENCE OR ACCEPTANCE", "blocked-requirements"
            else:
                verdict, disposition = "DISKTEST ERROR — INCOMPLETE", "error-incomplete"
        elif transfer_required is True:
            verdict, disposition = "STOP — LOCAL CHECKS COMPLETED", "stop-local"
        else:
            verdict, disposition = (("PASS · FAST", "pass-fast") if fast else ("PASS — PROCEDURE COMPLETED", "pass"))
        category = ""
        if disposition in ("pass", "pass-fast"):
            remedies = {event.get("evidence", {}).get("remedy") for row in self._findings
                        if row["state"] == "resolved" for event in row.get("events", [])}
            if "incident-local-remedy" in remedies:
                category = "remediated"
            elif (remedies.intersection(("incident-read-recovery", "settled-surface-resume", "persistence-repeat",
                                         "verification-repeat", "gpt-observed"))
                  or any((row["route"] in dispatch.HEALTH_REPEATS or row["route"] == "layout-observation") and row["state"] == "observed"
                         for row in out.recovery_events)):
                category = "recovered"
            else:
                category = "clean"
        return result_model.OutcomeAssessment(verdict, missing, findings, notices, disposition,
            result_model.DISPOSITION_EXITS[disposition], category, bool(out.media_failed), bool(out.stopped_unsafe), dispute)
