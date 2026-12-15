"""Reconstruct possible effects from a verified job prefix, without device access.

A command terminal settles the host worker. It cannot also settle persistence,
metadata predicates or an autonomous self-test. This reader has no dispatcher.
"""
from pathlib import Path
from types import SimpleNamespace

from . import command_contracts, completion_checks, runtime_errors, surface_recovery


def _effect(argv):
    name, args = Path(argv[0]).name, argv[1:]
    if args in (["--version"], ["--help"], ["-V"], ["--enghelp"], ["--cmdhelp=thread"]):
        return "observe"
    if (name == "smartctl" and any(a in ("-t", "--test") or a.startswith("--test=") for a in args)
            or name == "nvme" and args[:1] == ["device-self-test"]):
        return "firmware"
    if name == "sg_start":
        return "device-state"
    try:
        return command_contracts.command_effect(argv)
    except runtime_errors.CheckError:
        # A newer reader cannot infer safety from an older unknown command.
        return "unclassified"


class EffectReview:
    """Keep unresolved intents and write-to-persistence links only."""

    def __init__(self, target):
        self.target = target
        self.pending = {}
        self.writes = {}
        self.barriers = {}
        self.sequence = 0
        self.protocol = SimpleNamespace(**{k: target.get(k) for k in ("protocol", "controller", "nsid", "sg")})
        self.child = None

    def _potential_range(self, kind, native):
        if kind in ("firmware", "device-state"):
            return None
        maximum = self.target["size"]
        if native:
            base = 0
            if self.child and self.child.get("path") == native.endpoint:
                base = self.child["start"]
                maximum = self.child["size"]
            elif native.endpoint != self.target.get("path"):
                return [0, maximum]
            if native.offset + native.length <= maximum:
                return [base + native.offset, base + native.offset + native.length]
        return [0, self.target["size"]]

    def intent(self, key, step, argv, epoch):
        self.sequence += 1
        kind = _effect(argv)
        if kind == "observe":
            if self.writes and argv[0] in ("blockdev", "hdparm", "sg_sync", "nvme"):
                self.barriers[key] = self.sequence, step, argv
            return
        native = (surface_recovery.checked_extent(argv, self.target["logical"])
                  if kind == "payload-write" else None)
        self.pending[key] = dict(command_id=key, step=step, effect=kind, phase="intent",
                                 target_epoch=epoch, potential_range=self._potential_range(kind, native),
                                 endpoint=native.endpoint if native else "",
                                 offset=native.offset if native else None,
                                 length=native.length if native else None)

    def advance(self, key, phase, payload):
        effect = self.pending.get(key)
        if effect is None:
            return
        if phase == "settled" and payload["actor_state"] == "not-launched":
            del self.pending[key]
        else:
            effect["phase"] = phase

    def coverage(self, payload):
        """A write remains disputed until its own dependent persistence record."""
        step, kind = payload["step"], payload["kind"]
        sources, scope = payload["source_observation_ids"], payload["scope"]
        if kind == "write":
            key = sources[0]
            row = self.pending.get(key)
            if len(sources) != 1 or not row or row["effect"] != "payload-write":
                raise runtime_errors.CheckError("Recorded write lacks its unique command intent")
            if (row["phase"] != "settled" or row["step"] != step
                    or row["target_epoch"] != payload["target_epoch"]
                    or row["endpoint"] != scope["endpoint"]
                    or row["offset"] != payload["range_start"] - scope["base_offset"]
                    or row["length"] != payload["range_bytes"]):
                raise runtime_errors.CheckError("Recorded write differs from its exact command intent")
            row["phase"] = "written"
            self.writes[payload["id"]] = key, scope, self.sequence, payload.get("content_generations")
        elif kind == "persist":
            dependencies = payload["dependencies"]
            if (len(dependencies) != 1 or dependencies[0] not in self.writes or len(sources) != 2
                    or any(source not in self.barriers for source in sources)):
                raise runtime_errors.CheckError("Recorded persistence lacks its write and barrier pair")
            key, original, sequence, generations = self.writes.pop(dependencies[0])
            first, last = (self.barriers.pop(source) for source in sources)
            if (scope != original or not sequence < first[0] < last[0] or first[1] != step or last[1] != step
                    or payload.get("content_generations") != generations):
                raise runtime_errors.CheckError("Recorded persistence differs from the ordered write scope")
            completion_checks.validate_barrier_commands([first[2], last[2]], scope, self.protocol)
            del self.pending[key]
            if not self.writes:
                self.barriers.clear()

    def stage(self, payload, successful):
        if payload.get("limited") is not False or payload.get("target_epoch") != self.target["epoch"]:
            return
        step = payload.get("step")
        if step == "prepare":
            child = payload.get("details", {}).get("child")
            if (isinstance(child, dict) and type(child.get("start")) is int and type(child.get("size")) is int
                    and 0 <= child["start"] < child["start"] + child["size"] <= self.target["size"]):
                self.child = child
        elif step == "teardown":
            self.child = None
        for key in payload.get("source_observation_ids", ()):
            row = self.pending.get(key)
            if (row and row["step"] == step and row["phase"] == "settled" and key in successful
                    and row["target_epoch"] == payload["target_epoch"]
                    and row["effect"] in ("metadata", "firmware", "device-state", "deallocate")):
                del self.pending[key]
