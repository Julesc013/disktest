#!/usr/bin/env python3
"""Inventory authored application-event producer edges and material field shapes.

This is a source-bound static audit, not executed call or branch coverage.
Dynamic records/spreads and indirect dispatch remain explicit. No target is
opened and the application is never imported. Run again on the merged source
before reviewing G1; --verify compares an exact retained inventory.
"""
import argparse
import ast
from collections import Counter, defaultdict
import gzip
import hashlib
import json
from pathlib import Path

from source_metadata import runtime_binding, runtime_files

ROOT = Path(__file__).resolve().parents[1]
LIFECYCLE = {
    "bind_target": "target.context", "start_command": "command.start",
    "native_bytes": "command.output", "close_stream": "command.stream_close",
    "finish_command": "command.terminal",
}
UI_MESSAGES = frozenset(("record", "log_native", "text", "section", "menu_item",
    "field", "command", "operation", "verdict", "result", "result_footer",
    "say", "raw", "native_report", "progress", "finish_progress", "_begin_output"))
UI_CHOICES = frozenset(("question", "pause"))
UI_RECEIVERS = frozenset(("ui", "self.ui", "self.runner.ui", "runner.ui", "helper_ui"))
EVENT_RECEIVERS = frozenset(("ui.events", "self.ui.events", "self.events",
                             "self.runner.ui.events", "runner.ui.events"))
ROOT_APIS = frozenset(("emit", "event")) | frozenset(LIFECYCLE)
SCANNED_APIS = ROOT_APIS | UI_MESSAGES | UI_CHOICES | frozenset(("_emit", "_fallback",
    "audit_notice", "emergency_notice", "write_document"))
# Default categories/keys belong to the owning encoder, not to every caller.
# Do not invent categories for dynamically qualified UI quiet/machine routes.
DYNAMIC_SOURCE_OWNERS = {
    "observation.terminal": "command_runner.Runner.observation_record",
    "observation.recovery": "command_runner.Runner.mark_diagnostic_recovered",
    "observation.attribution": "command_runner.Runner.confirm_discovery_observation; first verified binding only, preserving captured context",
    "recovery.transition": "recovery_control.RecoveryController.event; details from its call sites",
    "target.context": "events.EventStream.bind_target; command_runner.Runner target context dataclass and engine target closure",
    "command.terminal": "events.EventStream.finish_command; command_runner.Runner.command_finished and unlaunched fallback",
    "command.start": "events.EventStream.start_command",
    "message": "terminal_ui.UI.record optional event_fields, projection and chunking; dialogue text; journal.EvidenceLog.write",
    "settings.selection": "settings.selection_metadata spread plus explicit operation_authorization",
    "doctor.report": "host doctor report builder",
    "config.report": "engine configuration report builder",
    "config.profile": "profiles.change_profile target-free explicit adoption/reset report",
    "job.inspection": "job_history.inspect_job historical verification projection",
    "finding.created": "evidence_ledger finding record owner",
    "finding.transition": "evidence_ledger finding transition owner; nested mutable transition record",
    "coverage.accepted": "evidence_ledger coverage record owner",
    "stage.accepted": "evidence_ledger stage acceptance record owner",
    "stage.terminal": "execution_flow stage result row plus attempted/terminal metadata",
    "activity.snapshot": "status_board.snapshot",
    "command.status": "command_runner pause/native status snapshot",
    "capacity.readcap16": "execution_flow parsed READ CAPACITY observation",
    "inventory.kernel": "startup_inventory kernel snapshot spread",
    "command.cleanup_failure": "command_runner cleanup item",
    "internal_io.terminal": "command_runner.Runner.local_io terminal record",
}
# Explicitly reviewed cross-function return and typed record owners. These
# supplemental shapes are candidates, never inferred required payload fields.
RETURN_OWNERS = {
    ("source/disktest/status_board.py", "snapshot"): ("activity.snapshot",),
    ("source/disktest/command_runner.py", "Runner.observation_record"): ("observation.terminal",),
    ("source/disktest/command_runner.py", "Runner._run.status_snapshot"): ("command.status",),
    ("source/disktest/host.py", "collect_host_capabilities"): ("doctor.report",),
    ("source/disktest/settings.py", "preference_report"): ("config.report",),
    ("source/disktest/profiles.py", "change_profile"): ("config.profile",),
    ("source/disktest/job_history.py", "inspect_job"): ("job.inspection",),
    ("source/disktest/settings.py", "selection_metadata"): ("settings.selection",),
    ("source/disktest/scsi_capacity.py", "compare"): ("capacity.readcap16",),
    ("source/disktest/startup_inventory.py", "kernel_snapshot"): ("inventory.kernel",),
}
RECORD_OWNERS = {
    ("source/disktest/models.py", "TargetContext"): (("target.context", ""), ("observation.terminal", "target_context")),
    ("source/disktest/models.py", "CommandProvenance"): (("observation.terminal", "provenance"),),
    ("source/disktest/scsi_capacity.py", "Capacity16"): (("capacity.readcap16", "capacity"),),
}
EXCLUSION_REASONS = {
    "pre-event-entry": "Launcher/bootstrap refuses or returns a pure helper before application sequencing; no full invocation journal is promised.",
    "render-only": "Existing semantic observation projected to human terminal controls; do not emit a second event for the rendered cells.",
    "explicit-projection-only": "Literal log=False excludes the wrapper's own secondary display projection; an already pending progress event may still finalize.",
    "machine-document": "Single-document stdout is a separate machine projection; its typed event is inventoried at the producer.",
    "emergency": "Best-effort direct warning after sink/custody failure or inside the sink; recursion cannot be required to prove its own delivery.",
    "sink-write": "Existing event bytes delivered by a terminal/file sink, not an event producer.",
    "non-event-io": "Non-event protocol, settings or device-control I/O; no application event created by this write call itself.",
    "not-event-api": "Unrelated dataclasses.field declaration, not the UI field method.",
    "retained-ledger-only": "Emergency retained terminal annotation when a terminal output callback failed; do not retry an unavailable sink or invent a second terminal command.",
    "paired-ledger-update": "Structured retained evidence and the matching canonical typed event are paired at their reviewed owner; the append is not a second event producer.",
}


def source_text(text, node):
    return ast.get_source_segment(text, node) or type(node).__name__


def literal_string(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return None


def keyword(call, key):
    return next((item.value for item in call.keywords if item.arg == key), None)


def argument(call, index, key):
    return keyword(call, key) or (call.args[index] if len(call.args) > index else None)


def expression(text, node):
    if node is None:
        return None
    raw = source_text(text, node)
    return {"type": type(node).__name__, "sha256": hashlib.sha256(raw.encode("utf-8")).hexdigest(),
            "excerpt": " ".join(raw.split())[:240]}


class Inventory(ast.NodeVisitor):
    def __init__(self, path, text):
        self.path, self.text = path, text
        self.scopes = []
        self.bindings = defaultdict(list)
        self.mutations = defaultdict(list)
        self.calls, self.references = [], []
        self.envelopes, self.owner_shapes = [], []
        self.call_function_nodes = set()

    @property
    def scope(self):
        return ".".join(node.name for node in self.scopes) or "<module>"

    def visit_ClassDef(self, node):
        self.scopes.append(node)
        if isinstance(node, ast.ClassDef):
            for kind, prefix in RECORD_OWNERS.get((self.path, self.scope), ()):
                fields = sorted((prefix + "." if prefix else "") + item.target.id for item in node.body
                    if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name))
                self.owner_shapes.append({"kind": kind, "path": self.path, "scope": self.scope,
                    "line": node.lineno, "shape": "typed annotated record", "fields": fields})
        self.generic_visit(node)
        self.scopes.pop()

    visit_FunctionDef = visit_ClassDef
    visit_AsyncFunctionDef = visit_ClassDef

    def visit_Assign(self, node):
        # Source-near candidate assignment, not a reaching-definition proof.
        for target in node.targets:
            if isinstance(target, ast.Name):
                self.bindings[(self.scope, target.id)].append((node.lineno, node.value))
            elif isinstance(target, ast.Subscript) and isinstance(target.value, ast.Name):
                index = target.slice
                if isinstance(index, ast.Index):  # Python 3.8 AST
                    index = index.value
                label = literal_string(index)
                if label is not None:
                    self.mutations[(self.scope, target.value.id)].append(
                        (node.lineno, label, None))
        # Explicitly record the sequencer envelope independent of event names.
        if self.path == "source/disktest/events.py" and self.scope == "EventStream.emit" and any(
                isinstance(t, ast.Name) and t.id == "data" for t in node.targets):
            self.envelopes.append(self.fields(node.value, node.lineno))
        self.generic_visit(node)

    def visit_AnnAssign(self, node):
        if isinstance(node.target, ast.Name) and node.value is not None:
            self.bindings[(self.scope, node.target.id)].append((node.lineno, node.value))
        self.generic_visit(node)

    def visit_Return(self, node):
        for kind in RETURN_OWNERS.get((self.path, self.scope), ()):
            self.owner_shapes.append({"kind": kind, "path": self.path, "scope": self.scope,
                "line": node.lineno, "shape": "reviewed return owner", **self.fields(node.value, node.lineno)})
        self.generic_visit(node)

    def visible_names(self, key, lineno):
        names = self.scope.split(".")
        scopes = [".".join(names[:i]) for i in range(len(names), 0, -1)] + ["<module>"]
        for scope in scopes:
            assignments = [(at, rhs) for at, rhs in self.bindings.get((scope, key), []) if at <= lineno]
            mutations = [row for row in self.mutations.get((scope, key), []) if row[0] <= lineno]
            if assignments or mutations:
                return assignments, mutations
        return [], []

    def fields(self, node, lineno):
        direct, possible, dynamic = set(), set(), []
        def walk(value, prefix=(), candidate=False, visited=()):
            if value is None:
                return
            if isinstance(value, ast.Dict):
                for key, child in zip(value.keys, value.values):
                    label = literal_string(key)
                    if label is None:
                        dynamic.append({"at": ".".join(prefix), "reason": "dictionary spread or computed key",
                                        "expression": expression(self.text, child)})
                        if key is None:
                            walk(child, prefix, True, visited)
                        continue
                    path = prefix + (label,)
                    (possible if candidate else direct).add(".".join(path))
                    if isinstance(child, (ast.Dict, ast.Call)) and (isinstance(child, ast.Dict) or
                            isinstance(child.func, ast.Name) and child.func.id == "dict"):
                        walk(child, path, candidate, visited)
                    elif isinstance(child, ast.Name):
                        assignments, _mutations = self.visible_names(child.id, lineno)
                        if any(isinstance(rhs, ast.Dict) for _, rhs in assignments):
                            walk(child, path, True, visited)
            elif isinstance(value, ast.Call) and isinstance(value.func, ast.Name) and value.func.id == "dict":
                for item in value.args:
                    walk(item, prefix, True, visited)
                for item in value.keywords:
                    if item.arg is None:
                        dynamic.append({"at": ".".join(prefix), "reason": "keyword spread",
                                        "expression": expression(self.text, item.value)})
                        walk(item.value, prefix, True, visited)
                    else:
                        (possible if candidate else direct).add(".".join(prefix + (item.arg,)))
            elif isinstance(value, ast.Name):
                key = value.id
                if key not in visited and len(visited) < 8:
                    assignments, mutations = self.visible_names(key, lineno)
                    for _, rhs in assignments[-8:]:
                        walk(rhs, prefix, True, visited + (key,))
                    for _, label, fragment in mutations:
                        if label is not None:
                            possible.add(".".join(prefix + (label,)))
                        if fragment is not None:
                            walk(fragment, prefix, True, visited + (key,))
                dynamic.append({"at": ".".join(prefix), "reason": "named value; may be mutated, conditional or caller-supplied",
                                "expression": expression(self.text, value)})
            elif isinstance(value, (ast.IfExp, ast.BoolOp)):
                choices = [value.body, value.orelse] if isinstance(value, ast.IfExp) else value.values
                for choice in choices:
                    walk(choice, prefix, True, visited)
                dynamic.append({"at": ".".join(prefix), "reason": "conditional payload shape",
                                "expression": expression(self.text, value)})
            else:
                dynamic.append({"at": ".".join(prefix), "reason": "nonliteral payload owner; no static field claim",
                                "expression": expression(self.text, value)})
        walk(node)
        return {"literal_fields": sorted(direct), "possible_local_fields": sorted(possible - direct),
                "dynamic_fragments": dynamic}

    def record(self, node, api, receiver, route, kinds=(), payload=None, category=None, **details):
        row = {"id": "%s:%d:%d" % (self.path, node.lineno, node.col_offset),
               "path": self.path, "line": node.lineno, "column": node.col_offset,
               "scope": self.scope, "api": api, "receiver": receiver, "route": route,
               "event_kinds": list(kinds), "category": (literal_string(category) if category is not None else None),
               "category_expression": expression(self.text, category),
               "payload_expression": expression(self.text, payload), "fields": self.fields(payload, node.lineno),
               "call_sha256": expression(self.text, node)["sha256"]}
        row.update(details)
        self.calls.append(row)

    def is_ui(self, receiver):
        return (receiver in UI_RECEIVERS or receiver == "self" and self.scope.startswith("UI.")
                and self.path == "source/disktest/terminal_ui.py"
                or receiver == "engine.ui" and self.path == "source/disktest/read_recovery.py"
                or receiver.startswith("terminal_ui.UI("))

    def is_events(self, receiver):
        return (receiver in EVENT_RECEIVERS or receiver == "self" and
                self.path == "source/disktest/events.py" and self.scope.startswith("EventStream."))

    def is_recovery(self, receiver):
        return (receiver in ("self.recovery", "controller") or receiver == "self" and
                self.path == "source/disktest/recovery_control.py" and self.scope.startswith("RecoveryController."))

    def visit_Call(self, node):
        if isinstance(node.func, ast.Attribute):
            api = node.func.attr
            receiver = source_text(self.text, node.func.value) if api in SCANNED_APIS or api in ("write", "append", "update", "getattr") else ""
        elif isinstance(node.func, ast.Name):
            api, receiver = node.func.id, ""
        else:
            api, receiver = "", ""
        if api == "update" and isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name):
            key = (self.scope, node.func.value.id)
            for item in node.keywords:
                self.mutations[key].append((node.lineno, item.arg, item.value if item.arg is None else None))
            for item in node.args:
                self.mutations[key].append((node.lineno, None, item))
        if api == "event" and self.is_recovery(receiver):
            state = argument(node, 1, "state")
            self.record(node, api, receiver, "indirect-recovery", ("recovery.transition",),
                        state_literal=literal_string(state), state_expression=expression(self.text, state),
                        detail_keywords=sorted(item.arg for item in node.keywords if item.arg and item.arg not in ("route", "state")),
                        detail_spreads=[expression(self.text, item.value) for item in node.keywords if item.arg is None])
        elif api == "event" and self.is_ui(receiver) or api == "emit" and self.is_events(receiver):
            kind, payload = argument(node, 0, "kind"), argument(node, 1, "payload")
            literal = literal_string(kind)
            forwarding = (self.path == "source/disktest/terminal_ui.py" and self.scope == "UI.event"
                          and api == "emit" and literal is None)
            route = "forwarding-envelope" if forwarding else "literal-event" if literal else "unknown"
            self.record(node, api, receiver, route, (literal,) if literal else (), payload,
                        argument(node, 2, "category"), kind_expression=expression(self.text, kind),
                        owning_encoder="events.EventStream.emit")
        elif api in LIFECYCLE and self.is_events(receiver):
            payload = argument(node, 1, "facts" if api == "bind_target" else "result") if api in (
                "bind_target", "finish_command") else None
            self.record(node, api, receiver, "indirect-lifecycle", (LIFECYCLE[api],), payload,
                        argument_keywords=sorted(item.arg for item in node.keywords if item.arg),
                        owning_encoder="events.EventStream." + api)
        elif api in UI_MESSAGES | UI_CHOICES and self.is_ui(receiver):
            log = keyword(node, "log")
            # Current log=False callsites are intentional secondary projections;
            # dynamic log arguments cannot be proof of an omitted event.
            off = isinstance(log, ast.Constant) and log.value is False
            kinds = ("message", "dialogue.presented", "dialogue.resolved") if api in UI_CHOICES else ("message",)
            self.record(node, api, receiver, "explicit-projection-only" if off else "indirect-ui",
                        () if off else kinds, keyword(node, "event_fields"),
                        argument(node, 1, "category") if api == "record" else None,
                        owning_encoder="terminal_ui.UI." + api,
                        log_condition=expression(self.text, log))
        elif api == "_emit" and self.is_ui(receiver):
            self.record(node, api, receiver, "render-only")
        elif api == "_fallback" and self.is_ui(receiver) or api in ("audit_notice", "emergency_notice"):
            self.record(node, api, receiver, "emergency")
        elif api == "write_document" and self.is_ui(receiver):
            self.record(node, api, receiver, "machine-document")
        elif api == "field" and (not receiver or (
                receiver == "dataclasses" and self.path == "source/disktest/read_recovery.py"
                and self.scope == "ReadObservations")):
            self.record(node, api, receiver, "not-event-api")
        elif api == "print" and not receiver:
            self.record(node, api, receiver, "pre-event-entry" if self.path in (
                "run.py", "source/disktest/bootstrap.py") else "unknown")
        elif api == "write" and receiver in ("os", "sys.stderr", "sys.stdout", "stream"):
            site = (self.path, self.scope)
            route = {
                ("source/disktest/terminal_ui.py", "UI._write_stream"): "sink-write",
                ("source/disktest/terminal_ui.py", "UI._fallback"): "emergency",
                ("source/disktest/journal.py", "EvidenceLog._write_bytes_direct"): "sink-write",
                ("source/disktest/process_supervision.py", "audit_notice"): "emergency",
                ("source/disktest/command_runner.py", "Runner._run.emergency_notice"): "emergency",
            }.get(site)
            if route is None and self.path in ("source/disktest/inventory_custody.py",
                                               "source/disktest/saved_settings.py", "source/disktest/execution_flow.py", "source/disktest/profiles.py"):
                route = "non-event-io"
            self.record(node, api, receiver, route or "unknown")
        elif api == "append" and receiver.endswith(("observation_events", "recovery_events", ".events")):
            paired = {
                ("source/disktest/command_runner.py", "Runner.confirm_discovery_observation"),
                ("source/disktest/command_runner.py", "Runner.mark_diagnostic_recovered"),
                ("source/disktest/recovery_control.py", "RecoveryController.event"),
            }
            emergency = ("source/disktest/command_runner.py", "Runner.annotate_observation")
            owner = (self.path, self.scope)
            route = "paired-ledger-update" if owner in paired else "retained-ledger-only" if owner == emergency else "unknown"
            self.record(node, api, receiver, route, payload=argument(node, 0, "record"))
        elif api == "getattr" and len(node.args) > 1:
            owner = source_text(self.text, node.args[0])
            attribute = literal_string(node.args[1])
            if (self.is_ui(owner) or self.is_events(owner) or self.is_recovery(owner)) and (
                    attribute in SCANNED_APIS or attribute is None):
                self.record(node, api, owner, "unknown", attribute_expression=expression(self.text, node.args[1]))
        elif api in SCANNED_APIS:
            self.record(node, api, receiver, "unknown")
        self.call_function_nodes.add(id(node.func))
        self.generic_visit(node)

    def visit_Attribute(self, node):
        # Cover stored aliases and callback references, not only calls such as
        # register(ui.event). They have no locally statically proven invocation.
        if id(node) not in self.call_function_nodes and node.attr in ROOT_APIS | UI_MESSAGES | UI_CHOICES:
            receiver = source_text(self.text, node.value)
            if (self.is_ui(receiver) or self.is_events(receiver) or self.is_recovery(receiver)):
                self.references.append({"path": self.path, "line": node.lineno, "scope": self.scope,
                    "expression": expression(self.text, node), "route": "unknown-indirect-reference"})
        self.generic_visit(node)


def inventory(root):
    root = Path(root).resolve()
    calls, references, envelopes, owner_shapes = [], [], [], []
    for path in runtime_files(root):
        if path.suffix != ".py":
            continue
        text = path.read_text(encoding="utf-8")
        scanner = Inventory(path.relative_to(root).as_posix(), text)
        scanner.visit(ast.parse(text, filename=str(path)))
        calls.extend(scanner.calls)
        references.extend(scanner.references)
        envelopes.extend(scanner.envelopes)
        owner_shapes.extend(scanner.owner_shapes)
    calls.sort(key=lambda row: (row["path"], row["line"], row["column"]))
    kinds = defaultdict(lambda: {"literal_fields": set(), "possible_local_fields": set(),
                                 "direct_emitters": [], "indirect_edges": [], "dynamic_payloads": []})
    for call in calls:
        for kind in call["event_kinds"]:
            entry = kinds[kind]
            direct = call["route"] == "literal-event"
            entry["direct_emitters" if direct else "indirect_edges"].append(call["id"])
            entry["literal_fields"].update(call["fields"]["literal_fields"])
            entry["possible_local_fields"].update(call["fields"]["possible_local_fields"])
            entry["possible_local_fields"].update(call.get("detail_keywords", ()))
            if call["fields"]["dynamic_fragments"]:
                entry["dynamic_payloads"].append(call["id"])
    summary = {}
    for kind, item in sorted(kinds.items()):
        summary[kind] = {key: sorted(value) if isinstance(value, set) else value for key, value in item.items()}
        summary[kind]["dynamic_owner_review"] = DYNAMIC_SOURCE_OWNERS.get(kind)
        summary[kind]["reviewed_owner_shapes"] = [record for record in owner_shapes if record["kind"] == kind]
    unresolved = [row["id"] for row in calls if row["route"] == "unknown"]
    return {"schema": 1, "scope": "Exact authored runtime static API-edge inventory; no dynamic execution or coverage inferred.",
            **runtime_binding(root),
            "inventory_definition_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "envelopes": envelopes,
            "counts": dict(sorted(Counter(row["route"] for row in calls).items())),
            "kinds": summary, "calls": calls, "unknown_call_sites": unresolved,
            "unknown_indirect_references": references,
            "exclusion_reasons": EXCLUSION_REASONS,
            "limitations": [
                "AST inventories explicit known producer API edges, not an arbitrary interprocedural Python call graph. Dynamic dispatch/aliases not represented by these edges are not proven absent.",
                "Literal fields are field-name evidence from source, not requiredness, runtime coverage, semantic validity or a schema migration.",
                "Possible local fields are nearby lexical assignments and explicit recovery/caller details, not proven reaching definitions; mutable or computed shapes remain unresolved.",
                "Indirect UI edges can produce zero or multiple message/decision events according to actual conditions, quiet mode, chunking, retries and delivery state.",
                "Retained ledger-only and emergency/secondary projections are explicitly isolated; no claim that the sequencer records those raw writes as additional events.",
                "Delivery, runtime producer-route execution, device and operator evidence remain separate acceptance boundaries.",
            ]}


def encode(document):
    return (json.dumps(document, indent=2, sort_keys=True, ensure_ascii=True) + "\n").encode("ascii")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--output-json", type=Path)
    parser.add_argument("--verify", type=Path)
    parser.add_argument("--require-classified", action="store_true")
    args = parser.parse_args(argv)
    document = inventory(args.root)
    raw = encode(document)
    if args.verify:
        previous = gzip.decompress(args.verify.read_bytes()) if args.verify.suffix == ".gz" else args.verify.read_bytes()
        if previous != raw:
            parser.error("Event producer inventory does not match exact current runtime and static audit")
    if args.output_json:
        args.output_json.write_bytes(gzip.compress(raw, mtime=0) if args.output_json.suffix == ".gz" else raw)
    print(json.dumps({"runtime_tree_sha256": document["runtime_tree_sha256"], "counts": document["counts"],
                      "event_kinds": len(document["kinds"]), "unknown_call_sites": document["unknown_call_sites"],
                      "unknown_indirect_references": document["unknown_indirect_references"]}, indent=2))
    if args.require_classified and (document["unknown_call_sites"] or document["unknown_indirect_references"]):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
