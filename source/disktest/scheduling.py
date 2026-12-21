"""Absolute observation deadlines for a single unchanged impediment."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Retry:
    origin: int
    delay: int
    due: int
    absent: bool


def deferred(previous, now, phase=None, *, absent=False):
    origin = previous.origin if previous else now
    delay = min(60, 2 * previous.delay) if previous else 1
    due = now + delay
    if phase is not None:
        first = origin + 60 + (phase - origin) % 60
        # A single late callback consumes all elapsed deadlines.
        due = next((tick for tick in (origin + 1, origin + 3, origin + 7, origin + 15,
                                      (origin + 15 + first) // 2, first) if tick > now),
                   now + 1 + (phase - now - 1) % 60)
    return Retry(origin, delay, due, absent)
