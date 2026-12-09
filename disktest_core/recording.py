"""Invocation recording roles; no new I/O or procedure authority.

The optional operator activity file and mandatory internal journal are
independent destinations of the same parent-owned event stream.
"""


def attached(ui):
    logs = []
    for log in (getattr(ui, 'internal_log', None), getattr(ui, 'log', None)):
        if log is not None and all(log is not item for item in logs):
            logs.append(log)
    return tuple(logs)


def active(ui):
    return tuple(log for log in attached(ui) if getattr(log, 'active', False))


def failed(ui):
    return any(getattr(log, 'failed', False) for log in attached(ui))


def pending(ui):
    return any(getattr(log, 'pending_io', None) is not None for log in attached(ui))


def debug_log(ui):
    # Explicit single-journal clients and offline fixtures remain supported.
    return next((log for log in active(ui) if log.level == 'debug' and not log.failed), None)


def primary(ui):
    human = getattr(ui, 'log', None)
    return human if human is not None and getattr(human, 'active', False) else debug_log(ui) or human
