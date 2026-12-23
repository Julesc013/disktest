"""Optional site choices inside a reviewed policy. No expression language or external lookups."""
import re

from .model import LayoutState, LONG_STEPS, observed_label, valid_text

HOST_SURFACES = {"read": "read", "write": "zero", "verify": "pattern"}
_FACTS = {
    "order.brand": str,
    "order.long_step": LONG_STEPS,
    "drive.maker": str,
    "drive.media": ("hdd", "ssd"),
    "drive.model": str,
    "drive.logical_bytes": int,
    "drive.physical_bytes": int,
    "drive.pi": (0, 1, 2, 3),
    "drive.layout": tuple(x.value for x in LayoutState if x != LayoutState.UNKNOWN),
}
_EFFECTS = {"media_change", "principal_write", "scratch", "discard", "firmware"}


def valid_ids(names):
    return (type(names) is tuple and all(type(n) is str and re.fullmatch("[a-z0-9][a-z0-9_.-]*", n)
                                        for n in names) and tuple(sorted(set(names))) == names)


def _normal(value):
    return value.strip().casefold() if type(value) is str else value


def _valid(field, value):
    kind = _FACTS[field]
    if kind is str:
        return valid_text(value)
    if kind is int:
        return type(value) is int and value > 0
    return type(value) is type(kind[0]) and value in kind


def validate(rows):
    if type(rows) is not list:
        raise ValueError("expected a list of site rules")
    names = set()
    for row in rows:
        if (type(row) is not dict or set(row) - {"id","enabled","when","defaults","forbid"}
                or not valid_ids((row.get("id"),)) or row["id"] in names
                or type(row.get("enabled")) is not bool or type(row.get("when")) is not dict
                or not row["when"] or not ("defaults" in row or "forbid" in row)):
            raise ValueError("malformed or duplicate site rule")
        names.add(row["id"])
        for key, choices in row["when"].items():
            if (key not in _FACTS or type(choices) is not list or not choices
                    or not all(_valid(key, v) for v in choices)
                    or len(set(map(_normal, choices))) != len(choices)):
                raise ValueError("invalid alternatives for "+key)
        default = row.get("defaults")
        if "defaults" in row and (type(default) is not dict or set(default) != {"long_step"}
                or type(default["long_step"]) is not str or default["long_step"] not in HOST_SURFACES):
            raise ValueError("expected a host workload default")
        denied = row.get("forbid")
        if "forbid" in row and (type(denied) is not list or not denied
                or any(type(name) is not str or name not in _EFFECTS for name in denied)
                or len(denied) != len(set(denied))):
            raise ValueError("invalid prohibited effects")


def resolve(rows, drive, order, layout, surface):
    facts = {"order.brand": order.brand, "order.long_step": order.long_step,
             "drive.maker": observed_label(drive.brand), "drive.media": drive.media,
             "drive.model": observed_label(drive.model),
             "drive.logical_bytes": drive.logical, "drive.physical_bytes": drive.physical,
             "drive.pi": drive.pi, "drive.layout": layout.value}
    matched, defaults, restrictions = [], set(), []
    for rule in rows:
        if not rule["enabled"]:
            continue
        missing = []
        for key, allowed in rule["when"].items():
            value = facts[key]
            if not _valid(key, value):
                missing.append(key)
            elif _normal(value) not in map(_normal, allowed):
                break
        else:
            if not missing:
                matched.append(rule["id"])
                if "defaults" in rule and order.long_step == "auto":
                    defaults.add(rule["defaults"]["long_step"])
            if "forbid" in rule:
                restrictions.append((rule["id"], missing, rule["forbid"]))

    names = tuple(sorted(matched))
    if len(defaults) > 1:
        return surface, names, "Site defaults disagree. Select an explicit workload."
    if defaults:
        surface = HOST_SURFACES[next(iter(defaults))]
    # A principal Read still includes a mandatory destructive sample.
    effects = {"media_change"}
    if surface in ("pattern", "zero"):
        effects.add("principal_write")
    if order.scratch:
        effects.add("scratch")
    if order.discard:
        effects.add("discard")
    if order.short_self_test or order.extended_self_test or surface is None:
        effects.add("firmware")
    reasons = []
    for name, missing, forbidden in sorted(restrictions):
        blocked = effects.intersection(forbidden)
        if blocked:
            reason = name+" forbids "+", ".join(sorted(blocked))
            if missing:
                reason += " (unknown "+", ".join(sorted(missing))+")"
            reasons.append(reason)
    return surface, names, " / ".join(reasons) or None
