"""B01–B04/B13. Selected-target identity, live use and access."""

from typing import ContextManager, FrozenSet, Sequence

from .command import Commands
from .model import Device, DeviceId, Graph, Mount, OpenTarget, Plan, Use


def resolve(ref: str) -> Device:
    """Resolve a single reference without invoking a picker or bus allow-list."""
    raise NotImplementedError("B01")


def related(dev_id: DeviceId) -> Graph:
    """Track backing members, aliases and overlaps by observed kernel identity."""
    raise NotImplementedError("B02")


def protect(graph: Graph, mounts: Sequence[Mount],
            boot_ids: FrozenSet[DeviceId]) -> FrozenSet[DeviceId]:
    """Return live system members, including identified boot and EFI storage."""
    raise NotImplementedError("B02")


def inspect_use(device: Device) -> Use:
    """Observe current use, including active swap files, before private mounts."""
    raise NotImplementedError("B02/B03")


def same_target(device: Device, fd: int) -> bool:
    """Check the opened object, geometry and continuous device binding."""
    raise NotImplementedError("B03")


def claim(device: Device) -> ContextManager[int]:
    """Exclude concurrent orders on the same underlying extent, even by alias."""
    raise NotImplementedError("B13")


def prepare(plan: Plan, claim_fd: int, commands: Commands) -> ContextManager[OpenTarget]:
    """Recheck the approved mounts and target, release only those named, recheck."""
    raise NotImplementedError("B04")


def recheck(target: OpenTarget, effect: str) -> None:
    """Require current identity, authority, use and settled prior actors."""
    raise NotImplementedError("B03/B04")
