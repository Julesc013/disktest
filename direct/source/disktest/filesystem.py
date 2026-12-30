"""B08/B13. Ext4 file round trip in this order's private mount scope."""

from pathlib import Path

from .command import Commands
from .model import Device, FileProof, Mount, Plan


def exercise_filesystem(child: Device, plan: Plan, commands: Commands) -> FileProof:
    """Own the full lifecycle. Settle owned mounts on Skip, End and failure."""
    raise NotImplementedError("B08")


def create_ext4(child: Device, plan: Plan, commands: Commands) -> str:
    """Use only the verified temporary child. Prohibit implicit discard."""
    raise NotImplementedError("B08")


def mount_private(child: Device, path: Path, filesystem_id: str, commands: Commands) -> Mount:
    """Verify the actual source and mount identity on each fresh mount."""
    raise NotImplementedError("B08")


def write_known_file(fd: int, expected: bytes, commands: Commands) -> int:
    """Write deterministic nonzero bytes and record only the confirmed count."""
    raise NotImplementedError("B08")


def flush_file(fd: int, directory_fd: int, commands: Commands) -> None:
    """Persist this file and its directory separately in the order's worker."""
    raise NotImplementedError("B08/B13")


def unmount_owned(mount: Mount, commands: Commands) -> None:
    """Release only the matching mount, then confirm actual absence."""
    raise NotImplementedError("B08")


def compare_file(fd: int, expected: bytes, commands: Commands) -> int:
    """After a new mount, check independent expected bytes and exact EOF."""
    raise NotImplementedError("B08")
