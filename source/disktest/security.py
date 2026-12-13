"""Security observation and identity comparison."""

from . import runtime_errors


SECURITY_FIELDS = ("state", "supported", "enabled", "locked", "frozen", "pw_level_max", "pw_attempts_exceeded", "master_password_id")


def security_observation(obj):
    """Observe ATA access control without inferring TCG encryption/key state.

    smartctl's ata_security.state is IDENTIFY word 128: bits 0..3 report
    supported/enabled/locked/frozen. Missing data stays unknown. SED model names
    and encryption capability do not prove a locked drive or a configured key.
    No unlock, password, revert or Security Send command is issued here.
    """
    out = {"reported": False, "protocol": "unreported", "issues": [],
           "source": "SMART ATA security; TCG/encryption keys are not inspected"}
    out.update((key, None) for key in SECURITY_FIELDS)
    if not isinstance(obj, dict):
        out["issues"].append("security source is malformed")
        return out
    if "ata_security" not in obj:
        return out
    out["reported"], out["protocol"] = True, "ata"
    value = obj["ata_security"]
    if not isinstance(value, dict):
        out["issues"].append("ATA security report is not an object")
        return out
    state = value.get("state")
    valid_state = type(state) is int and 0 <= state <= 65535
    if "state" in value and not valid_state:
        out["issues"].append("ATA security state is not an exact 16-bit value")
    if valid_state:
        out["state"] = state
        out["pw_level_max"] = bool(state & 0x0100)
        out["pw_attempts_exceeded"] = bool(state & 0x0010)
        for index, key in enumerate(("supported", "enabled", "locked", "frozen")):
            out[key] = bool(state & (1 << index))
    for key in SECURITY_FIELDS:
        if key not in value:
            continue
        observed = value[key]
        valid = type(observed) is int and 0 <= observed <= 65535 if key in ("state", "master_password_id") else type(observed) is bool
        if not valid:
            out["issues"].append("malformed ATA security field: " + key)
        elif out[key] is not None and out[key] != observed:
            out["issues"].append("contradictory ATA security field: " + key)
        else:
            out[key] = observed
    if out["supported"] is False and any(out[key] is True for key in ("enabled", "locked", "frozen")):
        out["issues"].append("unsupported ATA security contradicts enabled/locked/frozen state")
    if out["locked"] is True and out["enabled"] is False:
        out["issues"].append("locked ATA security contradicts disabled state")
    return out


def security_fingerprint(observation):
    """Known configuration facts only, no native strings or invented defaults."""
    if not isinstance(observation, dict) or observation.get("issues"):
        return ()
    return tuple((key, observation[key]) for key in SECURITY_FIELDS if observation.get(key) is not None)


def compare_security(expected, obj):
    """Every known security fact must remain present and equal on revalidation."""
    current = security_observation(obj)
    if current["issues"] and security_fingerprint(expected):
        raise runtime_errors.CheckError("Security configuration unresolved: " + "; ".join(current["issues"]))
    for key, value in security_fingerprint(expected):
        if current.get(key) != value:
            raise runtime_errors.CheckError("Fresh SMART query changed or omitted known security configuration: " + key)
    return current


def security_lines(observation):
    if not isinstance(observation, dict) or not observation.get("reported"):
        return ["Security/encryption configuration: unreported; no unlock, key change or erase is performed"]
    labels = []
    for key in ("supported", "enabled", "locked", "frozen"):
        value = observation.get(key)
        labels.append("%s=%s" % (key, "yes" if value is True else "no" if value is False else "unknown"))
    lines = ["ATA security: " + "; ".join(labels),
             "ATA access-control state does not establish TCG encryption/key state; all security configuration is preserved"]
    lines.extend("Security configuration unresolved: " + issue for issue in observation.get("issues", []))
    return lines
