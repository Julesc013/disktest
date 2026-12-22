"""A disposable file with synthetic firmware. Only test processes may install this fixture."""
from contextlib import contextmanager
import ctypes
from dataclasses import replace
import json
import os

from .defaults import RULES
from .host_fixture import PAGES, rig, ImageHost
from .sas_trial import _counter
from .. import sas_wire
from ..sas_wire import COMMANDS, Reply


def entry(outcome, *, code=2, hours=40, address=None, sense=(0, 0, 0)):
    number = 0xffffffffffffffff if address is None else address
    return (bytes([(code << 5) | outcome, 0]) + hours.to_bytes(2, "big")
            + number.to_bytes(8, "big") + bytes(sense) + bytes(1))


def page(*entries):
    rows = [bytes([0, i, 3, 16]) + item for i, item in enumerate(entries, 1)]
    return b"\x10\x00\x01\x90" + b"".join(rows) + bytes((20-len(rows))*20)


def reply(name, body):
    cmd, length = COMMANDS[name]
    return Reply(cmd, body, b"", 0,0,0,0,0,0, length-len(body), 0, 5, length)


def fixture():
    names = ("inquiry", "serial", "identity", "characteristics", "capacity",
             "non-medium", "write-errors", "read-errors", "verify-errors")
    errors = (bytes.fromhex("06000005000000010a"), _counter(2, 0), _counter(3, 0), _counter(5, 0))
    return {name: reply(name, body) for name, body in zip(names, PAGES+errors)}


class External:
    """Separate synthetic exclusion supplied by a test station."""
    live = True

    def observe_activity(self, scope, sequence, drive, ordinal):
        from ..sas_order import ActivityEvent
        return ActivityEvent(scope, sequence, drive.target.identity, drive.target.instance,
                             drive.namespace, ordinal, self.live, "d"*64)

    def check(self, drive):
        if not self.live or drive.namespace != "lun-3":
            raise PermissionError("no station custody")
        return True


@contextmanager
def trial(*, unit=512, physical=None, blocks=128, window=None, firmware=None, polls=None, records=None, select=None,
          ssd=False, external=None, wrong_rotation=False, request_bytes=None, allow_sample_pass=False,
          pi=0, io_pi=0, model=None, revision="E007", vendor="HPE"):
    from .. import sas_order
    access = ImageHost()
    with rig(logical=unit, physical=physical, blocks=blocks, ssd=ssd, access=access, pi=pi,
             io_pi=io_pi, model=model, revision=revision, vendor=vendor) as (scan, picker, profile, root, node, image, peer):
        if firmware is not None:
            if ssd:
                profile = replace(profile, workloads=profile.workloads+("write", "verify"))
            profile = replace(profile, diagnostics=("short-self-test","extended-self-test"),
                              workloads=profile.workloads+("smart",))
        if records is None:
            records = root/"records"
        snapshot = scan((profile,), records=records)
        row = picker.select(snapshot, select(snapshot) if select else 1)
        pages = fixture()
        inquiry = bytearray(PAGES[0])
        inquiry[8:36] = ("%-8s%-16s%-4s" % (vendor,profile.model,revision)).encode("ascii")
        if pi:
            inquiry[5] |= 1
        pages["inquiry"] = reply("inquiry", bytes(inquiry))
        if ssd:
            if not wrong_rotation:
                pages["characteristics"] = reply("characteristics", bytes.fromhex("00b1003c0001")+bytes(58))
            pages["endurance"] = reply("endurance", _counter(17, 50, 1, 3))
        exponent = (profile.physical // unit).bit_length() - 1
        capacity = (blocks-1).to_bytes(8, "big") + unit.to_bytes(4, "big")
        pages["capacity"] = reply("capacity", capacity + bytes([2*pi-1 if pi else 0, exponent]) + bytes(18))
        commands = {v.command:k for k,v in pages.items()}
        issued = []
        def submit(fd, header):
            if not os.path.samestat(os.fstat(fd),image.stat()):
                raise AssertionError("wrong descriptor")
            raw = ctypes.string_at(header.cmdp,header.cmd_len)
            if firmware is not None and (raw[:1] == b"\x1d" or raw == sas_wire.COMMANDS["diagnostics"][0]):
                return firmware.submit(raw,header)
            key = commands[raw]
            issued.append(key)
            body = pages[key].payload
            ctypes.memmove(header.dxferp,body,len(body))
            header.resid = header.dxfer_len-len(body)
            return 0
        if external is None:
            external = External() if firmware is None else firmware
        rules = json.loads(RULES)
        rules["revision"] = profile.policy
        if allow_sample_pass:
            rules["profiles"][profile.media]["allow_sample_pass"] = True
        if request_bytes is not None:
            rules["profiles"][profile.media]["request_bytes"] = request_bytes
        rules["profiles"]["hdd"]["write_limit_blocks"] = 2
        if firmware is not None:
            rules["profiles"][profile.media]["allow_firmware_long_step"] = True
            if ssd:
                # Independent synthetic limits for a one-pass extended order.
                # No retry writes. Neither the real registry nor the narrow
                # read-only principal profile inherits this fixture.
                rules["schema"] = 2
                del rules["retry_write_blocks"], rules["stability_seconds"]
                for media, settings in rules["profiles"].items():
                    del settings["write_limit_blocks"]
                    settings.pop("full_write_blocks", None)
                    settings.update(sample_bytes=2*unit, retry_bytes=0,
                                    principal_write_bytes=blocks*unit, stability_seconds=2)
        route = sas_order.Station(profile,json.dumps(rules), window or unit*64, 2 << 20, external)
        if firmware is not None:
            route = replace(route,diagnostic_polls=8 if polls is None else polls)
        transport = sas_order.ImageTransport(image, access.opened_disk, access.backing_device, submit)
        def acquire():
            return sas_order.acquire(row,root/"leases",records,sysfs=root,proc=root/"proc",
                                     station=route, transport=transport)
        with acquire() as order:
            yield order, image, records, external, pages, issued, acquire


class Station(External):
    def __init__(self, issue=None):
        self.issue = issue
        self.commands = []
        self.history = []
        self.running = self.s = None
        self.polls = 0
        self.events = []

    def read_session(self):
        return self.s

    def observe_activity(self, scope, sequence, drive, ordinal):
        from ..sas_order import ActivityEvent
        self.events.append((sequence,ordinal))
        if self.issue == "missing":
            return None
        return ActivityEvent(scope,sequence,drive.target.identity,drive.target.instance,
                             drive.namespace,ordinal+int(self.issue=="foreign"),
                             not self.running and self.issue != "busy","c"*64)

    def submit(self, raw, header):
        if raw[:1] == b"\x1d":
            s = self.read_session()
            if (s.worker_sequence != s.active.sequence or not s.approved or not s.journal_intent
                    or s._diagnostic is None or self.running or header.dxfer_direction != -1
                    or header.dxfer_len or header.dxferp or raw.hex() not in ("1d2000000000","1d4000000000")):
                raise AssertionError("unclaimed, simultaneous or unsupported diagnostic")
            s.check_pending_intent(s.active)
            self.commands.append(raw.hex())
            self.running = raw[1] >> 5
            self.polls = 0
            if self.issue == "timeout":
                raise TimeoutError("submission outcome unavailable")
            if self.issue == "status":
                header.status = 2
            return 0
        data = page(*self.history)
        if self.running:
            self.polls += 1
            if self.issue == "lost":
                raise OSError("detached")
            if self.polls == 1:
                data = page(entry(15,code=self.running,hours=0),*self.history)
            elif self.issue == "short" and self.polls == 2:
                data = data[:-1]
            else:
                self.history.insert(0,entry(0,code=self.running))
                self.running = None
                data = page(*self.history)
        elif self.issue == "active":
            data = page(entry(15,hours=0))
        ctypes.memmove(header.dxferp,data,len(data))
        header.resid = header.dxfer_len-len(data)
        return 0


class SolidStation(External):
    def observe_spare(self, session, ticket, drive):
        from hashlib import sha256
        from time import monotonic_ns
        from ..sas_capture import SpareEvent
        evidence = sha256(("fictional-spare-91/%s/%d" % (session, ticket)).encode()).hexdigest()
        return SpareEvent(session, ticket, drive.target.identity, drive.target.instance,
                          drive.namespace, monotonic_ns(), 91, evidence)


class SolidDiagnostic(Station, SolidStation):
    """Simulated self-test ownership plus independent SSD spare observations."""


@contextmanager
def scripted_order(records, select, drive_case):
    """Only descriptive, packaged fixture inputs. No path or callable from data."""
    ssd = drive_case["media"] == "ssd"
    diagnostics = drive_case["diagnostics"]
    station = SolidDiagnostic() if ssd and diagnostics else SolidStation() if ssd else Station()
    firmware = station if diagnostics else None
    with trial(unit=drive_case["unit"], physical=drive_case["physical"], blocks=drive_case["blocks"],
               model=drive_case.get("model"), revision=drive_case.get("revision","E007"),
               vendor=drive_case.get("vendor","HPE"), pi=drive_case["pi"], io_pi=drive_case["io_pi"],
               firmware=firmware, external=station, ssd=ssd, records=records,
               select=select, allow_sample_pass=True) as acquired:
        order = acquired[0]
        if firmware is not None:
            station.read_session = lambda: order.session
        yield order
