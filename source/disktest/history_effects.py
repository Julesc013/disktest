"""Reconstruct possible effects from a verified job prefix, without device access.

A command terminal settles the host worker. It cannot also settle persistence,
metadata predicates or an autonomous self-test. This reader has no dispatcher.
"""
from pathlib import Path
import re
from types import SimpleNamespace

from . import command_contracts, completion_checks, runtime_errors, surface_recovery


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

    def __init__(self, target, binding=None):
        self.target = target
        self.binding_mode = binding
        self.pins = {}
        self.pending = {}
        self.writes = {}
        self.barriers = {}
        self.operations = {}
        self.findings = {}
        self.firmware_starts = set()
        self.gpt = {}
        self.persisted = None
        self.sequence = 0
        self.protocol = SimpleNamespace(**{k: target.get(k) for k in
                                      ("protocol", "controller", "nsid", "sg", "path", "logical", "size")})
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
                or not isinstance(endpoint, str) or not re.fullmatch(r"/proc/self/fd/(?:0|[1-9][0-9]{0,9})", endpoint)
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

    def intent(self, key, step, argv, epoch):
        self.sequence += 1
        kind = _effect(argv)
        if self.binding_mode is not None and argv[0] in ("dd", "fio", "blkdiscard", "parted", "blockdev"):
            for argument in argv[1:]:
                endpoint = argument.partition("=")[2] if "=" in argument else argument
                if endpoint.startswith("/proc/self/fd/") and endpoint not in self.pins:
                    raise runtime_errors.CheckError("Command uses an unbound historical descriptor")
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
        if phase == "settled":
            self.sequence += 1
            if key in self.barriers:
                self.barriers[key][3] = self.sequence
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

    def stage(self, payload, successful):
        if payload.get("limited") is not False or payload.get("target_epoch") != self.target["epoch"]:
            return
        step, details = payload.get("step"), payload.get("details")
        sources = payload.get("source_observation_ids", ())
        if (step not in completion_checks.STAGE_PREDICATES
                or payload.get("predicate") != completion_checks.STAGE_PREDICATES[step]
                or not isinstance(details, dict)):
            raise runtime_errors.CheckError("Historical stage lacks its required evidence predicate")
        if step == "prepare":
            child = details.get("child")
            if (not isinstance(child, dict) or type(child.get("start")) is not int
                    or type(child.get("size")) is not int or not isinstance(child.get("path"), str)
                    or not child["path"] or child["path"] == self.protocol.path
                    or not 0 <= child["start"] < child["start"] + child["size"] <= self.target["size"]):
                raise runtime_errors.CheckError("Historical scratch topology is incomplete")
            self.child = child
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
            self.child = None
        for key in sources:
            row = self.pending.get(key)
            if (row and row["step"] == step and row["phase"] == "settled" and key in successful
                    and row["target_epoch"] == payload["target_epoch"]
                    and row["effect"] in ("metadata", "device-state")):
                self._retire(key)
        self.operations = {key: op for key, op in self.operations.items() if key in self.pending}
        self.barriers.clear()
        self.persisted = None
