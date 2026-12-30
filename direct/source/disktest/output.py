"""B12. One human record, optional terminal styling and a private debug stream."""

from dataclasses import dataclass
from pathlib import Path
from typing import Optional, TextIO, Tuple

from .model import Fact, Result


@dataclass(frozen=True)
class Style:
    """Presentation choices live here. They cannot affect the reviewed plan."""

    heading: str
    action: str
    success: str
    warning: str
    error: str
    reset: str


@dataclass
class Output:
    screen: TextIO
    debug: TextIO
    human: Optional[TextIO]
    style: Style

    def emit(self, fact: Fact) -> None:
        """Record privately, then send the same durable lines to both human sinks."""
        raise NotImplementedError("B12")

    def progress(self, chunk: bytes) -> None:
        """Keep transient native progress separate from permanent summaries."""
        raise NotImplementedError("B12")

    def enable_log(self, path: Path) -> None:
        """Open a safe off-target file and replay earlier human lines once."""
        raise NotImplementedError("B12")

    def close_run(self, result: Result) -> None:
        """Record delivery status, preserve the terminal and close owned handles."""
        raise NotImplementedError("B12")


def open_run(debug_dir: Path, screen: TextIO) -> Output:
    """Initialise private evidence before device input."""
    raise NotImplementedError("B12")


def human_line(fact: Fact) -> Tuple[str, ...]:
    """Render once, including real arguments, internal actions and their outcomes."""
    raise NotImplementedError("B12")


def terminal_style(screen: TextIO) -> Style:
    """Select a basic palette or plain text for NO_COLOR and unsuitable outputs."""
    raise NotImplementedError("B12")
