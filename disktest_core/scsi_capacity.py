"""Bounded, data-only READ CAPACITY(16) evidence; never a format or I/O grant.

Parse the established sg3_utils C-locale human forms, retaining raw native
output separately in the command journal. The native length is not Linux's
exposed logical data length or proof of protection-information verification.
"""
import dataclasses
import re
from pathlib import Path
from typing import Optional

from . import runtime_errors


@dataclasses.dataclass(frozen=True)
class Capacity16:
    last_lba: int
    blocks: int
    logical_bytes: int
    physical_bytes: int
    data_bytes: int
    protection_enabled: bool
    protection_code: int
    protection_type: Optional[int]
    protection_interval_exponent: Optional[int]
    lowest_aligned_lba: int
    provisioning_enabled: Optional[bool] = None
    provisioning_reads_zero: Optional[bool] = None


class CapacityConflict(runtime_errors.CheckError):
    """Recognized contradictory native evidence, not a missing optional parser."""


def parse(result):
    """One complete successful long/read-only response with exact arithmetic."""
    argv = result.argv
    if (len(argv) != 4 or Path(argv[0]).name != "sg_readcap" or
            set(argv[1:3]) != {"--long", "--readonly"} or result.returncode != 0 or
            result.timed_out or result.interrupted or result.truncated or result.skipped or
            result.actor_state != "terminated" or result.stderr.strip()):
        raise runtime_errors.CheckError("READ CAPACITY(16) response is not a complete settled read-only result")
    if len(result.stdout) > 16384 or any(ord(c) > 127 or ord(c) < 32 and c not in "\n\r\t" for c in result.stdout):
        raise runtime_errors.CheckError("READ CAPACITY(16) report exceeds the supported text contract")
    lines = [line.strip() for line in result.stdout.splitlines() if line.strip()]
    allowed_headers = {"Read Capacity results:", "Read Capacity (16) results:"}
    if result.provenance is not None and result.provenance.simulated:
        allowed_headers.add("Read Capacity results [SYNTHETIC]:")
    if not lines or lines[0] not in allowed_headers or sum(line in allowed_headers for line in lines) != 1:
        raise runtime_errors.CheckError("READ CAPACITY(16) header missing or ambiguous")

    def one(pattern, prefixes, *, optional=False):
        observed = [line for line in lines[1:] if line.startswith(prefixes)]
        if len(observed) > 1:
            raise CapacityConflict("READ CAPACITY(16) duplicate native field")
        if not observed:
            if optional:
                return None
            raise runtime_errors.CheckError("READ CAPACITY(16) required field missing")
        match = re.fullmatch(pattern, observed[0])
        if not match:
            raise runtime_errors.CheckError("READ CAPACITY(16) field uses an unsupported text form")
        return match

    length = int(one(r"Logical block (?:length|size)=([0-9]{1,10}) bytes", ("Logical block length", "Logical block size"))[1])
    lba = one(r"Last (?:LBA|logical block address)=([0-9]{1,20}) \(0x([0-9a-fA-F]{1,16})\), Number of logical blocks=([0-9]{1,20})", ("Last LBA", "Last logical block address"))
    last, hexadecimal, blocks = int(lba[1]), int(lba[2], 16), int(lba[3])
    if (last != hexadecimal or last >= 2 ** 64 - 1 or blocks != last + 1 or
            not 0 < length < 2 ** 32 or blocks > (2 ** 63 - 1) // length):
        raise CapacityConflict("READ CAPACITY(16) count/length/byte arithmetic is contradictory or outside backend bounds")
    protection = one(r"Protection: prot_en=([01]), p_type=([0-7])(?:, p_i_exponent=([0-9]{1,2}))?(?: \[type ([0-9]) protection\])?", ("Protection:",))
    enabled, code = protection[1] == "1", int(protection[2])
    pi_exponent = int(protection[3]) if protection[3] is not None else None
    kind = code + 1 if enabled else 0
    if ((pi_exponent is not None and pi_exponent > 15) or
            (protection[4] is not None and (not enabled or int(protection[4]) != kind))):
        raise CapacityConflict("READ CAPACITY(16) protection fields contradict one another")
    if enabled and kind > 3:
        kind = None  # Reserved/unknown type is never treated as no protection.
    physical = one(r"Logical blocks per physical block(?: exponent)?=([0-9]{1,2})(?: \(log base 2\) \[actual=([0-9]{1,10})\]| \[so physical block length=([0-9]{1,15}) bytes\])?", ("Logical blocks per physical block",))
    exponent = int(physical[1])
    if exponent > 15:
        raise CapacityConflict("READ CAPACITY(16) physical-block exponent is out of range")
    physical_length = length * (2 ** exponent)
    if ((physical[2] is not None and int(physical[2]) != 2 ** exponent) or
            (physical[3] is not None and int(physical[3]) != physical_length)):
        raise CapacityConflict("READ CAPACITY(16) physical-block fields disagree")
    alignment = int(one(r"Lowest aligned (?:LBA|logical block address)=([0-9]{1,5})", ("Lowest aligned ",))[1])
    if alignment >= (1 << 14):
        raise CapacityConflict("READ CAPACITY(16) aligned LBA exceeds its encoded range")
    size = one(r"Device size: ([0-9]{1,20}) bytes(?:, .*)?", ("Device size:",), optional=True)
    if size is not None and int(size[1]) != blocks * length:
        raise CapacityConflict("READ CAPACITY(16) printed byte total contradicts exact arithmetic")
    provisioning = one(r"Logical block provisioning: lbpme=([01]), lbprz=([01])", ("Logical block provisioning:",), optional=True)
    return Capacity16(last, blocks, length, physical_length, blocks * length, enabled, code, kind, pi_exponent,
                      alignment, provisioning[1] == "1" if provisioning is not None else None,
                      provisioning[2] == "1" if provisioning is not None else None)


def compare(device, observation):
    """Compare known sources only; never change geometry, format or protection."""
    conflicts, notes = [], []
    host = device.block_geometry
    if host and host.get("size") == 0:
        notes.append("Linux exposes 0 B although native capacity is reported; no ordinary data range is established.")
    for key, value in (("size", observation.data_bytes), ("logical", observation.logical_bytes),
                       ("physical", observation.physical_bytes)):
        exposed = host.get(key)
        if type(exposed) is int and exposed > 0 and exposed != value:
            conflicts.append("READ CAPACITY(16) %s differs from Linux block geometry (%s vs %s)" %
                             (key, value, exposed))
    for key, value in (("size", observation.data_bytes), ("logical", observation.logical_bytes)):
        original = device.native_capacity.get(key)
        if type(original) is int and original > 0 and original != value:
            conflicts.append("READ CAPACITY(16) %s differs from SMART native geometry (%s vs %s)" %
                             (key, value, original))
    smart_type = device.protection.get("type")
    if observation.protection_enabled and observation.protection_type is None:
        conflicts.append("READ CAPACITY(16) reports an unresolved protection type")
    elif type(smart_type) is int and smart_type != observation.protection_type:
        conflicts.append("READ CAPACITY(16) protection type differs from SMART")
    if observation.protection_enabled:
        notes.append("Protection metadata is separate; this report does not verify end-to-end PI.")
    return {"capacity": dataclasses.asdict(observation), "conflicts": conflicts, "notes": notes}
