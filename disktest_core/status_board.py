"""One projection of the current actors from already established observations.

No method in this module probes a device, pid or filesystem. A reported native
worker, outstanding callback, external advisory subtree, firmware activity
and journal writer are different custody/evidence classes.
"""
import time


def snapshot(runner, native=None, primary_present=False):
    now = time.monotonic()
    log = getattr(runner.ui, "log", None)
    recording = {"path": getattr(log, "path", "") or "",
                 "level": getattr(log, "level", "none"),
                 "writer_pid": getattr(log, "_worker_pid", None),
                 "active": bool(getattr(log, "active", False)),
                 "failed": bool(getattr(log, "failed", False)),
                 "closed": bool(getattr(log, "closed", False)),
                 "discarded": bool(getattr(log, "discarded", False)),
                 "last_written_sequence": getattr(log, "last_written_sequence", 0),
                 "last_synchronized_sequence": getattr(log, "last_synchronized_sequence", 0)}
    pending = getattr(log, "pending_io", None)
    if isinstance(pending, dict):
        recording["pending_operation"] = pending["operation"]
        recording["pending_state"] = pending["state"]
        recording["pending_seconds"] = max(0.0, now - pending["started_monotonic"])
    active = getattr(runner, "active", None)
    if native is None and active is not None:
        native = {"pid": getattr(active, "pid", None), "state": getattr(runner, "state", "unknown"),
                  "observation": "existing supervisor ownership; no fresh task observation"}
    others = []
    for attribute in ("internal_actor", "advisory_actor", "firmware_actor"):
        observed = getattr(runner, attribute, None)
        if observed:
            actor = dict(observed)
            began = actor.pop("began_monotonic", now)
            updated = actor.pop("observed_monotonic", began)
            actor["elapsed_seconds"] = max(0.0, now - began)
            actor["observation_age_seconds"] = max(0.0, now - updated)
            others.append(actor)
    return {"native": native, "additional_actors": others, "recording": recording,
            "primary_presentation_present": primary_present, "coverage_validated": False, "hardware_quiescence_established": False,
            "simulated": bool(getattr(runner, "simulated", False))}


def additional_lines(board):
    """Human-readable rows for supplementary actors; native/journal have owners."""
    if not board.get("primary_presentation_present"):
        native, log = board["native"], board["recording"]
        if native:
            yield "Native worker", "PID %s | %s; %s" % (
                native.get("pid", "unknown"), native.get("state", "unknown"),
                native.get("observation", "prior supervision observation"))
        if log["active"] or log["failed"]:
            value = "%s | %s | writer PID %s; acknowledged %s, synchronized %s%s" % (
                log["level"], log["path"] or "destination unknown", log["writer_pid"],
                log["last_written_sequence"], log["last_synchronized_sequence"],
                "; delivery failed" if log["failed"] else "")
            if log.get("pending_operation"):
                value += "; %s: %s (%.1fs)" % (log["pending_operation"], log["pending_state"], log["pending_seconds"])
            yield "Recording", value
    for actor in board["additional_actors"]:
        identity = actor.get("activity_id") or "device-managed"
        if actor.get("pid") is not None:
            identity += " / PID %s" % actor["pid"]
        summary = "%s | %s | %s; elapsed %.1fs; observation age %.1fs" % (
            identity, actor["label"], actor["state"], actor["elapsed_seconds"],
            actor["observation_age_seconds"])
        if actor.get("summary"):
            summary += "; " + actor["summary"]
        yield actor["kind"], summary
