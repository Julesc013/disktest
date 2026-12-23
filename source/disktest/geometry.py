"""Byte geometry shared by discovery, planning, transfer and replay.

This is the representation supported by the ordinary block provider. It
doesn't authorise a route. The kernel, transport and protection path must
independently confirm it. A protocol-specific payload needn't be a Linux LBA.
"""
# Linux ABI. sysfs sector counts and stat.st_blocks do not use the disk LBA.
SECTOR_BYTES = 512
ALLOCATION_BYTES = 512
MAX_OFFSET = (1 << 63) - 1
# Upper bound of the supported Linux block representation (blkdev.h).
# Older kernels and individual paths can expose a smaller maximum.
MAX_BLOCK_BYTES = 64 * 1024
# UEFI GPT minimum partition entry array. Larger LBAs require zero padding.
ENTRY_COUNT = 128
ENTRY_BYTES = 128
ARRAY_BYTES = ENTRY_COUNT * ENTRY_BYTES
MBR_BYTES = 512
IO_BUFFER_BYTES = 1 << 20
# Scheduling latency and memory choices, independent of durable checkpoints.
DIRECT_REQUEST_BYTES = 8 << 20
# Direct orders settle at most this much in one ticket. A profile may
# request a longer transfer, but a system call cannot span two tickets.
MAX_CHECKPOINT_BYTES = 1 << 30
ZERO_BUFFER_BYTES = 8 << 20
PATTERN_BATCH_BYTES = 16 << 20


def block_unit(n):
    return type(n) is int and SECTOR_BYTES <= n <= MAX_BLOCK_BYTES and not n & (n-1)


def aligned_pair(logical, physical):
    return (block_unit(logical) and type(physical) is int and logical <= physical <= MAX_OFFSET
            and not physical & (physical-1))


def valid_extent(blocks, logical):
    return block_unit(logical) and type(blocks) is int and 0 < blocks <= MAX_OFFSET // logical


def array_blocks(unit):
    return (ARRAY_BYTES + unit - 1) // unit
