"""One projection of the current actors from already established observations.

No method in this module probes a device, pid or filesystem. A reported native
worker, outstanding callback, external advisory subtree, firmware activity
and journal writer are different custody/evidence classes.
"""
import math
import time

from . import recording as recording_set
from . import text_formatting


def recording_snapshot(log, now):
    observed = {"path": getattr(log, "path", "") or "", "role": getattr(log, 'role', 'operator'),
                "level": getattr(log, "level", "none"), "writer_pid": getattr(log, "_worker_pid", None),
                "active": bool(getattr(log, "active", False)), "failed": bool(getattr(log, "failed", False)),
                "closed": bool(getattr(log, "closed", False)),
                "closed_cleanly": bool(getattr(log, "closed_cleanly", False)), "discarded": bool(getattr(log, "discarded", False)),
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



def pause_snapshot(runner, native=None, *, command="", show_details=False):
    """Collect only cached procedure, worker and recording facts for controls.

    The execution owner supplies current accepted coverage via a pure callback.
    This presentation layer neither probes nor treats the snapshot as authority.
    """
    board = snapshot(runner, native, primary_present=True)
    board['control_required'] = True
    board['pause_control'] = True
    board['surface_active'] = getattr(runner, 'surface_session', None) is not None
    board['show_details'] = bool(show_details)
    board['command'] = str(command)
    context = getattr(runner, 'status_context', None)
    if callable(context):
        values = context()
        if isinstance(values, dict):
            fields = {}
            for key in ('stage', 'reason', 'next_action', 'incident_id'):
                if isinstance(values.get(key), str) and values[key]:
                    fields[key] = values[key]
            for key in ('confirmed_bytes', 'total_bytes', 'holes_bytes', 'round', 'round_limit',
                        'correction_start', 'correction_bytes'):
                if type(values.get(key)) is int and values[key] >= 0:
                    fields[key] = values[key]
            remaining = values.get('remaining_seconds')
            if type(remaining) in (int, float) and math.isfinite(remaining) and remaining >= 0:
                fields['remaining_seconds'] = remaining
            board['procedure'] = fields
    # A low-level standalone supervisor may have no procedure provider. In
    # that case technical custody is the useful status; do not hide it.
    if not board.get('procedure'):
        board['show_details'] = True
    return board


def pause_lines(board, detailed=False):
    """Canonical summary with optional technical details (also available in Debug)."""
    procedure = board.get('procedure', {})
    native = board.get('native')
    log = board['recording']
    if procedure:
        if procedure.get('reason'):
            yield 'Reason', procedure['reason'], 'strong'
        if procedure.get('incident_id'):
            yield 'Incident', procedure['incident_id'], 'activity'
        correction = text_formatting.exact_parent_range(procedure.get('correction_start'), procedure.get('correction_bytes'))
        if correction:
            yield 'Recorded correction scope', correction + '; verification pending', 'danger'
        confirmed, total = procedure.get('confirmed_bytes'), procedure.get('total_bytes')
        if type(confirmed) is int and type(total) is int and 0 <= confirmed <= total and total > 0:
            value = '%s / %s confirmed' % (text_formatting.readable_bytes(confirmed), text_formatting.readable_bytes(total))
            holes = procedure.get('holes_bytes')
            if type(holes) is int and 0 <= holes <= total:
                value += '; %s unproved' % text_formatting.readable_bytes(holes)
            yield 'Progress', value, 'strong'
        if 'round' in procedure and 'round_limit' in procedure:
            value = '%s/%s rounds' % (procedure['round'], procedure['round_limit'])
            if 'remaining_seconds' in procedure:
                value += ' · %.0fs left' % procedure['remaining_seconds']
            yield 'Recovery', value, 'recovery'
        if procedure.get('next_action'):
            yield 'Next', procedure['next_action'], 'strong'
    exited = native and native.get('state') == 'completed'
    # A raw transfer count is a distinct observation even when proof is absent.
    if native and type(native.get('reported_bytes')) is int and native['reported_bytes'] >= 0:
        value = '%s reported' % text_formatting.readable_bytes(native['reported_bytes'])
        if type(native.get('expected_bytes')) is int:
            value += ' / %s' % text_formatting.readable_bytes(native['expected_bytes'])
        yield 'Last report' if exited else 'In flight', value + '; not accepted coverage', 'activity'
    elif native and not exited and not board.get('surface_active'):
        yield 'In flight', 'No completed byte count reported; ETA unknown.', 'activity'
    if detailed:
        if native is None:
            yield 'Attempt', 'none at this control boundary', 'normal'
            yield 'Native worker', 'none at this control boundary', 'normal'
        elif exited:
            yield 'Last command', native.get('command_id', 'unknown') + ' • exit observed', 'normal'
        else:
            yield 'Attempt', native.get('command_id', 'unknown'), 'normal'
            yield 'Native worker', 'PID %s / group %s; %s' % (
                native.get('pid', 'unknown'), native.get('pgid', 'unknown'), native.get('process_model', 'unknown')), 'normal'
            states = native.get('observed_task_states')
            observed = ('not yet observed; suspension is unconfirmed' if states is None else
                        ', '.join('%s=%s' % (state, count) for state, count in sorted(states.items()))
                        if states else 'no live tasks observed; output/result may still be settling')
            yield 'Task states', observed, 'normal'
            age = native.get('no_increase_active_seconds')
            output = ('last native output %.1fs ago' % native['output_age_seconds']
                      if native.get('output_observed') else 'no native output yet')
            progress = ('byte progress not yet reported' if native.get('reported_bytes') is None else
                        'no increase observed; byte watchdog not started' if age is None else
                        'no byte increase for %.1fs active time' % age)
            yield 'Freshness', output + '; ' + progress, 'normal'
            remaining = native.get('deadline_remaining_seconds')
            yield 'Deadline', 'none for this command' if remaining is None else (
                '%.1fs active time remaining; confirmed pauses excluded' % remaining), 'normal'
        destination = log['path'] or 'not established'
        if log['discarded'] or log['level'] == 'none':
            recording_text, destination = 'none', 'none'
        elif log['failed']:
            recording_text = 'failed; evidence delivery is incomplete'
        elif log['closed']:
            recording_text = 'closed; final synchronization %s' % ('confirmed' if log['closed_cleanly'] else 'unconfirmed')
        elif not log['active']:
            recording_text = '%s; buffered before destination; no file open' % log['level']
            destination = 'not selected; no file open'
        else:
            writer = log['writer_pid']
            recording_text = '%s; %s; acknowledged event %s, synchronized event %s' % (
                log['level'], 'writer PID %s' % writer if writer is not None else 'no isolated writer',
                log['last_written_sequence'], log['last_synchronized_sequence'])
        yield 'Recording', recording_text, 'warning' if log['failed'] else 'normal'
        yield 'Log destination', destination, 'normal'
        for extra in board.get('additional_recordings', ()):
            if extra['discarded'] or extra['level'] == 'none':
                continue
            label = 'Private Debug' if extra.get('role') == 'internal-debug' else 'Additional recording'
            value = '%s; %s; acknowledged %s, synchronized %s' % (
                extra['level'], extra['path'] or 'destination unknown',
                extra['last_written_sequence'], extra['last_synchronized_sequence'])
            yield label, value, 'warning' if extra['failed'] else 'normal'
    elif log['failed']:
        yield 'Recording', 'failed; evidence delivery is incomplete', 'warning'
    for label, value in additional_lines(board):
        yield label, value, 'activity'
