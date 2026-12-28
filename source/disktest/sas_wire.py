"""Fixed SAS observations and owned background self-tests on one held Linux disk.

References: Linux scsi/sg.h, sg_io_hdr_t, SG_IO and SG_DXFER_FROM_DEV.
Seagate SCSI Commands Reference 100293068J, INQUIRY, LOG SENSE and READ
CAPACITY (16). T10 02-396r2, association and protocol of SAS designators.
https://www.seagate.com/files/staticfiles/support/docs/manual/Interface%20manuals/100293068j.pdf
https://www.t10.org/ftp/t10/document.02/02-396r2.pdf
"""
from dataclasses import dataclass
import ctypes as C
import errno
import os
import platform
import sys
from types import MappingProxyType
from typing import Tuple

from . import sat
from .geometry import valid_extent, aligned_pair
from .linux_owner import _Inspection
from .inflight import call
from .topology import physical_key
from .sas_logs import STATISTICS_PAGE


COMMAND_TIMEOUT_MS = 15_000
MAX_COMMAND_TIMEOUT_MS = 60_000
LOG_PAGE_BYTES = 4096
SENSE_BYTES = 96
# INQUIRY bytes 3–4 are the allocation length. Keep small replies on the
# established single-byte request and enlarge only the observed page 83h.
SHORT_INQUIRY = (1 << 8) - 1
MAX_INQUIRY = (1 << 16) - 1
VPD_HEADER = 4


def _commands():
    # MODE SENSE(10), DBD, current values of SAS phy control and discover.
    catalog = {"phy-control":(bytes.fromhex("5a 08 19 01 00 00 00 10 00 00"), LOG_PAGE_BYTES),
               "inquiry-pages":(bytes.fromhex("12 01 00 00 ff 00"), 255),
               "ocp-selector":(bytes.fromhex("12 01 df 00 40 00"), 64),
               # Current internal status only. No snapshot replacement, nexus or clear command.
               "ocp-current":(bytes.fromhex("3c 1c 10 00 00 00 00 82 00 00"), 65*512),
               "self-test-control":(bytes.fromhex("5a 08 0a 00 00 00 00 00 14 00"), 20),
               "diagnostic-support":(bytes.fromhex("a3 0c 01 1d 00 00 00 00 00 0a 00 00"), 10),
               "request-sense":(bytes.fromhex("03 00 00 00 fc 00"), 252),
               "inquiry":(bytes.fromhex("12 00 00 00 ff 00"), 255),
               "capacity":(bytes.fromhex("9e 10")+bytes(8)+(32).to_bytes(4,"big")+bytes(2), 32)}
    for name, page in (("serial",0x80), ("identity",0x83), ("characteristics",0xb1)):
        catalog[name] = bytes((0x12, 1, page, 0, SHORT_INQUIRY, 0)), SHORT_INQUIRY
    for name, page in (("supported",0), ("non-medium",6), ("write-errors",2), ("read-errors",3),
                       ("verify-errors",5), ("diagnostics",16), ("endurance",17), ("ports",24),
                       ("statistics",STATISTICS_PAGE)):
        # PC=01b selects current cumulative values. No parameter save or reset.
        catalog[name] = bytes((0x4d, 0, 0x40 | page, 0, 0, 0, 0)) + LOG_PAGE_BYTES.to_bytes(2,"big") + bytes(1), LOG_PAGE_BYTES
    return MappingProxyType(catalog)


COMMANDS = _commands()


def command_for(name, drive):
    if name != "identity":
        return COMMANDS[name]
    return identity_command(drive.identification_bytes)


def identity_command(size):
    """Use the same declared page-83 transfer in observations and trace replay."""
    command, allocation = COMMANDS["identity"]
    if type(size) is not int or not 0 <= size <= MAX_INQUIRY:
        raise ValueError("invalid observed identification length")
    if size <= allocation:
        return command, allocation
    return command[:3]+size.to_bytes(2, "big")+command[5:], size


class _Header(C.Structure):
    _fields_ = [("interface_id",C.c_int), ("dxfer_direction",C.c_int),
                ("cmd_len",C.c_ubyte), ("mx_sb_len",C.c_ubyte), ("iovec_count",C.c_ushort),
                ("dxfer_len",C.c_uint), ("dxferp",C.c_void_p), ("cmdp",C.c_void_p), ("sbp",C.c_void_p),
                ("timeout",C.c_uint), ("flags",C.c_uint), ("pack_id",C.c_int), ("usr_ptr",C.c_void_p),
                ("status",C.c_ubyte), ("masked_status",C.c_ubyte), ("msg_status",C.c_ubyte),
                ("sb_len_wr",C.c_ubyte), ("host_status",C.c_ushort), ("driver_status",C.c_ushort),
                ("resid",C.c_int), ("duration",C.c_uint), ("info",C.c_uint)]


@dataclass(frozen=True)
class Reply:
    command: bytes
    payload: bytes
    sense: bytes
    status: int
    masked_status: int
    msg_status: int
    host_status: int
    driver_status: int
    info: int
    resid: int
    sb_len_wr: int
    duration_ms: int
    requested: int

    @property
    def transfer_accounted(self):
        """The transport reports no error and accounts for every requested byte."""
        return (not any((self.status, self.masked_status, self.msg_status, self.host_status,
                         self.driver_status, self.info, self.sb_len_wr, self.sense))
                and 0 <= self.resid <= self.requested and self.requested-self.resid == len(self.payload))

    @property
    def clean(self):
        return self.transfer_accounted and self.resid < self.requested


def _submit(fd, header):
    # Do not automatically reissue an interrupted ioctl.
    submit = C.CDLL(None, use_errno=True).ioctl
    submit.argtypes = (C.c_int, C.c_ulong, C.POINTER(_Header))
    submit.restype = C.c_int
    return submit(fd, 0x2285, C.byref(header))


def _dispatch(owner, header, *, before=None):
    submit = _submit if owner.host_access is None else owner.host_access.submit
    return call(_checked, submit, owner.disk_fd, header, before=before,
                proc=owner._proc, observation=before is None)


class CommandIOError(OSError):
    """A returned command error, distinct from a failed owner check."""


class CommandTimeout(TimeoutError):
    """The issued operation timed out, independently of the observer polling it."""


def _checked(submit, fd, header):
    # ctypes errno belongs to the thread that actually issued the ioctl.
    try:
        code = submit(fd, header)
        if code != 0:
            error = C.get_errno()
            raise OSError(error, os.strerror(error))
        return code
    except OSError as exc:
        if exc.errno == errno.ETIMEDOUT:
            raise CommandTimeout(exc.errno, exc.strerror) from exc
        if exc.errno not in (errno.EIO, errno.EAGAIN, errno.EINTR, errno.EBUSY):
            raise
        raise CommandIOError(exc.errno, exc.strerror) from exc


def observe(owner, name, *, timeout_ms):
    """One data-in request. Short transfers retain the actual body length."""
    return _observe(owner,name,timeout_ms,False)


def _observe(owner, name, timeout_ms, batch):
    if (type(name) is not str or name not in COMMANDS and name not in sat.COMMANDS
            or type(timeout_ms) is not int or not 1 <= timeout_ms <= MAX_COMMAND_TIMEOUT_MS):
        raise ValueError("unsupported inspection or timeout")
    from .sas_order import _Owned
    if (type(owner) not in (_Inspection, _Owned) or sys.platform != "linux"
            or platform.machine() not in ("x86_64", "aarch64") or C.sizeof(_Header) != 88):
        raise PermissionError("requires the inspection owner and a supported Linux SG_IO layout")
    if type(owner) is _Owned and owner.row.drive.transport == "SATA":
        if not owner.command_pins or owner.host_access is not None or name not in sat.COMMANDS:
            raise PermissionError("need a held SAT observation")
        command, size = sat.COMMANDS[name]
    else:
        if name in ("inquiry-pages","ocp-selector","ocp-current") and (
                type(owner) is not _Owned or owner.row.drive.target.media != "ssd"
                or not owner.command_pins or owner.host_access is not None):
            raise PermissionError("need an isolated SAS SSD for telemetry")
        if name not in COMMANDS:
            raise PermissionError("SAT command requires a confirmed SATA link")
        command, size = command_for(name, owner.row.drive)
    raw = C.create_string_buffer(command, len(command))
    sense, payload = C.create_string_buffer(SENSE_BYTES), C.create_string_buffer(size)
    direction, pointer = (-3, C.addressof(payload)) if size else (-1, None)
    header = _Header(interface_id=ord("S"), dxfer_direction=direction, cmd_len=len(command),
                     mx_sb_len=len(sense), dxfer_len=size, timeout=timeout_ms,
                     cmdp=C.addressof(raw), dxferp=pointer, sbp=C.addressof(sense))
    if batch:
        owner.check_descriptor()
    else:
        owner.check()
    try:
        _dispatch(owner, header)
        if (raw.raw != command or header.cmd_len != len(command) or header.dxfer_len != size
                or header.dxfer_direction != direction or header.mx_sb_len != len(sense)
                or header.cmdp != C.addressof(raw) or header.dxferp != pointer
                or header.sbp != C.addressof(sense)):
            raise ValueError("inconsistent SG_IO completion")
        body = payload.raw[:size-header.resid] if 0 <= header.resid <= size else b""
        return Reply(command, body, sense.raw[:header.sb_len_wr], header.status, header.masked_status,
                     header.msg_status, header.host_status, header.driver_status, header.info,
                     header.resid, header.sb_len_wr, header.duration, size)
    finally:
        if batch or (name == "diagnostics" and type(owner) is _Owned and owner.binding.reading()):
            # This poll is immediately followed by the independent idle
            # observation and a full dispatch gate before the byte read.
            owner.check_descriptor()
        else:
            owner.check()


@dataclass(frozen=True)
class Identity:
    vendor: str
    model: str
    revision: str
    serial: str
    unit_id: str
    ports: Tuple[str, ...]
    rotation: int
    blocks: int
    logical: int
    protection: int


# SBC READ CAPACITY(16), byte 12. Values encode PROT_EN and P_TYPE.
# https://github.com/torvalds/linux/blob/master/drivers/scsi/sd.c
PROTECTION_CODES = {0: 0, 1: 1, 3: 2, 5: 3}
INQUIRY_PROTECT = 0x01


def _ascii(raw):
    if any(n < 32 or n > 126 for n in raw) or not raw.strip():
        raise ValueError("missing or unsafe identity field")
    return raw.decode("ascii").strip()


def _vpd(raw, page):
    if (type(raw) is not bytes or not VPD_HEADER < len(raw) <= MAX_INQUIRY or raw[:2] != bytes((0,page))
            or int.from_bytes(raw[2:4],"big") != len(raw)-4):
        raise ValueError("invalid direct-access VPD frame")
    return raw[4:]


def _inquiry_vpd(raw, page):
    """Frame a live INQUIRY response without editing the recorded transfer.

    Some controllers report a full short allocation even for a smaller
    page. Only that exact envelope permits zero padding. Cached sysfs
    frames and extended page 83 transfers always have exact lengths.
    """
    if type(raw) is bytes and len(raw) == SHORT_INQUIRY:
        end = VPD_HEADER + int.from_bytes(raw[2:4],"big")
        if end < len(raw) and not any(raw[end:]):
            raw = raw[:end]
    return _vpd(raw,page)


def _designators(raw, *, require_port=True):
    units, ports = [], []
    raw = memoryview(raw)
    while raw:
        if len(raw) < 4 or not 0 < raw[3] <= len(raw)-4 or raw[2] or raw[1] & 0x40:
            raise ValueError("invalid device identification descriptor")
        code, attr = raw[:2]
        data, raw = raw[4:4+raw[3]], raw[4+raw[3]:]
        if attr & 15 != 3:  # other designators never supply NAA identity
            continue
        if code & 15 != 1 or (data[0] >> 4, len(data)) not in ((5,8),(6,16)):
            raise ValueError("ambiguous NAA encoding")
        value = "naa."+data.hex()
        if attr == 3 and code == 1:
            units.append(value)
        elif attr == 0x93 and code == 0x61:
            ports.append(value)
        elif attr & 0x30 != 0x20:
            raise ValueError("unrecognised NAA association or transport")
    if len(units) != 1 or (require_port and not ports) or len(set(ports)) != len(ports) or units[0] in ports:
        raise ValueError("need one logical unit and distinct SAS target ports")
    return units[0], tuple(sorted(ports))


def identify(drive, replies):
    """Cross-check the live SAS identity against an independently observed data path."""
    if type(replies) is not tuple or len(replies) != 5:
        raise ValueError("incomplete identity response set")
    inquiry, serial, device, characteristics, capacity = replies
    if (type(inquiry) is not bytes or not 36 <= len(inquiry) <= 255 or inquiry[0]
            or inquiry[1] & 0x80 or inquiry[3] & 15 != 2 or inquiry[4]+5 != len(inquiry)):
        raise ValueError("invalid standard inquiry for a fixed direct-access disk")
    if drive.identification_bytes and len(device) != drive.identification_bytes:
        raise ValueError("device identification length changed after discovery")
    unit, ports = _designators(_inquiry_vpd(device, 0x83))
    info = _inquiry_vpd(characteristics, 0xb1)
    if len(info) != 60:
        raise ValueError("invalid block characteristics length")
    rotation = int.from_bytes(info[:2],"big")
    if rotation != 1 and not 0x401 <= rotation <= 0xfffe:
        raise ValueError("unknown or reserved rotation rate")
    # READ CAPACITY(16), Seagate 100293068J tables 124–125.
    # Low nibble of byte 13 is the exponent of logical blocks per physical.
    # Do not silently flatten nonzero protection intervals or other
    # capacity bases. Provisioning bits in byte 14 are independent.
    if (type(capacity) is not bytes or len(capacity) != 32 or capacity[12] not in PROTECTION_CODES
            or (capacity[12] and not inquiry[5] & INQUIRY_PROTECT) or capacity[13] & 0xf0
            or (capacity[14] & 0x3f) or capacity[15]):
        raise ValueError("unconfirmed native capacity, alignment or protection")
    blocks = int.from_bytes(capacity[:8], "big")+1
    logical = int.from_bytes(capacity[8:12], "big")
    if not valid_extent(blocks, logical):
        raise ValueError("unsupported logical size or extent")
    physical = logical << (capacity[13] & 0x0f)
    observed = drive.target.physical
    if (not aligned_pair(logical, physical) or
            physical != (logical if observed is None else observed)):
        raise ValueError("physical geometry differs from the selected queue")
    identity = Identity(_ascii(inquiry[8:16]), _ascii(inquiry[16:32]), _ascii(inquiry[32:36]),
                        _ascii(_inquiry_vpd(serial, 0x80)), unit, ports, rotation, blocks, logical, PROTECTION_CODES[capacity[12]])
    disk = drive.target
    if (drive.transport != "SAS" or type(disk.pi) is not int or type(disk.io_pi) is not int
            or disk.pi != identity.protection or disk.io_pi != identity.protection
            or physical_key(disk.identity) != unit or disk.brand != identity.vendor
            or drive.model != identity.model or drive.serial != identity.serial
            or disk.media != ("ssd" if rotation == 1 else "hdd")
            or disk.logical != logical or disk.blocks != blocks):
        raise PermissionError("SAS attachment differs from the reviewed drive")
    return identity


class Withdrawn(PermissionError):
    """The owner cancelled before SEND DIAGNOSTIC reached the drive."""


def start_diagnostic(owner, run, *, ordinal=None):
    """Issue at most one background test. Seagate 100293068J §3.46, tables 187–188."""
    from .controls import Actor
    from .procedure import EXTENDED_SELF_TEST, SHORT_SELF_TEST
    from .sas_order import _Owned
    from .sas_activity import DiagnosticRun
    if type(owner) is not _Owned or type(run) is not DiagnosticRun:
        raise PermissionError("requires an owned diagnostic")
    s, t = run.session, run.ticket
    method = t.action.method
    s._check_ticket(t)
    if (s._diagnostic is not run or s.binding is not owner.binding or run.submitted
            or s.worker_sequence != t.sequence or method not in owner.station.profile.diagnostics
            or method not in (SHORT_SELF_TEST,EXTENDED_SELF_TEST) or s.journal_intent is None):
        raise PermissionError("no new diagnostic claim")
    command = bytes((0x1d,0x20 if method == SHORT_SELF_TEST else 0x40,0,0,0,0))
    raw = C.create_string_buffer(command,len(command))
    sense = C.create_string_buffer(SENSE_BYTES)
    header = _Header(interface_id=ord("S"),dxfer_direction=-1,cmd_len=len(command),
                     mx_sb_len=len(sense),timeout=COMMAND_TIMEOUT_MS,cmdp=C.addressof(raw),sbp=C.addressof(sense))
    def admit():
        s.check_pending_intent(t)
        if type(ordinal) is not int or ordinal < 2:
            raise PermissionError("missing final activity sequence")
        owner.confirm_diagnostics()
        owner.require_idle(s,t,ordinal,before_io=True)
        owner.check_dispatch()
        if not s.approved or s.lost or s.journal_failed:
            raise PermissionError("diagnostic authority lost")
        if s.actor is Actor.DRAINING or s.submission_cancelled(t):
            raise Withdrawn("diagnostic start withdrawn")
        s.confirm_checkpoint(t)
        s.check_pending_intent(t)
        owner.check_dispatch(effect=True)
        if not s.approved or s.lost or s.journal_failed:
            raise PermissionError("diagnostic owner unavailable")
        # The final link observation can deliver End or Skip. The command
        # is still unissued, and any contrary station evidence came first.
        if s.actor is Actor.DRAINING:
            raise Withdrawn("diagnostic start withdrawn")
        if s.actor is not Actor.RUNNING:
            raise PermissionError("diagnostic owner unavailable")
        run.submitted = True
    try:
        _dispatch(owner, header, before=admit)
        if (raw.raw != command or header.cmd_len != len(command) or header.dxfer_direction != -1
                or header.dxfer_len or header.dxferp or header.mx_sb_len != len(sense)
                or header.cmdp != C.addressof(raw) or header.sbp != C.addressof(sense)):
            raise ValueError("inconsistent diagnostic completion")
        reply = Reply(command,b"",sense.raw[:header.sb_len_wr],header.status,header.masked_status,
                      header.msg_status,header.host_status,header.driver_status,header.info,
                      header.resid,header.sb_len_wr,header.duration,0)
    finally:
        owner.check()
    run.accepted = not any((reply.status,reply.masked_status,reply.msg_status,reply.host_status,
                            reply.driver_status,reply.info,reply.resid,reply.sb_len_wr,reply.sense))
    return reply
