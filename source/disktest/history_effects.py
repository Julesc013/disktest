"""Reconstruct possible effects from a verified job prefix, without device access.

A command terminal settles the host worker. It cannot also settle persistence,
metadata predicates or an autonomous self-test. This reader has no dispatcher.
"""
import hashlib
import json
from pathlib import Path
import re
from types import SimpleNamespace

from . import command_contracts, command_output, completion_checks, health_observation, models, runtime_errors, surface_recovery


EMPTY_NATIVE_OUTPUT = hashlib.sha256(b'{"stderr": "", "stdout": ""}').hexdigest()


def _descriptor(endpoint):
    return isinstance(endpoint, str) and re.fullmatch(r"/proc/self/fd/(?:0|[1-9][0-9]{0,9})", endpoint)


def _effect(argv):
    name, args = Path(argv[0]).name, argv[1:]
    if args in (["--version"], ["--help"], ["-V"], ["--enghelp"], ["--cmdhelp=thread"]):
        return "observe"
    if command_contracts.firmware_test_kind(argv):
        return "firmware"
    if name == "sg_start":
        return "device-state"
    try:
        return command_contracts.command_effect(argv)
    except runtime_errors.CheckError:
        # A newer reader cannot infer safety from an older unknown command.
        return "unclassified"


def _generations(payload, logical):
    """Require a complete, ordered partition of the receipt's byte range."""
    start, end = payload["range_start"], payload["range_start"] + payload["range_bytes"]
    generations = payload.get("content_generations")
    if not isinstance(generations, list) or not generations:
        raise runtime_errors.CheckError("Missing historical content generations")
    minimum = int(payload["kind"] in ("write", "persist", "deallocate"))
    for part in generations:
        if (not isinstance(part, list) or len(part) != 3 or any(type(x) is not int for x in part)
                or part[0] != start or not start < part[1] <= end or part[1] % logical or part[2] < minimum):
            raise runtime_errors.CheckError("Historical generation differs from its range")
        start = part[1]
    if start != end:
        raise runtime_errors.CheckError("Historical generation leaves an uncovered interval")
    return generations


class EffectReview:
    """Retain unresolved effects and candidate command links for the active step."""

    def __init__(self, target, binding=None, *, temperature_policy=None, temperature_receipts=False):
        self.target = target
        self.binding_mode = binding
        self.temperature_policy = temperature_policy
        self.temperature_receipts = temperature_receipts
        self.temperature_source = None
        self.pins = {}
        self.legacy_endpoints = {}
        self.stage_commands = {}
        self.stage_command_settled = {}
        self.cleanup_scope = None
        self.accepted_cleanup_parent = None
        self.accepted_scratch = False
        self.empty_refresh_observations = set()
        self.cleanup_timeouts = set()
        self.cleanup_proofs = {}
        self.cleanup_observation_hashes = {}
        self.scratch_observation_hashes = {}
        self.scratch_guards = {}
        self.scratch_guard_contexts = {}
        self.attributed_scratch_guards = set()
        self.pending = {}
        self.writes = {}
        self.barriers = {}
        self.operations = {}
        self.findings = {}
        self.firmware_starts = set()
        self.gpt = {}
        self.gpt_chronology = {}
        self.persisted = None
        self.sequence = 0
        self.protocol = SimpleNamespace(**{k: target.get(k) for k in
                                      ("protocol", "controller", "nsid", "sg", "path", "logical", "physical", "size", "major_minor", "identity")})
        self.child = None

    def binding(self, kind, payload, step):
        endpoint, path = payload.get("endpoint"), payload.get("path")
        if kind == "target.unpin":
            if (endpoint not in self.pins or self.pins[endpoint]["path"] != path
                    or payload.get("binding_epoch") != self.target["epoch"]):
                raise runtime_errors.CheckError("Unmatched historical descriptor release")
            del self.pins[endpoint]
            return
        role, major = payload.get("role"), payload.get("major_minor")
        if (payload.get("target_epoch") != self.target["epoch"] or not isinstance(path, str) or not path
                or not _descriptor(endpoint)
                or not isinstance(major, str) or not re.fullmatch(r"[0-9]+:[0-9]+", major)
                or endpoint in self.pins or any(p["path"] == path or p["major_minor"] == major for p in self.pins.values())):
            raise runtime_errors.CheckError("Invalid or reused historical descriptor binding")
        if role == "existing":
            if step != "prepare" or self.child or path == self.protocol.path or major == self.target.get("major_minor"):
                raise runtime_errors.CheckError("Unexpected historical source partition")
        else:
            expected = self.target if role == "parent" else self.child if role == "scratch" else None
            if not expected or expected.get("path") != path or expected.get("major_minor") != major:
                raise runtime_errors.CheckError("Descriptor differs from measured target or scratch partition")
        self.pins[endpoint] = dict(path=path, endpoint=endpoint, major_minor=major, role=role)

    def _endpoint(self, role):
        for pin in self.pins.values():
            if pin["role"] == role:
                return pin["endpoint"]
        if self.binding_mode == "pinned-v1":
            return None
        return self.protocol.path if role == "parent" else self.child and self.child["path"]

    def _potential_range(self, kind, native):
        if kind in ("firmware", "device-state"):
            return None
        maximum = self.target["size"]
        if native:
            base = 0
            if self.child and self._endpoint("scratch") == native.endpoint:
                base = self.child["start"]
                maximum = self.child["size"]
            elif native.endpoint != self._endpoint("parent"):
                return [0, maximum]
            if native.offset + native.length <= maximum:
                return [base + native.offset, base + native.offset + native.length]
        return [0, self.target["size"]]

    def _require_endpoint(self, step, argv, epoch):
        """A held descriptor may identify only the role used by this command."""
        name = Path(argv[0]).name
        if name not in ("dd", "fio", "blkdiscard", "parted", "blockdev", "wipefs", "mkfs.ext4",
                        "mke2fs", "e2fsck", "partprobe", "hdparm"):
            return
        for argument in argv[1:]:
            endpoint = argument.partition("=")[2] if "=" in argument else argument
            if not endpoint.startswith("/proc/self/fd/"):
                continue
            if endpoint not in self.pins or epoch != self.target["epoch"]:
                raise runtime_errors.CheckError("Command uses an unbound historical descriptor")
        # The activated pin must be the expected parent or child, even
        # when a different descriptor also points at a valid block node.
        if name in ("mkfs.ext4", "mke2fs", "e2fsck"):
            valid = step == "filesystem" and argv[-1] == self._endpoint("scratch")
        elif name == "parted":
            valid = step == "prepare" and len(argv) > 2 and argv[2] == self._endpoint("parent")
        elif name == "wipefs" and "--all" in argv:
            if step == "prepare":
                valid = (self.pins.get(argv[-1], {}).get("role") == "existing" if self.pins else
                         self.binding_mode == "named" and argv[-1] != self.protocol.path)
            else:
                child_open = any(row["role"] == "scratch" for row in self.pins.values())
                expected = self._endpoint("scratch" if child_open else "parent")
                valid = step == "teardown" and (argv[-1] == expected or
                    self.binding_mode == "named" and not self.pins and argv[-1] == self._endpoint("scratch"))
        else:
            return
        if not valid:
            raise runtime_errors.CheckError("Metadata command differs from the recorded device role")

    def intent(self, key, step, argv, epoch):
        self.sequence += 1
        kind = _effect(argv)
        if self.accepted_scratch and step == "prepare" and completion_checks.is_partition_refresh(argv):
            raise runtime_errors.CheckError("Historical scratch notification followed its accepted stage")
        if self.temperature_receipts and epoch == self.target["epoch"] and completion_checks.is_scratch_guard(argv, self.protocol):
            self.temperature_source = {"command_id": key, "argv": argv}
        if self.accepted_cleanup_parent and completion_checks.is_parent_refresh(argv, self.accepted_cleanup_parent):
            raise runtime_errors.CheckError("Historical cleanup notification followed its accepted stage")
        if self.binding_mode in ("named", "pinned-v1"):
            self._require_endpoint(step, argv, epoch)
        if step in ("short", "long", "prepare", "teardown", "filesystem", "remove"):
            self.stage_commands[key] = (step, epoch, argv, self.sequence)
        if (step == "teardown" and argv[:2] == ["wipefs", "--all"]
                and self.binding_mode in ("named", "pinned-v1")
                and argv[-1] == self._endpoint("scratch")):
            # Remember the measured scope before releasing the child pin.
            self.cleanup_scope = (self._endpoint("scratch"), self._endpoint("parent"))
        if kind != "observe" or argv[0] in ("dd", "fio"):
            self.operations[key] = (step, argv, epoch, self.sequence, set())
        if kind == "observe":
            if (self.writes or step in ("prepare", "discard")) and argv[0] in (
                    "blockdev", "hdparm", "sg_sync", "nvme"):
                self.barriers[key] = [self.sequence, step, argv, None, epoch]
            return
        native = (surface_recovery.checked_extent(argv, self.target["logical"])
                  if kind == "payload-write" else None)
        self.pending[key] = dict(command_id=key, step=step, effect=kind, phase="intent",
                                 target_epoch=epoch, potential_range=self._potential_range(kind, native),
                                 endpoint=native.endpoint if native else "",
                                 offset=native.offset if native else None,
                                 length=native.length if native else None)

    def advance(self, key, phase, payload):
        source = self.temperature_source
        if source is not None and source["command_id"] == key:
            if (phase == "observed" and payload.get("complete") is True and payload.get("actor_state") == "terminated"
                    and not payload.get("cleanup_causes") and type(payload.get("status")) is int and payload["status"] >= 0):
                raw = payload.get("raw_reference")
                source.update(status=payload["status"], digest=raw.get("sha256") if isinstance(raw, dict) else None)
            if phase == "settled":
                source["settled"] = ("status" in source and payload.get("status") == source["status"]
                    and payload.get("actor_state") == "terminated" and not any(payload.get(flag) for flag in
                        ("interrupted", "timed_out", "skipped", "capture_truncated", "stalled", "cleanup_causes")))
        stage = self.stage_commands.get(key)
        if phase == "observed" and stage:
            step, epoch, argv, _ = stage
            raw = payload.get("raw_reference")
            digest = raw.get("sha256") if isinstance(raw, dict) else None
            if step == "prepare" and argv[0] == "lsblk" and epoch == self.target["epoch"]:
                self.scratch_observation_hashes[key] = digest
            if (step == "prepare" and completion_checks.is_scratch_guard(argv, self.protocol) and
                    payload.get("complete") is True and payload.get("actor_state") == "terminated" and
                    not payload.get("cleanup_causes") and type(payload.get("status")) is int and payload["status"] >= 0):
                self.scratch_guards[key] = (payload["status"], digest)
                if epoch != self.target["epoch"]:
                    self.scratch_guard_contexts[key] = payload.get("target_context")
            if step == "teardown" and epoch == self.target["epoch"] and self.cleanup_scope:
                if completion_checks.is_parent_refresh(argv, self.cleanup_scope[1]) and digest == EMPTY_NATIVE_OUTPUT:
                    self.empty_refresh_observations.add(key)
                elif argv[0] == "lsblk" or argv[:2] == ["wipefs", "--json"]:
                    self.cleanup_observation_hashes[key] = digest
        if phase == "settled":
            self.sequence += 1
            if key in self.barriers:
                self.barriers[key][3] = self.sequence
            if key in self.stage_commands:
                self.stage_command_settled[key] = self.sequence
            if key in self.scratch_guards and (payload.get("status") != self.scratch_guards[key][0] or
                    payload.get("actor_state") != "terminated" or any(payload.get(flag) for flag in
                    ("interrupted", "timed_out", "skipped", "capture_truncated", "stalled", "cleanup_causes"))):
                del self.scratch_guards[key]
                self.scratch_guard_contexts.pop(key, None)
            if key in self.empty_refresh_observations:
                self.empty_refresh_observations.discard(key)
                if (payload.get("stop_kind") == "timeout" and payload.get("timed_out") is True
                        and payload.get("actor_state") == "terminated" and payload.get("failure_causes") == ["timeout"]
                        and not any(payload.get(flag) for flag in ("capture_truncated", "skipped", "stalled",
                                                                  "cleanup_causes", "evidence_finalization_error"))):
                    self.cleanup_timeouts.add(key)
        effect = self.pending.get(key)
        if effect is None:
            return
        if effect["effect"] == "firmware":
            if (phase == "observed" and payload.get("complete") is True and not payload.get("cleanup_causes")
                    and command_contracts.accepted_test_start(payload.get("status"), self.protocol.protocol)):
                self.firmware_starts.add(key)
            if phase == "settled" and (payload.get("actor_state") != "terminated" or payload.get("cleanup_causes")
                    or any(payload.get(flag) for flag in ("interrupted", "timed_out", "skipped", "capture_truncated", "stalled"))):
                self.firmware_starts.discard(key)
        if phase == "settled" and payload["actor_state"] == "not-launched":
            self._retire(key)
        else:
            effect["phase"] = phase
            if phase == "settled":
                step, argv, epoch, _, uses = self.operations[key]
                self.operations[key] = step, argv, epoch, self.sequence, uses

    def _retire(self, key):
        del self.pending[key]
        del self.operations[key]
        self.firmware_starts.discard(key)

    def _barrier_pair(self, sources, step, epoch, after, scope):
        if (not isinstance(sources, list) or len(sources) != 2 or sources[0] == sources[1]
                or any(key not in self.barriers for key in sources)):
            raise runtime_errors.CheckError("Recorded persistence lacks its barrier pair")
        first, last = (self.barriers.pop(source) for source in sources)
        if (not first[3] or not last[3] or not after < first[0] < first[3] < last[0] < last[3]
                or any(row[1] != step or row[4] != epoch for row in (first, last))):
            raise runtime_errors.CheckError("Recorded persistence barriers are out of order or scope")
        completion_checks.validate_barrier_commands([first[2], last[2]], scope, self.protocol)

    def _scope(self, scope):
        path = self._endpoint("parent")
        if self.binding_mode == "legacy" and _descriptor(scope["parent_endpoint"]):
            # RC10/11 stored the literal workload arguments but no pin
            # lifecycle. Verify internal consistency only, never infer custody.
            path = self.legacy_endpoints.setdefault("parent", scope["parent_endpoint"])
            if scope["endpoint"] != path and self.child and _descriptor(scope["endpoint"]):
                child = self.legacy_endpoints.setdefault("scratch", scope["endpoint"])
                if (scope["parent_endpoint"] != path or scope["endpoint"] != child
                        or (scope["base_offset"], scope["extent"]) != (self.child["start"], self.child["size"])):
                    raise runtime_errors.CheckError("Legacy scratch record changed endpoint or geometry")
                return
        if scope["endpoint"] == path:
            bounds = 0, self.target["size"]
        elif self.child and scope["endpoint"] == self._endpoint("scratch"):
            bounds = self.child["start"], self.child["size"]
        else:
            raise runtime_errors.CheckError("Historical proof has no matching measured endpoint")
        if scope["parent_endpoint"] != path or (scope["base_offset"], scope["extent"]) != bounds:
            raise runtime_errors.CheckError("Historical endpoint differs from its recorded parent or child")

    def coverage(self, payload):
        """A write remains disputed until its own dependent persistence record."""
        step, kind, epoch = payload["step"], payload["kind"], payload["target_epoch"]
        sources, scope = payload["source_observation_ids"], payload["scope"]
        dependencies = payload["dependencies"]
        self._scope(scope)
        generations = _generations(payload, self.target["logical"])
        if kind == "persist":
            if len(dependencies) != 1 or dependencies[0] not in self.writes:
                raise runtime_errors.CheckError("Recorded persistence lacks its write")
            key, original, sequence, expected = self.writes.pop(dependencies[0])
            if (scope != original or generations != expected
                    or payload.get("predicate") != "accepted-write-and-device-barriers"):
                raise runtime_errors.CheckError("Recorded persistence differs from the ordered write scope")
            self._barrier_pair(sources, step, epoch, sequence, scope)
            self.persisted = key, self.operations[key]
            self._retire(key)
            if not self.writes:
                self.barriers.clear()
            return
        key = sources[0]
        if key not in self.operations or len(sources) != (3 if kind == "deallocate" else 1):
            raise runtime_errors.CheckError("Recorded data proof lacks its unique native command")
        operation, argv, target, sequence, uses = self.operations[key]
        if operation != step or target != epoch or kind in uses:
            raise runtime_errors.CheckError("Recorded data proof reuses or changes a native operation")
        start, length = payload["range_start"], payload["range_bytes"]
        if kind == "deallocate":
            if (step != "discard" or payload.get("predicate") != "explicit-deallocation-and-device-barriers"
                    or argv != ["blkdiscard", "--verbose", "--offset", str(start), "--length",
                                str(length), scope["endpoint"]]):
                raise runtime_errors.CheckError("Recorded discard differs from its effect")
            self._barrier_pair(sources[1:], step, epoch, sequence, scope)
            self._retire(key)
            return
        predicate = completion_checks.data_predicate(argv, kind, start, length, scope, self.protocol, step)
        if predicate != payload.get("predicate"):
            raise runtime_errors.CheckError("Recorded data predicate differs from its native command")
        uses.add(kind)
        if kind == "write":
            row = self.pending.get(key)
            if not row or row["effect"] != "payload-write" or row["phase"] != "settled":
                raise runtime_errors.CheckError("Recorded write lacks its settled intent")
            row["phase"] = "written"
            self.writes[payload["id"]] = key, scope, self.sequence, generations
        elif predicate == "dd-exact-read" or predicate == "fio-exact-read" or (
                predicate == "fio-zero-pattern-readback" and uses == {"read", "compare"}):
            del self.operations[key]

    def finding(self, kind, payload, successful):
        """Keep the original unsettled effect until a specific remedy closes it."""
        if kind == "finding.created":
            ids = payload.get("source_observation_ids", [])
            if len(ids) == 1 and ids[0] in self.cleanup_timeouts:
                evidence = payload.get("evidence", {})
                if (payload.get("step") != "teardown" or payload.get("category") != "timeout"
                        or payload.get("target_epoch") != self.target["epoch"]
                        or evidence.get("argv") != self.stage_commands[ids[0]][2]):
                    raise runtime_errors.CheckError("Historical cleanup deadline finding differs from its native receipt")
                self.findings[payload["id"]] = (ids[0], "timeout")
                return
            if len(ids) != 1 or ids[0] not in self.pending or ids[0] in successful:
                return
            key = ids[0]
            step, argv, epoch, settled, _ = self.operations[key]
            if (self.pending[key]["phase"] == "settled" and payload.get("step") == step
                    and payload.get("target_epoch") == epoch and payload.get("evidence", {}).get("argv") == argv):
                self.findings[payload["id"]] = (key, payload.get("category"))
            return
        transition = payload.get("transition", {})
        identifier = payload.get("finding_id")
        if transition.get("state") != "resolved" or identifier not in self.findings:
            return
        key, category = self.findings.pop(identifier)
        if key in self.cleanup_timeouts:
            proof = transition.get("evidence", {})
            if (proof.get("remedy") != "cleanup-observed" or self.cleanup_proofs.get(key) != proof.get("stage_receipt")
                    or key not in self.cleanup_proofs or payload.get("target_epoch") != self.target["epoch"]):
                raise runtime_errors.CheckError("Historical cleanup deadline lacks its accepted stage receipt")
            return
        if key not in self.pending:
            return
        step, argv, epoch, settled, _ = self.operations[key]
        proof = transition.get("evidence", {})
        remedy = proof.get("remedy")
        if payload.get("target_epoch") != epoch:
            return
        if (remedy == "settled-surface-resume" and category == "surface-interruption"
                and self.pending[key]["effect"] == "payload-write" and self.persisted):
            replacement, (stage, actual, target, finished, _) = self.persisted
            if (proof.get("provenance", {}).get("command_id") == replacement and finished > settled
                    and stage == step and target == epoch and proof.get("argv") == actual
                    and surface_recovery.allowed_resume(argv, actual, self.protocol)):
                # Several interrupted attempts at the exact same range may
                # share one later verified replacement. Each must match it.
                self._retire(key)
        elif (remedy == "gpt-observed" and category == "timeout" and step == "prepare"
              and argv[:3] == ["parted", "--script", self._endpoint("parent")] and proof.get("failed") == key):
            barriers = proof.get("barriers", [])
            if (proof.get("capacity") != self.protocol.size or proof.get("sector") != self.protocol.logical
                    or type(proof.get("generation")) is not int or proof["generation"] <= 0
                    or not re.fullmatch("[0-9a-f]{64}", str(proof.get("media_sha256")))
                    or not re.fullmatch("[0-9a-f]{32}", str(proof.get("disk_id")))
                    or not all(source in successful for source in barriers)):
                raise runtime_errors.CheckError("Incomplete historical GPT observation")
            self._barrier_pair(barriers, step, epoch, settled,
                               dict(endpoint=self._endpoint("parent"), parent_endpoint=self._endpoint("parent")))
            self.gpt[key] = proof
            self.gpt_chronology[key] = self.sequence

    def temperature_lowered(self, payload):
        source, measured = self.temperature_source, payload.get("limit")
        if (not self.temperature_receipts or self.temperature_policy is None or self.temperature_policy[0] != "auto"
                or self.temperature_policy[1] is None or type(measured) not in (int, float)
                or not 0 < measured < self.temperature_policy[1] or source is None or not source.get("settled")
                or payload.get("command_id") != source["command_id"]):
            raise runtime_errors.CheckError("Historical scratch temperature ceiling lacks its latest settled observation")
        out, err = completion_checks.scratch_guard_body(payload)
        raw = json.dumps({"stdout": out, "stderr": err}, sort_keys=True, ensure_ascii=False).encode("utf-8")
        if source["digest"] != hashlib.sha256(raw).hexdigest():
            raise runtime_errors.CheckError("Historical scratch temperature ceiling differs from its recorded observation")
        report, _ = completion_checks.scratch_guard_report(models.CommandResult(source["argv"], source["status"], out, err), self.protocol)
        if health_observation.decode_health(report).get("temperature_trip") != measured:
            raise runtime_errors.CheckError("Historical scratch temperature ceiling differs from the native trip threshold")
        self.temperature_policy = ("auto", measured)

    def attribute_scratch_guard(self, payload, step):
        """Associate a settled, read-only SMART capture with the same kernel target."""
        key = payload.get("command_id")
        if step != "prepare" or not isinstance(key, str) or key not in self.scratch_guard_contexts:
            return
        captured = self.scratch_guard_contexts[key]
        verified = payload.get("verified_target_context")
        epoch = self.target["epoch"]
        kernel_fields = ("path", "major_minor", "diskseq", "sys_path", "controller", "nsid",
                         "sg", "size", "logical", "physical", "binding")
        if (key in self.attributed_scratch_guards or key not in self.stage_command_settled
                or payload.get("observation_id") != key or payload.get("state") != "target-attribution-verified"
                or payload.get("target_epoch") != epoch or not isinstance(captured, dict)
                or not isinstance(verified, dict) or payload.get("captured_target_context") != captured
                or captured.get("epoch") != self.stage_commands[key][1]
                or captured.get("binding") != "observed-device"
                or captured.get("protocol") not in ("", "unknown", self.target["protocol"])
                or any(captured.get(name) != self.target.get(name) for name in kernel_fields)
                or any(verified.get(name) != self.target.get(name)
                       for name in (*kernel_fields, "epoch", "identity", "protocol"))):
            raise runtime_errors.CheckError("Historical scratch health attribution differs from its settled target observation")
        self.attributed_scratch_guards.add(key)

    def _stage_sources(self, step, sources, successful, details):
        # Only the intervening SMART guard may carry a verified attribution.
        attributed_guard = (sources[-2] if step == "prepare" and "kernel_views" in details
                            and isinstance(sources, list) and len(sources) >= 4 else None)
        if (not isinstance(sources, list) or not sources or len(set(sources)) != len(sources)
                or any(key not in self.stage_commands or self.stage_commands[key][0] != step
                       or (self.stage_commands[key][1] != self.target["epoch"]
                           and (key != attributed_guard or key not in self.attributed_scratch_guards))
                       for key in sources)):
            scope = "scratch stage" if step == "prepare" else "stage"
            raise runtime_errors.CheckError("Historical %s references absent, repeated or unrelated commands" % scope)
        if step in ("short", "long"):
            queries = [self.stage_commands[key][3] for key in sources
                       if self.stage_commands[key][2][0] == "smartctl"
                       and "--json=o" in self.stage_commands[key][2]
                       and self.stage_commands[key][2][-1] == self.protocol.path]
            starts = [self.stage_commands[key][3] for key in sources if key in self.firmware_starts]
            if len(starts) != 1 or len(queries) < 2 or not queries[0] < starts[0] < queries[-1]:
                raise runtime_errors.CheckError("Firmware proof lacks baseline and later target observation")
            return
        required = set(sources)
        if step == "prepare" and "kernel_views" in details and len(sources) >= 4:
            if sources[-2] not in self.scratch_guards:
                raise runtime_errors.CheckError("Historical scratch stage lacks its settled health observation")
            required.discard(sources[-2])
        if not required <= successful:
            raise runtime_errors.CheckError("Metadata proof uses an unsuccessful observation")
        commands = [self.stage_commands[key][2] for key in sources]
        if step == "filesystem":
            if (len(commands) != 4 or details.get("filesystem") != "ext4"
                    or commands[0][0] not in ("mkfs.ext4", "mke2fs") or commands[0][-1] != details.get("endpoint")
                    or commands[-1] != ["e2fsck", "-f", "-n", details["endpoint"]]):
                raise runtime_errors.CheckError("Historical filesystem proof is incomplete")
            completion_checks.validate_barrier_commands(commands[1:3], details, self.protocol)
        if step == "teardown":
            positions = [(self.stage_commands[key][3], self.stage_command_settled.get(key)) for key in sources]
            paired = completion_checks.paired_cleanup(details)
            if ((not paired and details != {"children": [], "signatures": []})
                    or not self.child or any(end is None or start >= end for start, end in positions)
                    or any(prior[1] >= later[0] for prior, later in zip(positions, positions[1:]))):
                raise runtime_errors.CheckError("Historical cleanup lacks ordered receipts or observed scratch topology")
            # The scratch descriptor is released before the parent wipe, but
            # its actual wipe was independently role-checked when admitted.
            if self.binding_mode in ("named", "pinned-v1") and not self.cleanup_scope:
                raise runtime_errors.CheckError("Historical cleanup lacks its admitted scratch wipe binding")
            child, parent = self.cleanup_scope or (self.legacy_endpoints.get("scratch"),
                                                  self.legacy_endpoints.get("parent"))
            completion_checks.validate_cleanup_commands(commands, self.protocol, child, parent, paired)
            if paired:
                notifications = [key for key, (stage, epoch, argv, _) in self.stage_commands.items()
                                 if stage == step and epoch == self.target["epoch"]
                                 and completion_checks.is_parent_refresh(argv, parent)]
                expected = ([details["refresh_timeout"]] if "refresh_timeout" in details else
                            sources[8:9] if len(commands) == 12 else [])
                if notifications != expected:
                    raise runtime_errors.CheckError("Historical cleanup has an unlinked or repeated notification")
            if "refresh_timeout" in details:
                timeout = details["refresh_timeout"]
                item = self.stage_commands.get(timeout)
                if (len(commands) != 11 or timeout not in self.cleanup_timeouts or timeout in successful
                        or (timeout, "timeout") not in self.findings.values()
                        or item is None or not positions[7][1] < item[3] < self.stage_command_settled[timeout] < positions[-3][0]):
                    raise runtime_errors.CheckError("Historical cleanup notification deadline is missing or out of order")
                observations = []
                for key, argv, (out, err) in zip(sources[-3:], commands[-3:], details["refresh_observations"]):
                    raw = json.dumps({"stdout": out, "stderr": err}, sort_keys=True, ensure_ascii=False).encode("utf-8")
                    if self.cleanup_observation_hashes.get(key) != hashlib.sha256(raw).hexdigest():
                        raise runtime_errors.CheckError("Historical cleanup observation body differs from its raw receipt")
                    observations.append(models.CommandResult(argv, 0, out, err))
                if any(command_output.native_warning_lines(result) for result in observations):
                    raise runtime_errors.CheckError("Historical cleanup observation contains an unresolved native warning")
                completion_checks.require_empty_parent_view(observations[0], self.protocol)
                completion_checks.require_empty_signatures(observations[1])
                completion_checks.require_empty_parent_view(observations[2], self.protocol)

    def stage(self, payload, successful):
        if payload.get("limited") is not False or payload.get("target_epoch") != self.target["epoch"]:
            return
        step, details = payload.get("step"), payload.get("details")
        sources = payload.get("source_observation_ids", ())
        if (step not in completion_checks.STAGE_PREDICATES
                or payload.get("predicate") != completion_checks.STAGE_PREDICATES[step]
                or not isinstance(details, dict)):
            raise runtime_errors.CheckError("Historical stage lacks its required evidence predicate")
        if step in ("prepare", "teardown", "filesystem", "short", "long"):
            self._stage_sources(step, sources, successful, details)
        if step == "prepare":
            child = details.get("child")
            if (not isinstance(child, dict) or type(child.get("start")) is not int
                    or type(child.get("size")) is not int or not isinstance(child.get("path"), str)
                    or not child["path"] or child["path"] == self.protocol.path
                    or not 0 <= child["start"] < child["start"] + child["size"] <= self.target["size"]):
                raise runtime_errors.CheckError("Historical scratch topology is incomplete")
            commands = [self.stage_commands[key][2] for key in sources]
            if "kernel_views" in details:
                parent = self._endpoint("parent")
                if parent is None:
                    raise runtime_errors.CheckError("Historical scratch stage has no held parent binding")
                completion_checks.validate_scratch_transition(commands, details, self.protocol, parent)
                recorded = [key for key, (name, epoch, argv, _) in self.stage_commands.items()
                            if name == step and epoch == self.target["epoch"] and completion_checks.is_partition_refresh(argv)]
                if recorded != [key for key, argv in zip(sources, commands) if completion_checks.is_partition_refresh(argv)]:
                    raise runtime_errors.CheckError("Historical scratch stage has an unlinked partition notification")
                positions = [(self.stage_commands[key][3], self.stage_command_settled.get(key)) for key in sources]
                if (any(end is None or start >= end for start, end in positions) or
                        any(prior[1] >= later[0] for prior, later in zip(positions, positions[1:]))):
                    raise runtime_errors.CheckError("Historical scratch observations are absent or out of order")
                out, err = completion_checks.scratch_guard_body(details)
                status, digest = self.scratch_guards[sources[-2]]
                raw = json.dumps({"stdout": out, "stderr": err}, sort_keys=True, ensure_ascii=False).encode("utf-8")
                if digest != hashlib.sha256(raw).hexdigest():
                    raise runtime_errors.CheckError("Historical scratch guard differs from its raw health receipt")
                if (self.temperature_receipts and self.temperature_policy is not None and
                        ("temperature_limit" not in details or details["temperature_limit"] != self.temperature_policy[1])):
                    raise runtime_errors.CheckError("Historical scratch stage lost its retained temperature ceiling")
                completion_checks.require_scratch_guard(models.CommandResult(commands[-2], status, out, err), self.protocol,
                                                        self.temperature_policy, details.get("temperature_limit"))
                for proof, key in zip(details.get("reconciled_gpt", []), recorded):
                    barriers = proof.get("barriers", [])
                    barrier_end = (self.stage_command_settled.get(barriers[-1]) if isinstance(barriers, list)
                                   and len(barriers) == 2 and isinstance(barriers[-1], str) else None)
                    refresh_start = self.stage_commands[key][3]
                    refresh_end = self.stage_command_settled[key]
                    if (barrier_end is None or not barrier_end < refresh_start < refresh_end <=
                            self.gpt_chronology.get(proof.get("failed"), -1)):
                        raise runtime_errors.CheckError("Historical scratch reconciliation notification is out of order")
                bodies = completion_checks.scratch_view_bodies(details)
                for i, (out, err) in zip((-3, -1), bodies):
                    key, argv = sources[i], commands[i]
                    raw = json.dumps({"stdout": out, "stderr": err}, sort_keys=True, ensure_ascii=False).encode("utf-8")
                    if self.scratch_observation_hashes.get(key) != hashlib.sha256(raw).hexdigest():
                        raise runtime_errors.CheckError("Historical scratch observation body differs from its raw receipt")
                    completion_checks.require_scratch_view(models.CommandResult(argv, 0, out, err), self.protocol, child)
            elif (commands[-1] != ["udevadm", "settle", "--timeout=20"] or
                    any(argv[0] == "lsblk" and len(argv) >= 2 and "START" in argv[-2].split(",")
                        for name, epoch, argv, _ in self.stage_commands.values()
                        if name == step and epoch == self.target["epoch"])):
                raise runtime_errors.CheckError("Historical scratch proof has neither paired views nor the legacy settled refresh")
            self.child = child
            self.accepted_scratch = True
            for proof in details.get("reconciled_gpt", ()):
                key = proof.get("failed")
                if self.gpt.get(key) != proof or not set(proof["barriers"]) <= set(sources):
                    raise runtime_errors.CheckError("GPT stage is not backed by its recorded observation")
                argv = self.operations[key][1]
                expected = [child["start"], child["size"]] if "mkpart" in argv else []
                if (proof.get("scratch") != expected or (not expected and argv[3:] != ["mklabel", "gpt"])
                        or expected and argv[-2:] != [str(expected[0]) + "B", str(sum(expected)-1) + "B"]):
                    raise runtime_errors.CheckError("GPT proof differs from its child extent")
                self._retire(key)
                del self.gpt[key]
                del self.gpt_chronology[key]
        elif step in ("short", "long"):
            starts = [key for key in sources if key in self.firmware_starts]
            record = details.get("record")
            if (len(starts) != 1 or len(sources) < 3 or starts[0] in (sources[0], sources[-1])
                    or details.get("requested_kind") != step or not isinstance(record, list) or len(record) < 3
                    or record[0] is not True or record[1] != (1 if step == "short" else 2)
                    or details.get("freshness") not in ("new-record", "ordered-history-insertion",
                                                        "changed-single-record", "execution-transition")
                    or details.get("freshness") == "execution-transition" and not details.get("matching_execution_witness")):
                raise runtime_errors.CheckError("Historical firmware completion lacks a fresh matching result")
            key = starts[0]
            row = self.pending[key]
            if (row["step"] != step or row["phase"] != "settled" or row["target_epoch"] != payload["target_epoch"]
                    or command_contracts.firmware_test_kind(self.operations[key][1]) != step):
                raise runtime_errors.CheckError("Firmware completion differs from its settled initiation")
            self._retire(key)
        elif step == "teardown":
            if "refresh_timeout" in details:
                self.cleanup_proofs[details["refresh_timeout"]] = payload["id"]
            self.accepted_cleanup_parent = self.cleanup_scope[1] if self.cleanup_scope else self._endpoint("parent")
            self.child = None
        for key in sources:
            row = self.pending.get(key)
            if (row and row["step"] == step and row["phase"] == "settled" and key in successful
                    and row["target_epoch"] == payload["target_epoch"]
                    and row["effect"] in ("metadata", "device-state")):
                self._retire(key)
        self.stage_commands.clear()
        self.stage_command_settled.clear()
        self.scratch_observation_hashes.clear()
        self.scratch_guards.clear()
        self.scratch_guard_contexts.clear()
        self.attributed_scratch_guards.clear()
        self.cleanup_scope = None
        self.operations = {key: op for key, op in self.operations.items() if key in self.pending}
        self.barriers.clear()
        self.persisted = None
