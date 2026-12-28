"""Closed, versioned rules for the offline exercise. No executable policy values."""
import hashlib
import json
import re
from dataclasses import asdict, dataclass, field
from functools import cached_property
from typing import Optional, Tuple

from . import site

from .geometry import (block_unit, valid_extent, aligned_pair, DIRECT_REQUEST_BYTES,
                       MAX_OFFSET, SECTOR_BYTES)
from .inventory import ARRAY_NAMES, array_reason
from .model import LayoutObservation, LayoutState, LONG_STEPS, valid_text, Order, Target
from .procedure import EXTENDED_SELF_TEST, Procedure, resolve


@dataclass(frozen=True)
class Plan:
    target: Target
    order: Order
    revision: str
    digest: str
    surface: Optional[str]
    readback: bool
    stability_seconds: int
    used_warn_at: Optional[int]
    used_fail_at: Optional[int]
    spare_min: Optional[int]
    write_limit_blocks: int
    retry_write_blocks: int
    full_write_blocks: Optional[int]
    transfer: Optional[str]
    procedure: Procedure
    received_layout: LayoutState = LayoutState.UNKNOWN

    source: str = field(default="", repr=False, compare=False)
    request_bytes: int = DIRECT_REQUEST_BYTES
    sample_alternative: Optional[str] = None
    received_fingerprint: Optional[str] = None
    zero_request_bytes: Optional[int] = None
    rule_ids: Tuple[str, ...] = ()
    retry_verify_mismatch: bool = False
    retry_sample_mismatch: bool = False

    def request_for(self, method, *, retry=False):
        if method != "zero" or self.zero_request_bytes is None:
            return self.request_bytes
        if retry:
            return min(self.request_bytes, self.zero_request_bytes)
        return self.zero_request_bytes

    @property
    def principal_write_limit(self):
        return None if self.full_write_blocks is None else self.full_write_blocks*self.target.logical

    def validate(self):
        resolved = plan(self.target, self.order, self.source,
                        layout=LayoutObservation(self.target, self.received_layout, self.received_fingerprint))
        if resolved.transfer or resolved.scope_digest != self.scope_digest:
            raise PermissionError(resolved.transfer or "plan differs from reviewed definition")

    @property
    def requires_self_test(self):
        return EXTENDED_SELF_TEST in self.procedure.required

    def wear_band(self, reading):
        used = reading.used_percent()
        if self.used_fail_at is None or used is None:
            return "unknown"
        if used >= 100:
            return "exhausted"
        if used >= self.used_fail_at:
            return "reject"
        return "warning" if used >= self.used_warn_at else "normal"

    @cached_property
    def scope_digest(self):
        """Includes effective options and the entire reviewed target and order."""
        values = asdict(self)
        del values["source"]
        for option in ("retry_verify_mismatch", "retry_sample_mismatch"):
            if values[option] is False:  # Preserve pre-option approvals.
                del values[option]
        data = json.dumps(values, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(data.encode("utf-8")).hexdigest()


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate key " + key)
        result[key] = value
    return result


def _fields(row, names):
    if type(row) is not dict:
        raise ValueError("expected object with " + names)
    wrong = set(row) ^ set(names.split())
    if wrong:
        raise ValueError("unknown or missing fields " + repr(sorted(wrong)))


def _integer(value, low, high):
    return type(value) is int and low <= value <= high


def _read(text):
    rules = json.loads(text, object_pairs_hook=_unique)
    by_class = type(rules) is dict and rules.get("schema") == 2
    names = "schema revision transfer profiles"
    if by_class and "rules" in rules:
        names += " rules"
        site.validate(rules["rules"])
    if not by_class:
        names += " stability_seconds retry_write_blocks"
    if type(rules) is dict and "providers" in rules:
        names += " providers"
    if type(rules) is dict and "allow_missing_order" in rules:
        names += " allow_missing_order"
        if type(rules["allow_missing_order"]) is not bool:
            raise ValueError("allow_missing_order must be boolean")
    _fields(rules, names)
    if not _integer(rules["schema"], 1, 2):
        raise ValueError("unknown schema")
    if type(rules["revision"]) is not str or not rules["revision"].strip():
        raise ValueError("revision required")
    if not by_class and not _integer(rules["stability_seconds"], 1, 86400):
        raise ValueError("stability_seconds")
    if not by_class and not _integer(rules["retry_write_blocks"], 0, 2**63 - 1):
        raise ValueError("retry_write_blocks")
    names = rules["transfer"]
    if type(names) is not list or any(type(x) is not str or not x.strip() for x in names):
        raise ValueError("expected transfer aliases")
    aliases = frozenset(x.strip().upper() for x in names)
    if len(aliases) != len(names):
        raise ValueError("duplicate transfer alias")

    profiles = rules["profiles"]
    _fields(profiles, "hdd ssd")
    hdd, ssd = profiles["hdd"], profiles["ssd"]
    if type(hdd) is dict and "write_limit_blocks" in hdd and not _integer(
            hdd["write_limit_blocks"], 1, 2**63 - 1):
        raise ValueError("write_limit_blocks")
    for profile, fields in ((hdd, "surface readback"),
                            (ssd, "surface used_warn_at used_fail_at spare_min")):
        if by_class:
            fields += " sample_bytes retry_bytes principal_write_bytes stability_seconds"
        elif profile is ssd:
            fields += " write_limit_blocks full_write_blocks"
        elif type(hdd) is dict and "write_limit_blocks" in hdd:
            fields += " write_limit_blocks"
        options = ("allow_firmware_long_step", "allow_sample_pass")
        if by_class:
            options += ("retry_sample_mismatch",)
        if by_class and profile is hdd:
            options += ("retry_verify_mismatch",)
        for option in options:
            if type(profile) is dict and option in profile:
                if type(profile[option]) is not bool:
                    raise ValueError(option)
                fields += " " + option
        for key in ("request_bytes", "zero_request_bytes", "checkpoint_bytes"):
            if type(profile) is dict and key in profile:
                size = profile[key]
                if not _integer(size, SECTOR_BYTES, MAX_OFFSET) or size % SECTOR_BYTES:
                    raise ValueError(key)
                fields += " " + key
        _fields(profile, fields)
        if by_class:
            for key in ("sample_bytes", "retry_bytes", "principal_write_bytes"):
                if not _integer(profile[key], 1 if key == "sample_bytes" else 0, 2**63-1):
                    raise ValueError(key)
            if not _integer(profile["stability_seconds"], 1, 86400):
                raise ValueError("stability_seconds")
    if hdd["surface"] != "zero" or type(hdd["readback"]) is not bool or ssd["surface"] != "read":
        raise ValueError("unsupported surface profile")
    for key in ("used_warn_at", "used_fail_at", "spare_min"):
        if not _integer(ssd[key], 0, 100):
            raise ValueError(key)
    if ssd["used_warn_at"] >= ssd["used_fail_at"]:
        raise ValueError("wear threshold order")
    if not by_class and not _integer(ssd["write_limit_blocks"], 1, 2**63 - 1):
        raise ValueError("write_limit_blocks")
    if not by_class and not _integer(ssd["full_write_blocks"], 0, 2**63 - 1):
        raise ValueError("full_write_blocks")
    return rules, aliases | ARRAY_NAMES


def allowances(rules, media, logical):
    """Return exact block ceilings for this attachment, plus its observation window."""
    row = rules["profiles"][media]
    if rules["schema"] == 1:
        return (row.get("write_limit_blocks", 1), rules["retry_write_blocks"],
                row.get("full_write_blocks"), rules["stability_seconds"])
    amounts = row["sample_bytes"], row["retry_bytes"], row["principal_write_bytes"]
    if not block_unit(logical) or any(n % logical for n in amounts):
        raise ValueError("Write allowances must be exact multiples of the logical block size")
    sample, retry, principal = (n//logical for n in amounts)
    return sample, retry, principal, row["stability_seconds"]


def _restriction(target, order, aliases):
    for name in ((target.brand,) if order.brand == "" else (order.brand, target.brand)):
        if not valid_text(name):
            return "Missing brand"
        reason = array_reason(name, target.model, aliases)
        if reason:
            return reason
    if type(target.identity) is not str or not target.identity.strip() or not _integer(
            target.instance, 1, 2**63 - 1):
        return "Missing binding"
    if target.exclusive is not True or target.ordinary is not True or target.supported is not True:
        return "Use, ownership or access path unverified"
    if target.media not in ("hdd", "ssd"):
        return "Unknown medium"
    if (not valid_extent(target.blocks, target.logical)
            or not _integer(target.pi, 0, 3)
            or (target.physical is not None and not aligned_pair(target.logical, target.physical))):
        return "Unsupported geometry or protection"
    if not _integer(target.io_pi, 0, 3) or target.io_pi != target.pi:
        return "I/O path does not confirm this protection type"
    if any(type(value) is not bool for value in
           (target.discard_supported, target.extended_self_test_supported, target.short_self_test_supported)):
        return "Invalid provider capability"
    if order.short_self_test and not target.short_self_test_supported:
        return "Short self-test support is unverified"
    if order.discard and target.discard_supported is not True:
        return "Requested discard has no confirmed support on this attachment"
    if order.allow_writes is not True:
        return "This qualification requires a verified write sample"
    if target.media != "ssd" and (order.scratch or order.discard):
        return "No method for this combination of effects"
    return None


def _layout_permits(surface, received, scratch):
    return (surface not in ("read", None) or scratch
            or received in (LayoutState.BLANK, LayoutState.TEST_DATA))


def initial_workloads(offered, received):
    """Before entry only the provider and known layout can narrow the menu.

    Auto may depend on the order. Resolve it only after the operator replies.
    The station has no scratch provider for a received layout.
    """
    return tuple(mode for mode in offered if mode == "auto"
                 or _layout_permits(site.HOST_SURFACES.get(mode), received, False))


def plan(target, order, text, *, layout=None):
    rules, aliases = _read(text)
    if layout is not None and (type(layout) is not LayoutObservation
                               or type(layout.state) is not LayoutState
                               or not target.matches(layout.target)):
        raise ValueError("layout observation does not describe the selected attachment")
    received_layout = layout.state if layout is not None else LayoutState.UNKNOWN
    valid_number = (rules.get("allow_missing_order", False) if order.number is None else
                    valid_text(order.number))
    if (not valid_number or type(order.observed_brand) is not bool
            or (order.observed_brand and (not order.brand or order.brand != target.brand))
            or any(type(x) is not bool for x in
                   (order.scratch, order.discard, order.allow_writes, order.extended_self_test, order.tail_sample,
                    order.short_self_test))):
        raise ValueError("invalid order")
    if type(order.long_step) is not str or order.long_step not in LONG_STEPS:
        raise ValueError("unknown long step")
    restriction = _restriction(target, order, aliases)
    fingerprint = layout.fingerprint if layout is not None else None
    if received_layout is LayoutState.TEST_DATA or (
            received_layout is LayoutState.LABELLED and fingerprint is not None):
        if type(fingerprint) is not str or not re.fullmatch("[0-9a-f]{64}", fingerprint):
            restriction = restriction or "Received layout needs an endpoint observation"
    elif fingerprint is not None:
        raise ValueError("Unexpected endpoint observation")
    profile = rules["profiles"].get(target.media, {})
    digest = hashlib.sha256(json.dumps(rules, sort_keys=True).encode()).hexdigest()
    surface = {"auto": profile.get("surface", ""), "smart": None, **site.HOST_SURFACES}[order.long_step]
    rule_ids = ()
    if rules.get("rules") and restriction is None:
        surface, rule_ids, restriction = site.resolve(rules["rules"], target, order, received_layout, surface)
    request = profile.get("request_bytes", DIRECT_REQUEST_BYTES)
    zero_request = profile.get("zero_request_bytes")
    if block_unit(target.logical):
        for key, value in (("request_bytes",request), ("zero_request_bytes",zero_request),
                           ("checkpoint_bytes",profile.get("checkpoint_bytes"))):
            if value is not None and value % target.logical:
                raise ValueError(key+" must contain whole logical blocks")
    sample, retry, principal, stability = 0, 0, 0, 0
    if target.media in ("hdd", "ssd"):
        try:
            sample, retry, principal, stability = allowances(rules, target.media, target.logical)
        except ValueError as exc:
            restriction = restriction or str(exc)
    if restriction is None:
        if order.tail_sample and (target.blocks < 2 or sample < 2):
            restriction = "Opposite-end sampling needs two distinct blocks and two approved writes"
        elif profile.get("readback") and surface != "zero":
            restriction = "This profile requires an independently compared zero"
        elif (order.extended_self_test or surface is None) and target.extended_self_test_supported is not True:
            restriction = "Extended self-test support is unverified"
        elif surface is None and not profile.get("allow_firmware_long_step", False):
            restriction = "This profile requires a full host workload"
        elif not _layout_permits(surface, received_layout, order.scratch):
            restriction = "Read or SMART cannot produce the required blank final layout without an approved change"
        elif surface in ("zero", "pattern") and principal is not None:
            if target.blocks > principal:
                restriction = "Principal %s write exceeds the approved full-write scope" % target.media.upper()
            elif order.scratch or order.discard:
                restriction = "Review the conflicting temporary or final layout first"
    readback = surface == "pattern" or profile.get("readback", False)
    procedure = resolve(target, order, surface, readback, rules.get("providers", {}))
    missing = procedure.blocked(())
    if restriction is None and missing:
        restriction = "Missing required provider for " + ", ".join(missing)
    alternative = None
    if (profile.get("allow_sample_pass") and surface in ("read", "zero") and not readback
            and not order.discard):
        alternative = surface
    return Plan(target, order, rules["revision"], digest, surface,
                readback, stability,
                profile.get("used_warn_at"), profile.get("used_fail_at"), profile.get("spare_min"),
                sample, retry, principal,
                restriction, procedure, received_layout, text, request, alternative, fingerprint, zero_request, rule_ids,
                surface in ("pattern", "zero") and profile.get("retry_verify_mismatch", False),
                profile.get("retry_sample_mismatch", False))
