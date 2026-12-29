"""Evaluate an explicitly scoped Linux block snapshot without accessing hardware.

A caller must acquire complete, fresh topology and use observations for the
actual target and scope. Eligibility here is evidence for that snapshot.
The opened target, use and exclusive lease still need checking at dispatch.
"""
from collections import defaultdict, deque
from dataclasses import dataclass
import re
from typing import Tuple


DeviceNumber = Tuple[int, int]


@dataclass(frozen=True)
class Block:
    device: DeviceNumber
    instance: int
    identity: str
    physical: bool


@dataclass(frozen=True)
class Edge:
    dependent: DeviceNumber
    backing: DeviceNumber
    kind: str


@dataclass(frozen=True)
class Use:
    device: DeviceNumber
    kind: str


@dataclass(frozen=True)
class Topology:
    blocks: Tuple[Block, ...]
    edges: Tuple[Edge, ...]
    uses: Tuple[Use, ...]
    complete: bool


@dataclass(frozen=True)
class Scope:
    device: DeviceNumber
    instance: int
    identity: str
    dependants: Tuple[DeviceNumber, ...]
    observed_children: Tuple[Block, ...]


def _devnum(number):
    return (type(number) is tuple and len(number) == 2
            and all(type(i) is int and 0 <= i < 2**32 for i in number))


def physical_key(identity):
    """Normalise only the numeric designators. Vendor serials may be case sensitive."""
    if re.fullmatch(r"(?:naa|eui)\.[0-9a-f]+", identity, re.ASCII | re.IGNORECASE):
        return identity.lower()
    return identity


def mounted_objects(source, *, visit=None):
    """Validate each row once. A visitor must discard its work on any error."""
    if type(source) is not str or not source or not source.endswith("\n"):
        raise ValueError("need complete mountinfo text")
    devices, mount_ids = set(), set()
    for line in source.splitlines():
        fields = line.split()
        sep = fields.index("-") if "-" in fields else -1
        if (sep < 6 or len(fields) != sep + 4
                or not all(re.fullmatch(r"[0-9]{1,20}", item) for item in fields[:2])
                or not re.fullmatch(r"[0-9]{1,10}:[0-9]{1,10}", fields[2])):
            raise ValueError("malformed mountinfo record")
        identifier = int(fields[0])
        if identifier in mount_ids or identifier == 0:
            raise ValueError("duplicate or invalid mount ID")
        mount_ids.add(identifier)
        number = tuple(map(int, fields[2].split(":")))
        if not _devnum(number):
            raise ValueError("device number out of bounds")
        if visit is not None:
            visit(number, fields[sep+1], fields[4])
        devices.add(number)
    return frozenset(devices)


def admissions(snapshot):
    """Validate one immutable observation and return a lookup for that observation only."""
    if type(snapshot) is not Topology or snapshot.complete is not True:
        raise PermissionError("host observation scope is incomplete")
    blocks, owners = {}, defaultdict(set)
    for node in snapshot.blocks:
        if (type(node) is not Block or not _devnum(node.device) or node.device in blocks
                or type(node.instance) is not int or node.instance < 1
                or type(node.identity) is not str or not node.identity.strip()
                or type(node.physical) is not bool):
            raise ValueError("malformed or ambiguous block inventory")
        blocks[node.device] = node
        if node.physical:
            owners[physical_key(node.identity)].add(node.device)
    children, counts = defaultdict(list), dict.fromkeys(blocks, 0)
    seen_edges = set()
    partitions, partition_parents = set(), set()
    for link in snapshot.edges:
        if (type(link) is not Edge or not _devnum(link.dependent) or not _devnum(link.backing)
                or link.kind not in ("partition", "holder") or link.dependent not in blocks
                or link.backing not in blocks or (link.dependent, link.backing) in seen_edges):
            raise ValueError("dependency inventory is incomplete or ambiguous")
        if blocks[link.dependent].physical:
            raise PermissionError("a physical whole-device root cannot itself have backing")
        if link.kind == "partition":
            if counts[link.dependent]:
                raise PermissionError("partition needs one whole-device parent")
            partitions.add(link.dependent)
            partition_parents.add(link.backing)
        elif link.dependent in partitions:
            raise PermissionError("partition cannot also be a holder")
        seen_edges.add((link.dependent, link.backing))
        children[link.backing].append(link)
        counts[link.dependent] += 1
    # A host may have partitioned loop or mapped devices. Neither those
    # parents nor their partitions can become physical roots in lookup().
    if partition_parents & partitions:
        raise PermissionError("nested partition inventory")
    pending = deque(node for node, count in counts.items() if count == 0)
    order = []
    while pending:
        parent = pending.popleft()
        order.append(parent)
        for edge in children[parent]:
            counts[edge.dependent] -= 1
            if not counts[edge.dependent]:
                pending.append(edge.dependent)
    if len(order) != len(blocks):
        raise ValueError("dependency inventory contains a cycle")

    reasons = defaultdict(set)
    for use in snapshot.uses:
        if (type(use) is not Use or not _devnum(use.device) or use.device not in blocks
                or use.kind not in ("mount", "swap", "records")):
            raise ValueError("use observation is unresolved or malformed")
        reasons[use.device].add(use.kind)
    # Propagate all uses once, including a common mapper with several
    # backing disks. Every reachable holder is itself disqualifying.
    for parent in reversed(order):
        for edge in children[parent]:
            reasons[parent].update(reasons[edge.dependent])
            if edge.kind == "holder":
                reasons[parent].add("holder")

    def lookup(device):
        if not _devnum(device):
            raise ValueError("invalid selected device number")
        selected = blocks.get(device)
        if selected is None or not selected.physical:
            raise PermissionError("selected object lacks a proved physical whole-device route")
        if owners[physical_key(selected.identity)] != {device}:
            raise PermissionError("multiple paths with unresolved ownership")
        if reasons[device]:
            raise PermissionError("selected scope is in use by " + ", ".join(sorted(reasons[device])))
        # An admitted root can only have direct partitions. Nested partitions
        # are invalid above and holders anywhere below it have been rejected.
        dependants = tuple(sorted(link.dependent for link in children[device]))
        return Scope(device, selected.instance, selected.identity, dependants, tuple(blocks[n] for n in dependants))
    return lookup


def admit(snapshot, device):
    return admissions(snapshot)(device)


def recheck(snapshot, approved):
    """Compare the current closure with the reviewed observation."""
    if type(approved) is not Scope:
        raise PermissionError("need a reviewed host scope")
    current = admit(snapshot, approved.device)
    if current != approved:
        raise PermissionError("reviewed host scope changed")
    return current
