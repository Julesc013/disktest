"""Contracts of the offline providers. Data can restrict or reorder known routes."""
from dataclasses import dataclass
from functools import cached_property
from types import MappingProxyType
from typing import Tuple


@dataclass(frozen=True)
class Method:
    proof: str
    unit: str = "target"
    effect: str = "observe"
    alternate: bool = False

    @property
    def providers(self):
        return ("primary", "alternate") if self.alternate else ("primary",)


SHORT_SELF_TEST = "short-self-test"
EXTENDED_SELF_TEST = "extended-self-test"
FIRMWARE = frozenset((SHORT_SELF_TEST, EXTENDED_SELF_TEST))
METHODS = MappingProxyType({
    "baseline": Method("initial-health", alternate=True),
    "health": Method("setup-health", alternate=True),
    "post": Method("final-health", alternate=True),
    "monitor": Method("interim-health", alternate=True),
    "wear": Method("endurance", alternate=True),
    "label": Method("temporary-layout", effect="layout", alternate=True),
    "clear": Method("layout-restoration", effect="layout"),
    "verify": Method("end-layout"),
    "activity": Method("actor-quiescence"),
    "path": Method("path-correlation"),
    "identify": Method("attachment"),
    "probe": Method("barrier-investigation", "blocks"),
    "localise": Method("reported-address", "blocks"),
    "stability": Method("delayed-comparison", "blocks"),
    "write": Method("sample-write", "blocks", "write"),
    "flush": Method("persistence", "blocks", "barrier"),
    "compare": Method("sample-comparison", "blocks"),
    "zero": Method("whole-zero", "blocks", "write"),
    "pattern": Method("whole-pattern", "blocks", "write"),
    "read": Method("host-read", "blocks"),
    "readback": Method("whole-comparison", "blocks"),
    "discard": Method("deallocation", "blocks", "discard"),
    SHORT_SELF_TEST: Method("short-native-completion", effect="firmware"),
    EXTENDED_SELF_TEST: Method("native-completion", effect="firmware"),
})
MUTATIONS = frozenset(k for k, v in METHODS.items() if v.effect in ("write", "layout", "discard"))
HEALTH = frozenset(k for k, v in METHODS.items() if v.proof.endswith("-health") or v.proof == "endurance")


def _overrides(data):
    if type(data) is not dict:
        raise ValueError("provider lists must be keyed by method")
    for name, routes in sorted(data.items()):
        if name not in METHODS or type(routes) is not list:
            raise ValueError("unknown method or invalid route list")
        spec = METHODS[name]
        selected = []
        for row in routes:
            if type(row) is not dict or set(row) != {"route", "proof", "unit", "effect"}:
                raise ValueError("need a complete provider contract")
            route = row["route"]
            if (route not in spec.providers or route in selected
                    or (row["proof"], row["unit"], row["effect"]) != (spec.proof, spec.unit, spec.effect)):
                raise ValueError("non-equivalent or duplicate provider for " + name)
            selected.append(route)
        yield name, tuple(selected)


@dataclass(frozen=True)
class Procedure:
    required: Tuple[str, ...]
    overrides: Tuple[Tuple[str, Tuple[str, ...]], ...]
    principal_bytes: int
    end_content: str
    samples: Tuple[Tuple[int, int], ...]

    @cached_property
    def table(self):
        return MappingProxyType(dict(self.overrides))

    def routes(self, method):
        return self.table.get(method, METHODS[method].providers)

    def route(self, method, unavailable):
        return next((route for route in self.routes(method) if (method, route) not in unavailable), None)

    def evidence_records(self, blocks, surface, window=None):
        """Ordinary path, one witnessed approval and a closing review.

        Each settled method has a review. Every effect also has an intent
        and settlement. Extra probes and unplanned faults can cost more.
        """
        transfers = (blocks - 1)//window if window is not None and surface else 0
        additional = len(self.samples) - 1
        reviews = 2 + len(self.required) + transfers + 3*additional
        if "label" in self.required:
            reviews += 1  # path correlation after the scratch activity check
        effects = sum(method in MUTATIONS or method in FIRMWARE for method in self.required)
        if surface in ("pattern", "zero"):
            reviews += 1  # separate full-pass persistence after the sample
            effects += transfers
        return reviews + 2*(effects + additional)

    def blocked(self, unavailable):
        return tuple(method for method in self.required if self.route(method, unavailable) is None)


def resolve(target, order, surface, readback, providers):
    overrides = tuple(_overrides(providers))
    required = ["baseline", "write", "flush", "compare", "verify", "post"]
    if order.scratch:
        required.extend(("label", "activity", "health", "clear"))
    if surface in METHODS:
        required.append(surface)
    if readback:
        required.append("readback")
    if order.short_self_test:
        required.append(SHORT_SELF_TEST)
    if order.extended_self_test or surface is None:
        required.append(EXTENDED_SELF_TEST)
    if target.media == "ssd":
        required.append("wear")
    if order.discard:
        required.append("discard")
    end = "deallocated" if order.discard else surface if surface in ("pattern", "zero") else "sampled"
    amount = 0
    if surface and type(target.blocks) is int and type(target.logical) is int:
        amount = target.blocks * target.logical * (1 + int(readback))
    samples = ((0, 1),)
    if order.tail_sample and type(target.blocks) is int and target.blocks >= 2:
        samples += ((target.blocks - 1, target.blocks),)
    return Procedure(tuple(required), overrides, amount, end, samples)
