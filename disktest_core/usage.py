"""Immutable presentation of recorded Linux usage and layout observations.

These records grant no permission. Independent target/effect validators continue
to recheck current identity, geometry, consumers and worker custody before work.
No probe, command or filesystem access occurs in this module.
"""
from dataclasses import dataclass
from typing import Tuple


@dataclass(frozen=True)
class UsageEvidence:
    code: str
    state: str
    detail: str
    source: str = "recorded observation"
    endpoint: str = ""
    role: str = ""

    def __post_init__(self):
        if self.state not in ("active", "unknown"):
            raise ValueError("Usage evidence must be active or unknown")
        if not self.code or not self.detail:
            raise ValueError("Usage evidence needs a code and explanation")


@dataclass(frozen=True)
class UsageAssessment:
    state: str
    evidence: Tuple[UsageEvidence, ...]
    roles: Tuple[str, ...]
    complete_observation: bool

    @property
    def summary(self):
        if self.state == "active":
            return "Active use observed; dependent tests are held"
        if self.state == "unknown":
            return "Current use not fully established; dependent tests need fresh checks"
        return "No active use observed; rechecked before work"


@dataclass(frozen=True)
class LayoutSignature:
    kind: str
    path: str
    source: str


@dataclass(frozen=True)
class LayoutSummary:
    state: str
    partitions: Tuple[str, ...]
    signatures: Tuple[LayoutSignature, ...]
    probe_complete: bool

    @property
    def summary(self):
        if self.partitions or self.signatures:
            kinds = ", ".join(dict.fromkeys(item.kind for item in self.signatures))
            parts = "%s partition%s" % (len(self.partitions), "" if len(self.partitions) == 1 else "s")
            observed = (parts + ("; " if kinds else "")) if self.partitions else ""
            observed += ("signatures: " + kinds) if kinds else ""
            return observed + "; contents have not been inspected"
        if self.probe_complete:
            return "No recognized signatures; this does not establish an empty or erased disk"
        return "Signature evidence incomplete; existing contents are unknown"


def _role(mountpoint):
    if mountpoint == "/":
        return "root mount"
    if mountpoint in ("/boot", "/boot/efi"):
        return "boot mount"
    return ""


def assess_usage(device, findings=()):
    """Snapshot explicit evidence; never classify a hazard from message text."""
    observations = list(getattr(device, "usage_evidence", ()))
    for node in (device,) + tuple(getattr(device, "children", ())):
        for point in tuple(getattr(node, "mounts", ())):
            observations.append(UsageEvidence("mounted", "active", "Mounted at " + str(point),
                "recorded mount observation", str(node.path), _role(str(point))))
        for holder in tuple(getattr(node, "holders", ())):
            observations.append(UsageEvidence("holder", "active", "Held by " + str(holder),
                "recorded kernel holder", str(node.path)))
    if getattr(device, "aliases", ()):
        observations.append(UsageEvidence("multiple-paths", "unknown",
            "Multiple paths require external ownership coordination", endpoint=str(device.path)))
    if getattr(device, "selftest_active", None) is True:
        observations.append(UsageEvidence("firmware-self-test", "active",
            "An internal drive self-test is already active", endpoint=str(device.path)))
    # Typed findings provide uncertainty, not an inference that the disk is busy.
    # The independent admission machinery still decides affected operations.
    for item in findings:
        if item.category in ("ownership", "current-activity") and item.code != "H-ACTIVE-USE":
            observations.append(UsageEvidence(item.code, "unknown", item.message,
                str(item.source), str(device.path)))
    unique = {}
    for item in observations:
        if not isinstance(item, UsageEvidence):
            raise TypeError("Usage evidence must be an immutable UsageEvidence")
        unique[(item.code, item.state, item.detail, item.endpoint)] = item
    evidence = tuple(unique.values())
    complete = bool(getattr(device, "usage_checked", False))
    state = ("active" if any(item.state == "active" for item in evidence) else
             "unknown" if not complete or any(item.state == "unknown" for item in evidence) else "inactive")
    roles = tuple(dict.fromkeys(item.role for item in evidence if item.role))
    return UsageAssessment(state, evidence, roles, complete)


def summarize_layout(device):
    """Detach signatures/partition paths without inferring files or emptiness."""
    partitions = tuple(str(item.path) for item in getattr(device, "children", ()))
    unique = {}
    for item in getattr(device, "storage_signatures", ()):
        kind = item.get("type")
        if not isinstance(kind, str) or not kind:
            continue
        record = LayoutSignature(kind, str(item.get("path", "")), str(item.get("source", "unreported")))
        unique[(record.kind, record.path, record.source)] = record
    signatures = tuple(unique.values())
    complete = bool(getattr(device, "signature_probe_complete", False))
    state = "detected" if partitions or signatures else "unrecognized" if complete else "unknown"
    return LayoutSummary(state, partitions, signatures, complete)


def layout_binding(device):
    """Stable, source-independent geometry/signature facts reviewed before effects.

    An unrecognized signature is not proof of an empty disk. Include observed
    partition identity/range and completeness, not transient query ordering.
    """
    parts = tuple(sorted((str(child.path), str(child.major_minor), child.start, child.size)
                         for child in getattr(device, "children", ())))
    signatures = tuple(sorted(set((str(item.get("path", "")), str(item.get("type", "")).lower())
                                  for item in getattr(device, "storage_signatures", ())
                                  if isinstance(item, dict) and item.get("type"))))
    return {"partitions": parts, "signatures": signatures,
            "signature_probe_complete": bool(getattr(device, "signature_probe_complete", False))}
