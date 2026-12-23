"""Absolute observation deadlines for a single unchanged impediment."""
from dataclasses import dataclass
from typing import Optional


OBSERVATION_PERIOD = 60
INITIAL_RETRIES = (1, 3, 7, 15)


@dataclass(frozen=True)
class Retry:
    origin: int
    delay: int
    due: int
    absent: bool
    read_blocks: Optional[int] = None


def deferred(previous, now, phase=None, *, absent=False):
    origin = previous.origin if previous else now
    delay = min(OBSERVATION_PERIOD, 2 * previous.delay) if previous else 1
    due = now + delay
    if phase is not None:
        first = origin + OBSERVATION_PERIOD + (phase - origin) % OBSERVATION_PERIOD
        # A single late callback consumes all elapsed deadlines.
        early = tuple(origin + seconds for seconds in INITIAL_RETRIES)
        deadlines = early + ((early[-1] + first) // 2, first)
        due = next((tick for tick in deadlines if tick > now),
                   now + 1 + (phase - now - 1) % OBSERVATION_PERIOD)
    return Retry(origin, delay, due, absent)
