"""Current SAS port and REQUEST SENSE observations, independent of page 10h.

See smartmontools scsiprint.cpp, show_sas_port_param and scsiPrintSelfTest.
Seagate 100293068J tables 334–335 and T10/08-199r0 table 14 (binary list).
This describes the peer at observation time. It is not a persistent reservation.
"""
from .sas_sense import decode_sense

SAS = 6
SSP = 8
END_DEVICE = 1
# Low nibble of the negotiated logical link rate, in Gbit/s.
NEGOTIATED = {8: "1.5", 9: "3", 10: "6", 11: "12", 12: "22.5"}
VACANT_RATES = (0, 1)  # Unknown or disabled, with all peer fields clear.
PHY_BASE = 48
EVENT_BYTES = 12


def require_ports(transport, peer, ports):
    """Match a direct link against the target designators on page 83h."""
    target, initiator, _ = peer
    # SAT bridges may omit the target designator. A direct SATA link
    # cannot explain two different targets. SAS may list other ports.
    if (target == initiator or initiator in ports
            or (transport == "SATA" and ports not in ((), (target,)))
            or (transport == "SAS" and target not in ports)
            or transport not in ("SAS", "SATA")):
        raise PermissionError("target port conflicts with the direct link")


def quiet(data):
    """Require a current empty response. Unknown descriptors may signal work."""
    sense = decode_sense(data)
    if (sense.status != "ok" or sense.timing != "current"
            or (sense.key, sense.asc, sense.ascq) != (0, 0, 0)):
        return False
    return (not any(data[1:7]) and not any(data[8:])
            and ((data[0] == 0x70 and len(data) in (14, 18))
                 or (data[0] == 0x72 and len(data) == 8)))


def _address(raw):
    if raw[0] >> 4 != 5:
        raise ValueError("expected a SAS port address")
    return "naa."+raw.hex()


def survey(data):
    """Decode the single-phy-per-port disk profile. Inspect every parameter."""
    if (type(data) is not bytes or len(data) < 4 or data[0] & 0x7f != 0x18 or data[1]
            or int.from_bytes(data[2:4], "big") != len(data)-4):
        raise ValueError("invalid protocol-specific port page")
    seen, addresses, ports = set(), set(), []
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
        if local in addresses:
            raise ValueError("repeated target port")
        addresses.add(local)
        # Seagate 100293068J section 5.3.27. A changed generation is
        # contradictory even when the same HBA has returned. Zero denotes
        # unknown, and an unchanged byte alone cannot prove isolation.
        ports.append((number, local, phy[1], generation))
        kind, rate = (phy[4] >> 4) & 7, phy[5] & 15
        if not kind and not any(phy[6:8]+phy[16:25]):
            if rate in VACANT_RATES:
                continue
            if rate in NEGOTIATED:
                # Do not infer a peer or allow writes from a rate alone.
                raise ValueError("SAS port %d reports no device but a %s Gbit/s link" %
                                 (number, NEGOTIATED[rate]))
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


def peer(data):
    return survey(data)[0]
