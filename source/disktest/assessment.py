"""Assessment is a pure function of evidence, never of printed messages."""
from .model import Result


# A counter of zero is evidence. A missing value contributes no comparison.
MEDIA_ERRORS = ("media_errors", "read_uncorrected", "write_uncorrected",
                "verify_uncorrected", "offline_uncorrectable")
REMAPS = ("grown_defects", "reallocated")


def changes(observations):
    faults, unresolved, warnings = set(), set(), set()
    first = {}
    for snapshot in observations:
        unresolved.update(snapshot.conflicts)
        fields = snapshot.fields
        if fields.get("pending", 0):
            unresolved.add("Unresolved pending sectors")
        for name in MEDIA_ERRORS + REMAPS:
            if name not in fields:
                continue
            current = fields[name]
            original = first.setdefault(name, current)
            if current > original:
                reason = f"{name} increased from {original} to {current}"
                if name in REMAPS or fields.get("controller_scope"):
                    unresolved.add(reason + " — stability or device attribution unproved")
                else:
                    faults.add(reason)
            elif current < original:
                unresolved.add(f"{name} changed to a lower counter. Check identity and scope")
            elif current:
                warnings.add(f"Existing {name} count {current}")
        if fields.get("percentage_used", 0) >= 50:
            warnings.add(f"Endurance used {fields['percentage_used']}%")
        if fields.get("critical_warning", 0):
            warnings.add(f"NVMe warning bits {fields['critical_warning']}")
        if snapshot.status_bits is not None and snapshot.status_bits & 224:
            warnings.add("SMART reports historical threshold, log or self-test findings")
    return sorted(faults), sorted(unresolved), sorted(warnings)


def assess(*, verified, confirmed, requested, observations, continued=False,
           settled=True, start=True, complete=True, uncertain=False):
    if not start:
        return Result(None, ("No Start approval",), False)
    if not 0 <= confirmed <= requested:
        raise ValueError("Invalid coverage")
    adverse = sorted({fault for snapshot in observations for fault in snapshot.adverse_evidence})
    faults, unresolved, warnings = changes(observations)
    adverse.extend(faults)
    reasons = list(adverse) + unresolved + warnings
    uncertain |= bool(unresolved)
    if observations and any(h.observed_id != observations[0].observed_id for h in observations):
        settled = False
    if len({h.unit_serial for h in observations if h.unit_serial}) > 1:
        return Result(None, ("Health identity changed across observations",), False)
    grade = "FAIL" if adverse else None
    if not settled:
        reasons.append("Pending settlement or lost target binding")
    elif uncertain:
        reasons.append("Unresolved transfer error or verification gap")
    elif not verified:
        reasons.append("Insufficient proof — no verified write and readback sample")
    elif len(observations) < 2 or observations[0].phase != "initial" or observations[-1].phase != "final":
        reasons.append("Missing mandatory health observation")
    elif not observations[0].fields and not continued:
        reasons.append("No approval to continue without health")
    elif not adverse:
        grade = "PASS"

    if confirmed != requested:
        reasons.append(f"Limited coverage — {requested-confirmed:,} long bytes outstanding")
    for snapshot in observations:
        if not snapshot.fields:
            reasons.append(f"Warning — {snapshot.phase} health and controller data unavailable")
        elif snapshot.gaps:
            reasons.append(f"Warning — {snapshot.phase} missing critical values: " +
                           ", ".join(snapshot.gaps))
        elif snapshot.optional:
            reasons.append(f"Note — {snapshot.phase} missing optional values: " +
                           ", ".join(snapshot.optional))
    done = (complete and settled and not uncertain and verified and confirmed == requested
            and grade is not None)
    return Result(grade, tuple(dict.fromkeys(reasons)), done)
