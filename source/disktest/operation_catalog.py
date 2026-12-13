"""Closed operation registry and effect groups."""
from dataclasses import dataclass
from typing import Tuple


@dataclass(frozen=True)
class OperationSpec:
    """One source of operation labels, effects, dependencies and editor fields.

    The registry contains data, never executable policy expressions. Builders
    and validators below own command semantics and enforce backend contracts.
    """
    key: str
    title: str
    effect: str = "observe"
    dependencies: Tuple[str, ...] = ()
    parameters: Tuple[str, ...] = ()
    handler: str = ""
    arguments: Tuple[str, ...] = ()
    tool_roles: Tuple[str, ...] = ()


OPERATIONS = (
    OperationSpec("baseline", "Initial identity and health evidence", handler="baseline_evidence"),
    OperationSpec("short", "Short internal self-test", "self-test", parameters=("selftest_timeout", "poll_seconds"), handler="run_selftest", arguments=("short",),
                  tool_roles=("selftest-tool",)),
    OperationSpec("prepare", "Temporary GPT and scratch partition", "metadata", parameters=("scratch_bytes",), handler="prepare",
                  tool_roles=("parted", "refresh-tool", "udevadm", "wipefs", "blockdev", "barrier-tool")),
    OperationSpec("front", "Front sample write and comparison", "payload", ("prepare",), ("sample_bytes",), "front_sample",
                  tool_roles=("fio", "blockdev", "barrier-tool")),
    OperationSpec("filesystem", "Temporary ext4 creation and read-only check", "metadata", ("prepare",), handler="filesystem",
                  tool_roles=("filesystem-tool", "e2fsck", "blockdev", "barrier-tool")),
    OperationSpec("teardown", "Required temporary metadata cleanup", "metadata", ("prepare",), handler="teardown",
                  tool_roles=("wipefs", "refresh-tool", "udevadm", "blockdev", "barrier-tool")),
    OperationSpec("zero", "One full zero write with persistence", "payload", parameters=("timeout",), handler="zero",
                  tool_roles=("dd", "blockdev", "barrier-tool")),
    OperationSpec("compare", "Full zero readback and comparison", "read", ("zero",), ("timeout",), "compare_full_zero",
                  tool_roles=("fio",)),
    OperationSpec("tail", "Tail sample write and comparison", "payload", parameters=("sample_bytes",), handler="tail_sample",
                  tool_roles=("fio", "blockdev", "barrier-tool")),
    OperationSpec("read", "One full logical read", "read", parameters=("timeout", "read_engine", "read_depth"), handler="full_read",
                  tool_roles=("read-tool",)),
    OperationSpec("long", "Extended internal self-test", "self-test", parameters=("selftest_timeout", "poll_seconds"), handler="run_selftest", arguments=("long",),
                  tool_roles=("selftest-tool",)),
    OperationSpec("discard", "Optional final deallocation", "deallocate", ("front", "tail", "read"), ("timeout",), "final_discard",
                  tool_roles=("blkdiscard", "blockdev", "barrier-tool")),
    OperationSpec("post", "Final health, coverage and conclusion", handler="post"),
    OperationSpec("remove", "Approved local SCSI detach", "detach", handler="approved_detach",
                  tool_roles=("sg_start", "sg_sync", "blockdev")),
)


OPERATION_BY_KEY = {item.key: item for item in OPERATIONS}


# These are settlement barriers, independent of successful proof. The two
# scratch consumers may settle independently. Cleanup waits for both, even
# when a consumer failed. Host proof precedes fallback and final effects.
PHASES = (("baseline",), ("short",), ("prepare",), ("front", "filesystem"),
          ("teardown",), ("zero",), ("compare",), ("tail",), ("read",),
          ("long",), ("discard",), ("post",), ("remove",))
SETTLE_AFTER = {key: tuple(other for earlier in PHASES[:index] for other in earlier)
                for index, phase in enumerate(PHASES) for key in phase}
if tuple(SETTLE_AFTER) != tuple(OPERATION_BY_KEY):
    raise ValueError("Operation order and registry disagree")


ACTIVE_OPERATIONS = tuple(spec.key for spec in OPERATIONS if spec.effect != "observe")
MUTATING_OPERATIONS = tuple(spec.key for spec in OPERATIONS
                            if spec.effect in ("metadata", "payload", "deallocate", "detach"))
HOST_TEST_OPERATIONS = tuple(spec.key for spec in OPERATIONS
                             if spec.effect in ("metadata", "payload", "read"))

# Appliance preservation permits evidence gathering and a qualified host read,
# not firmware-test starts, metadata/payload changes, deallocation or detach.
PRESERVATION_OPERATIONS = ("baseline", "read", "post")


DIAGNOSTIC_EXCEPTION = "H-DIAGNOSTIC-EVIDENCE"
