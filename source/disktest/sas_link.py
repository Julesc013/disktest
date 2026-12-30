"""Current SAS port and REQUEST SENSE observations, independent of page 10h.

See smartmontools scsiprint.cpp, show_sas_port_param and scsiPrintSelfTest.
Seagate 100293068J tables 334–335 and T10/08-199r0 table 14 (binary list).
This describes the peer at observation time. It is not a persistent reservation.
"""
from typing import NamedTuple

from .sas_sense import decode_sense

SAS = 6
SSP = 8
END_DEVICE = 1
# Low nibble of the negotiated logical link rate, in Gbit/s.
NEGOTIATED = {8: "1.5", 9: "3", 10: "6", 11: "12", 12: "22.5"}
VACANT_RATES = (0, 1)  # Unknown or disabled, with all peer fields clear.
PHY_BASE = 48
EVENT_BYTES = 12


def require_ports(transport, peer, ports, unit):
    """Match a direct link against the target designators on page 83h."""
    target, initiator, _ = peer
    # SAT bridges may omit the target designator. A direct SATA link
    # cannot explain two different targets. SAS may list other ports.
    if (target == initiator or initiator in ports
            or (transport == "SATA" and ports not in ((), (target,)))
            or (transport == "SAS" and (target not in ports or unit in (target,initiator)))
            or transport not in ("SAS", "SATA")):
        raise PermissionError("target port conflicts with the direct link")


def quiet(data):
    """Require a current empty response. Unknown descriptors may signal work."""
    sense = decode_sense(data)
    if (sense.status != "ok" or sense.timing != "current" or sense.key != 0
            or sense.progress_numerator is not None or sense.fixed_flags or sense.information is not None):
        return False
    if data[0] == 0x72:
        return len(data)==8 and not any(data[1:])
    # Fixed sense ends its standard fields at byte 17. Vendor bytes after
    # that point and the FRU identifier do not indicate a running command.
    return (data[0]==0x70 and (len(data)==14 or len(data)>=18)
            and not any(data[1:7]+data[8:12]+data[15:18])
            and (sense.asc,sense.ascq) in ((0,0),(0x5e,1)))


def progressing(data):
    """Accept a current in-progress signal only as busy, never as idle."""
    sense = decode_sense(data)
    return (sense.status == "ok" and sense.timing == "current"
            and not sense.other_command_signal and not sense.fixed_flags
            and sense.information is None
            and (sense.self_test_active is True or
                 ((sense.key,sense.asc,sense.ascq) == (0,0,0) and sense.progress_numerator is not None)))


def _address(raw):
    if raw[0] >> 4 != 5:
        raise ValueError("expected a SAS port address")
    return "naa."+raw.hex()


class _Port(NamedTuple):
    number: int
    address: str
    phy: int
    generation: int
    # Bytes 4 through 24 include reasons, rates, protocols and both addresses.
    # Keep counters and event totals out of the attachment comparison.
    link: bytes

    @property
    def rate(self):
        return self.link[1] & 15

    @property
    def disputed(self):
        return not self.link[0] >> 4 and self.rate in NEGOTIATED


def _decode(data):
    """Decode the single-phy-per-port disk profile. Inspect every parameter."""
    if (type(data) is not bytes or len(data) < 4 or data[0] & 0x7f != 0x18 or data[1]
            or int.from_bytes(data[2:4], "big") != len(data)-4):
        raise ValueError("invalid protocol-specific port page")
    seen, addresses, phys, ports = set(), set(), set(), []
    active = None
    rest = data[4:]
    while rest:
        if (len(rest) < 8 or rest[2] & 0x83 != 3 or rest[4] != SAS
                or rest[5] or rest[7] != 1):
            raise ValueError("need a complete single-phy SAS port")
        number = int.from_bytes(rest[:2], "big")
        end = 4+rest[3]
        if not number or number in seen or end > len(rest):
            raise ValueError("ambiguous or truncated SAS port")
        seen.add(number)
        generation = rest[6]
        phy, rest = rest[8:end], rest[end:]
        if (len(phy) < PHY_BASE or (phy[3]+4 if phy[3] else PHY_BASE) != len(phy)
                or phy[0] or phy[2] or phy[4] & 0x80 or (phy[6] | phy[7]) & 0xf1
                or any(phy[25:32]) or any(phy[48:50])):
            raise ValueError("inconsistent SAS phy descriptor")
        if len(phy) != PHY_BASE:
            if (len(phy) < 52 or phy[50] not in (0, EVENT_BYTES)
                    or (phy[51] and not phy[50]) or 52+EVENT_BYTES*phy[51] != len(phy)):
                raise ValueError("inconsistent SAS event descriptor size or count")
        local = _address(phy[8:16])
        if local in addresses or phy[1] in phys:
            raise ValueError("repeated target port or phy")
        phys.add(phy[1])
        addresses.add(local)
        # Seagate 100293068J section 5.3.27. A changed generation is
        # contradictory even when the same HBA has returned. Zero denotes
        # unknown, and an unchanged byte alone cannot prove isolation.
        ports.append(_Port(number,local,phy[1],generation,phy[4:25]))
        kind, rate = (phy[4] >> 4) & 7, phy[5] & 15
        if not kind and not any(phy[6:8]+phy[16:25]):
            if rate in VACANT_RATES or rate in NEGOTIATED:
                # Parse the entire page before considering corroboration.
                continue
        if (kind != END_DEVICE or rate not in NEGOTIATED
                or not phy[6] & SSP or phy[7] & SSP):
            raise ValueError("SAS port %d has an unconfirmed peer or link state" % number)
        remote = _address(phy[16:24])
        if active:
            raise ValueError("Multiple active SAS ports")
        active = local, remote, phy[24]
    if active is None or active[1] in addresses:
        raise ValueError("missing or contradictory host port")
    return active, tuple(sorted(ports))


def link_errors(data):
    """Four big-endian counters from a validated single target PHY (SPC page 18h)."""
    _, ports = _decode(data)
    if len(ports) == 1:
        # Four page bytes, eight parameter bytes, then PHY bytes 32..47.
        return tuple(int.from_bytes(data[i:i+4], "big") for i in range(44,60,4))


class LinkSample(NamedTuple):
    scope: str
    ticket: int
    count: int
    host: tuple
    target: tuple
    opening: tuple = ()

    @property
    def endpoints(self):
        return self.host, self.target


def correlated(samples, change, *, ata):
    """Only one observed link error in the same interval, then quiet on both ends."""
    if len(samples) != 3 or any(sample is None for sample in samples):
        return False
    first, changed, check = samples
    if (not first.scope == changed.scope == check.scope or
            not first.ticket < changed.ticket < check.ticket or
            (first.count,changed.count) != change or changed.count != check.count or
            changed.count != first.count+1 or changed.opening != changed.endpoints):
        return False

    def single(before, after, final):
        return (before is not None and after is not None and after == final
                and tuple(b-a for a,b in zip(before,after)) in ((1,0,0,0),(0,1,0,0)))

    # With SAT the device statistic itself is the interface CRC count.
    # A SAS non-medium count is broader and also needs target-port evidence.
    return single(first.host, changed.host, check.host) and (
        ata or single(first.target, changed.target, check.target))


def _conflict(port):
    return "SAS port %d reports no device but a %s Gbit/s link" % (port.number,NEGOTIATED[port.rate])


def survey(data):
    """A log alone can never clear an asserted rate on a vacant port."""
    active,ports = _decode(data)
    for port in ports:
        if port.disputed:
            raise ValueError(_conflict(port))
    return active,tuple(p[:4] for p in ports)


def peer(data):
    return survey(data)[0]


class Connection(NamedTuple):
    ports: tuple
    physical: bytes


def _physical(data, ports):
    """MODE SENSE(10) DBD, current page 19h/01h, original two-phy profile.

    Seagate 100293068J tables 412–415. A disabled phy is affirmative
    evidence. Unknown rate, incomplete peer fields and a zero generation
    cannot resolve a dispute. Multiplexed rates are outside this profile.
    """
    if (type(data) is not bytes or len(data)!=112 or data[:3]!=b"\x00\x6e\x00"
            or data[3] & ~0x10 or any(data[4:8]) or data[8] & 0x7f != 0x59
            or data[9:14]!=b"\x01\x00\x64\x00\x06" or not data[14] or data[15]!=2):
        raise ValueError("incomplete SAS phy control and discover page")
    ordered = sorted(ports,key=lambda p:p.phy)
    for index,port in enumerate(ordered):
        start = 16+index*PHY_BASE
        phy = data[start:start+PHY_BASE]
        if (port.generation!=data[14] or port.phy!=index or phy[1]!=index
                or phy[0] or any(phy[2:4]) or any(phy[25:32]) or any(phy[34:42])
                or any(phy[44:]) or phy[4]!=port.link[0] & 0xf0
                or phy[6:25]!=port.link[2:] or phy[5] >> 4 != port.link[1] >> 4):
            raise ValueError("SAS phy identity, protocols or generation disagree")
        rate = phy[5] & 15
        if rate != (port.rate if phy[4] else 1):
            raise ValueError("SAS physical link has no matching active or disabled state")
        # Nibbles in bytes 32 and 33 of each SAS-3 descriptor. Programmed
        # limits can change since negotiation. Only the immutable hardware
        # limits constrain a previously negotiated active link.
        low,high = phy[32] & 15,phy[33] & 15
        minimum,maximum = phy[32] >> 4,phy[33] >> 4
        if (not 8 <= low <= high <= 11
                or not low <= (minimum or low) <= (maximum or high) <= high
                or (phy[4] and not low <= rate <= high)):
            raise ValueError("inconsistent SAS physical link limits")
    return data[8:]


def confirm(data, expected, previous, read, *, unit):
    """Resolve only a transient discrepancy on first acquisition, before layout.

    A fresh mode page and a closing log must independently show the
    unused phy disabled. Retain the extra checks through final review.
    The read callback always uses the same held descriptor.
    """
    active,ports = _decode(data)
    if unit == active[1] or any(p.address==unit for p in ports):
        raise ValueError("SAS port conflicts with logical unit identity")
    if active != expected:
        raise ValueError("Live SAS peer disagrees with host attachment")
    disputed = next((p for p in ports if p.disputed),None)
    if disputed:
        if (previous is not None or len(ports)!=2 or disputed.rate!=8
                or not ports[0].generation or ports[0].generation!=ports[1].generation):
            raise ValueError(_conflict(disputed))
    elif previous is not None and previous.ports!=ports:
        raise ValueError("SAS port map or generation changed")
    elif previous is None or not previous.physical:
        return Connection(ports,b"")

    mode = read("phy-control")
    if not mode.clean:
        raise ValueError(_conflict(disputed) if disputed else "lost physical SAS port observation")
    physical = _physical(mode.payload,ports)
    if previous is not None and previous.physical!=physical:
        raise ValueError("SAS phy control page changed")
    closing = read("ports")
    if not closing.clean:
        raise ValueError("incomplete closing SAS port log")
    last,confirmed = _decode(closing.payload)
    if last!=active or len(confirmed)!=len(ports):
        raise ValueError("SAS port count or initiator changed")
    for before,after in zip(ports,confirmed):
        if before.disputed:
            if (after.rate!=1 or before[:4]!=after[:4] or before.link[:1]!=after.link[:1]
                    or before.link[1] >> 4 != after.link[1] >> 4 or before.link[2:]!=after.link[2:]):
                raise ValueError("closing SAS log did not confirm the disabled phy")
        elif before!=after:
            raise ValueError("SAS port changed during physical cross-check")
    return Connection(confirmed,physical)
