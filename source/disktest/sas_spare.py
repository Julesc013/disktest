"""One read-only SAS SSD telemetry profile. Never infer spares from endurance.

OCP Datacenter SAS/SATA Device Specification 1.5 (2025-06-27), TEL-15,
TEL-17/19, TELRI, STATF, STATI-COM-6/7, DITELF, SAST-2/4, SAST-VPD and SASTC-3.
SPC-5 rev 19 table 215. Read only the current header and Data Area 1.
TEL-5 permits caching. A new timestamp identifies another read, not a
guarantee that the underlying pool counters were just refreshed.
https://www.opencompute.org/documents/datacenter-sas-sata-device-specification-1-5-2025-06-27-pdf
"""
from dataclasses import dataclass
from hashlib import sha256
from time import monotonic_ns

from . import sas_wire


_VPD_ID = (0xC0EF832A9413474EB335E8C562404AB5).to_bytes(16,"little")
_DATA_ID = (0xF5DAF2C03433422EB616D11C79F6F9E3).to_bytes(16,"little")


def supported(frame):
    pages = sas_wire._inquiry_vpd(frame,0)
    if tuple(sorted(set(pages))) != tuple(pages) or not {0,0x80,0x83,0xb1,0xdf}.issubset(pages):
        raise ValueError("no unambiguous SAS SSD spare telemetry page")


def _selector(vpd):
    # DFh is vendor-specific. Never select a buffer from its page code alone.
    data = sas_wire._vpd(vpd,0xdf)
    if (len(data) != 60 or data[44:] != _VPD_ID or any(data[2:44])
            or data[0] != 0x10 or not 0x11 <= data[1] <= 0xef):
        raise ValueError("unsupported SAS SSD telemetry selector")


@dataclass(frozen=True)
class Pool:
    clock: int
    stamp: int
    used: int
    remaining: int
    company: bytes
    error: bytes

    @property
    def percentage(self):
        # Conservative share of the two independently reported block counts.
        return 100*self.remaining//(self.used + self.remaining)

    def follows(self, previous):
        return (self.company == previous.company and self.error == previous.error
                and self.clock == previous.clock and self.stamp > previous.stamp
                and self.used >= previous.used and self.remaining <= previous.remaining
                and self.used + self.remaining == previous.used + previous.remaining)


def decode(body, revision):
    if type(body) is not bytes or len(body) != 65*512:
        raise ValueError("incomplete SAS SSD telemetry")
    # SPC gives cumulative lengths in 512-byte units *excluding* its
    # header. Require a 32 KiB Area 1 and a separate Area 2. The optional
    # fourth extent may be absent. No data beyond A is requested.
    company = body[5:8]
    a,b,c,d = (int.from_bytes(body[start:end],"big") for start,end in
               ((8,10),(10,12),(12,14),(14,18)))
    if (any(body[:5]) or company in (bytes(3),b"\xff"*3)
            or a != 64 or not a < b <= c or (d and d < c)
            or any(body[18:382]) or body[382:384] != b"\x01\x00"
            or body[458] & 0xf0 or any(body[459:480])):
        raise ValueError("invalid SAS SSD internal status directory")
    # A retained reason may predate the order. A new or disappearing
    # valid error ID breaks continuity but cannot itself condemn media.
    error = body[384:448] if body[458] & 4 else b""
    # Offset zero for OCP is the start of Data Set A, after the SPC header.
    data = memoryview(body)[512:]
    stamp = int.from_bytes(data[8:14],"little")
    clock = int.from_bytes(data[14:16],"little")
    if (data[:8] != bytes.fromhex("0100010000000000") or not stamp or clock not in (0x19,0x1a)
            or data[16:32] != _DATA_ID or data[34:42] != b"    "+revision.encode("ascii")
            or any(data[42:110]) or any(data[174:512])):
        raise ValueError("unexpected SAS SSD telemetry header")
    index = 4*int.from_bytes(data[110:118],"little")
    end = index + 4*int.from_bytes(data[118:126],"little")
    if index < 512 or end <= index or end > len(data):
        raise ValueError("spare statistics outside returned area")
    fifo = 4*int.from_bytes(data[142:150],"little")
    length = 4*int.from_bytes(data[150:158],"little")
    if length and (fifo < 512 or fifo+length > len(data) or fifo < end and fifo+length > index):
        raise ValueError("invalid SAS SSD event extent")
    counts = {}
    while index < end:
        if end-index < 8:
            raise ValueError("partial SAS SSD statistic")
        code = int.from_bytes(data[index:index+2],"little")
        size = 4*int.from_bytes(data[index+6:index+8],"little")
        if not size or size > end-index-8:
            raise ValueError("invalid SAS SSD statistic extent")
        if code in (0x2005,0x2006):
            if (code in counts or size != 8 or data[index+2:index+6] != b"\x01\x00\x12\x00"):
                raise ValueError("ambiguous SAS SSD spare statistic")
            counts[code] = int.from_bytes(data[index+8:index+16],"little")
        index += 8+size
    if len(counts) != 2 or not any(counts.values()):
        raise ValueError("unmeasured SAS SSD spare pool")
    return Pool(clock,stamp,counts[0x2005],counts[0x2006],company,error)


def replay(raw, digest, percentage, revision):
    if type(raw) is not str or len(raw) != 2*(64+65*512):
        raise ValueError("missing SAS SSD spare evidence")
    body = bytes.fromhex(raw)
    _selector(body[:64])
    pool = decode(body[64:],revision)
    if sha256(body).hexdigest() != digest or type(percentage) is not int or percentage != pool.percentage:
        raise ValueError("inconsistent SAS SSD spare share")
    return pool


def measure(owner, session, ticket, drive, previous):
    from .sas_capture import SpareEvent
    def read(name):
        reply = sas_wire.observe(owner,name,timeout_ms=sas_wire.COMMAND_TIMEOUT_MS)
        if not reply.clean:
            raise ValueError("incomplete SAS SSD spare observation")
        return reply.payload
    supported(read("inquiry-pages"))
    page = read("ocp-selector")
    _selector(page)
    current = read("ocp-current")
    pool = decode(current,owner.station.profile.revision)
    if previous is not None and not pool.follows(previous):
        raise PermissionError("stale or inconsistent SAS SSD spare observation")
    raw = page+current
    event = SpareEvent(session,ticket,drive.target.identity,drive.target.instance,drive.namespace,
                       monotonic_ns(),pool.percentage,sha256(raw).hexdigest(),raw.hex())
    return pool,event
