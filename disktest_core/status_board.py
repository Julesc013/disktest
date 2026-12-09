"""One projection of the current actors from already established observations.

No method in this module probes a device, pid or filesystem. A reported native
worker, outstanding callback, external advisory subtree, firmware activity
and journal writer are different custody/evidence classes.
"""
import time

from . import recording as recording_set


def recording_snapshot(log, now):
    observed = {"path": getattr(log, "path", "") or "", "role": getattr(log, 'role', 'operator'),
                "level": getattr(log, "level", "none"), "writer_pid": getattr(log, "_worker_pid", None),
                "active": bool(getattr(log, "active", False)), "failed": bool(getattr(log, "failed", False)),
                "closed": bool(getattr(log, "closed", False)), "discarded": bool(getattr(log, "discarded", False)),
                "last_written_sequence": getattr(log, "last_written_sequence", 0),
                "last_synchronized_sequence": getattr(log, "last_synchronized_sequence", 0)}
    pending = getattr(log, 'pending_io', None)
    if isinstance(pending, dict):
        observed.update(pending_operation=pending['operation'], pending_state=pending['state'],
                        pending_seconds=max(0.0, now-pending['started_monotonic']))
    return observed


def snapshot(runner, native=None, primary_present=False):
    now = time.monotonic()
    log = recording_set.primary(runner.ui)
    recording = recording_snapshot(log, now)
    additional_recordings = [recording_snapshot(item, now) for item in recording_set.attached(runner.ui) if item is not log]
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
            "additional_recordings": additional_recordings,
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
    for journal in board.get('additional_recordings', ()):
        if journal.get('failed') or journal.get('pending_operation'):
            yield 'Internal Debug' if journal.get('role') == 'internal-debug' else 'Operator recording', (
                'delivery failed' if journal.get('failed') else '%s: %s' % (journal['pending_operation'], journal['pending_state']))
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
