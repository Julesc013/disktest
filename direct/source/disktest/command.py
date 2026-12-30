"""B07/B09/B12. The sole subprocess boundary. No command is enabled."""

from dataclasses import dataclass
from subprocess import Popen
from typing import Callable, Mapping, Optional

from .model import Arguments, Completion, Control, Emit


@dataclass(frozen=True)
class Commands:
    """One per order. Long helpers share the same control and evidence callbacks."""

    control: Callable[[], Optional[Control]]
    emit: Emit

    def run(self, argv: Arguments, *, streams: Mapping[str, int]) -> Completion:
        """Show real arguments first. Keep data descriptors separate from diagnostics."""
        raise NotImplementedError("B07/B12")

    def drain(self, child: Popen) -> None:
        """Drain stdout and stderr while the terminal remains responsive."""
        raise NotImplementedError("B09/B12")

    def request_stop(self, child: Popen) -> None:
        """Signal only the relevant worker. A request is never proof of settlement."""
        raise NotImplementedError("B09")

    def settle(self, child: Popen) -> Completion:
        """Reap and preserve native results. Device effects require their own proof."""
        raise NotImplementedError("B07/B09")
