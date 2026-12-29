"""SAS and SAT order integration for disposable images and dedicated stations.

A site exclusion owner must cover the host, controller and other initiators
throughout the order. A selected row, an inspection or a settings file cannot
supply that authority. Host tests substitute private files. Guest tests use virtual disks.
"""
from contextlib import contextmanager, nullcontext
from dataclasses import asdict, dataclass, replace
import errno
import re
import fcntl
import os
import stat
from pathlib import Path
from secrets import token_hex
from time import monotonic_ns

from . import direct_io, linux_owner, linux_view, sas_link, sas_wire, sat_capture
from .inventory import SYSFS
from .site import HOST_SURFACES
from .assessment import Capture
from .binding import DirectOwner
from .controls import Actor, DispatchWithdrawn
from .discovery import Profile, candidate
from .disposable import BindingChanged, image_lease
from .evidence import check_storage, new_journal, observer
from .health_provider import disk_health
from .intake import Intake
from .linux_owner import _Custody, _hold
from .linux_station import LinuxLease
from .model import LayoutObservation, LayoutState, Report
from .policy import _read, allowances
from .geometry import MAX_OFFSET, MAX_REQUEST_BYTES
from .procedure import HEALTH, FIRMWARE, EXTENDED_SELF_TEST, SHORT_SELF_TEST
from .sas_activity import DiagnosticRun, idle_history, results
from .sas_capture import MissingTelemetry, health_read, DiagnosticLoss, HealthStream, SpareEvent, capture, confirm_identity, encode_reply
from .sas_logs import STATISTICS_PAGE, VERIFY_PAGE, non_medium_count, received_blocks, supported_pages
from .sas_record import batch, native_reservation, new_record


PROC = Path('/proc')


@dataclass(frozen=True)
class Station:
    profile: Profile
    rules: str
    checkpoint: int
    evidence_bytes: int
    exclusion: object
    diagnostic_polls: int = 0

    def check(self, drive):
        p = self.profile
        p.validate()
        if p.transport != drive.transport or (p.transport == "SATA" and
                (type(self.exclusion) is not LinuxLease or self.exclusion.expected is None)):
            raise PermissionError("transport requires an observed and held endpoint")
        rules, _ = _read(self.rules)
        limits = rules["profiles"][p.media]
        _, _, principal, _ = allowances(rules, p.media, p.logical)
        if p.media == "ssd" and (p.diagnostics or set(p.workloads) - {"read", "auto"}):
            if rules["schema"] != 2:
                raise PermissionError("expanded SSD work needs explicit class byte allowances")
        if (set(p.workloads) & {"write", "verify"} or ("auto" in p.workloads and p.media == "hdd")):
            if principal is not None and principal < p.blocks:
                raise PermissionError("principal write is not funded for this drive")
        if ("smart" in p.workloads and (EXTENDED_SELF_TEST not in p.diagnostics
                                       or not limits.get("allow_firmware_long_step", False))):
            raise PermissionError("unapproved principal firmware diagnostic")
        # Historically the ticket also bounded the allocation. A wider
        # settlement must be in the approved data and preserve that bound.
        declared = limits.get("checkpoint_bytes")
        if (type(self.checkpoint) is not int or not 0 < self.checkpoint <= MAX_OFFSET
                or self.checkpoint % p.logical
                or (declared is not None and self.checkpoint != declared)
                or (self.checkpoint > MAX_REQUEST_BYTES and (declared is None or any(
                    limits.get(key,0) > MAX_REQUEST_BYTES for key in ("request_bytes","zero_request_bytes"))))):
            raise PermissionError("unreviewed checkpoint or oversized direct request")
        if (rules["revision"] != p.policy
                or (rules["schema"] == 1 and "write_limit_blocks" not in limits)
                or not callable(getattr(self.exclusion, "observe_activity", None))
                or (p.media == "ssd" and not callable(getattr(self.exclusion, "observe_spare", None)))
                or type(self.evidence_bytes) is not int
                or not 1 <= self.evidence_bytes <= MAX_OFFSET
                or type(self.diagnostic_polls) is not int or self.diagnostic_polls < 0
                or bool(p.diagnostics) != bool(self.diagnostic_polls)):
            raise PermissionError("need complete and exact station limits")
        if self.exclusion.check(drive) is not True:
            raise PermissionError("station exclusion is unconfirmed")


@dataclass(frozen=True)
class PathEvent:
    scope: str
    ticket: int
    identity: str
    instance: int
    namespace: str
    before: int
    after: int
    reason: str
    evidence: str
    samples: tuple = ()

    def matches(self, session, ticket, drive):
        before, after = session.counter_change
        return (all(type(v) is int for v in (self.ticket,self.instance,self.before,self.after))
                and self.scope == session.evidence_scope and self.ticket == ticket.sequence
                and self.identity == drive.target.identity and self.instance == drive.target.instance
                and self.namespace == drive.namespace and self.reason == "host-link-recovered"
                and after == before+1 and (self.before,self.after) == (before,after)
                and type(self.evidence) is str and bool(re.fullmatch("[0-9a-f]{64}",self.evidence)))


@dataclass(frozen=True)
class ActivityEvent:
    scope: str
    ticket: int
    identity: str
    instance: int
    namespace: str
    ordinal: int
    idle: bool
    evidence: str
    samples: tuple = ()

    def matches(self, session, ticket, drive, ordinal):
        return self.bound_to(session.evidence_scope, ticket.sequence, drive, ordinal)

    def bound_to(self, scope, sequence, drive, ordinal):
        return (all(type(v) is int for v in (self.ticket,self.instance,self.ordinal))
                and self.scope == scope and self.ticket == sequence
                and self.identity == drive.target.identity and self.instance == drive.target.instance
                and self.namespace == drive.namespace and self.ordinal == ordinal and type(self.idle) is bool
                and type(self.evidence) is str and bool(re.fullmatch("[0-9a-f]{64}",self.evidence)))


@dataclass(frozen=True)
class ImageTransport:
    """Per-order file and observations. Cannot be used to select a block device."""
    image: Path
    opened_disk: object
    backing_device: object
    submit: object

    def open(self, drive):
        initial = self.image.lstat()
        if not stat.S_ISREG(initial.st_mode) or initial.st_nlink != 1:
            raise PermissionError("need a private regular file")
        fd = os.open(self.image, os.O_RDWR | os.O_DIRECT | os.O_NOFOLLOW | os.O_NONBLOCK)
        try:
            current = os.fstat(fd)
            if (not os.path.samestat(initial, current) or current.st_nlink != 1
                    or current.st_size != drive.target.blocks * drive.target.logical):
                raise PermissionError("image changed before acquisition")
        except BaseException:
            os.close(fd)
            raise
        return fd


def _match(row, sysfs, station):
    drive = row.drive
    node = (sysfs/"dev"/"block"/("%d:%d" % drive.device)).resolve(strict=True)
    fresh, profile, ports = candidate(sysfs, node, drive.device, (station.profile,))
    if (drive != fresh or not drive.target.matches(fresh.target)
            or row.paths != (drive.path,)):
        raise PermissionError("selection changed or the profile cannot handle this layout")
    station.check(drive)
    return ports


class _Owned(_Custody, DirectOwner):
    observation_only = False
    access = os.O_RDWR
    journal = recorder = approved_input = None

    def __init__(self, station, ports, transport, *args):
        super().__init__(*args)
        self.station, self.ports = station, ports
        self.selected = self.row.drive
        self.discovered = station
        self.diagnostic_offer = None
        self.host_access = transport
        self.quiet_log = None
        self.checked_link = None
        self.received = self.received_floor = None
        self.submitted_bytes = 0
        self.inspection_ordinal = 0
        self.destinations = None
        if type(station.exclusion) is LinuxLease:
            self.command_pins = station.exclusion.bind(self)
        self._image_version = self._file_version()

    def _probe_diagnostics(self):
        from .sas_capture import diagnostic_support
        replies = []
        def read(name):
            answer = sas_wire._observe(self,name,sas_wire.COMMAND_TIMEOUT_MS,True)
            replies.append(answer)
            return answer
        try:
            return diagnostic_support(self.selected,read)
        finally:
            trace = observer.get()
            if trace is not None:
                trace.commands.observe(replies)
                trace.event("diagnostic-support", replies=tuple(map(encode_reply,replies)))

    def isolate(self):
        """Arm the lease and check it before the first read-only command."""
        lease = self.station.exclusion
        lease.isolate(self)
        if (not lease.dedicated or self.selected.transport != "SAS"
                or self.selected.target.media != "hdd"):
            return
        try:
            offer = self._probe_diagnostics()
        except OSError as exc:
            # Only positive non-support at discovery removes the option.
            # A failed recheck of an offered operation always stops dispatch.
            if exc.errno not in (errno.EOPNOTSUPP, errno.ENOTTY):
                raise
            offer = None
        if offer is None:
            self.check()
            return
        profile = self.station.profile
        rules, _ = _read(self.station.rules)
        modes = profile.workloads
        if rules["profiles"]["hdd"].get("allow_firmware_long_step",False):
            modes += ("smart",)
        profile = replace(profile,workloads=modes,diagnostics=(SHORT_SELF_TEST,EXTENDED_SELF_TEST))
        # Reserve initial native space. The writer grows its reservation
        # as needed and preserves room for withdrawal on storage loss.
        self.station = replace(self.station,profile=profile,diagnostic_polls=8)
        target = replace(self.selected.target,short_self_test_supported=True,extended_self_test_supported=True)
        self.row = replace(self.row,drive=replace(self.selected,target=target))
        self.binding.opened = replace(self.binding.opened,target=target)
        self.diagnostic_offer = offer
        self.check()

    def confirm_diagnostics(self):
        if self.diagnostic_offer is not None and self._probe_diagnostics() != self.diagnostic_offer:
            self.revoke()
            raise PermissionError("live diagnostic support changed before submission")

    def _file_version(self):
        # A regular image supplies a second witness independent of the
        # simulated counters. Block node times say nothing about the medium.
        info = os.fstat(self.disk_fd)
        if stat.S_ISREG(info.st_mode):
            return info.st_size, info.st_mtime_ns, info.st_ctime_ns
        return None

    def inspect_idle(self, scope):
        # Never reuse an ordinal after a decline or failed observation.
        # Ticket zero is reserved for inspection, never a worker's proof.
        self.inspection_ordinal += 1
        self.observe_idle(scope, 0, self.inspection_ordinal)
        self.check()

    def require_idle(self, session, ticket, ordinal, *, history=None, before_io=False):
        """Require a fresh external observation and any qualified device log."""
        session._check_ticket(ticket)
        event = self.observe_idle(session.evidence_scope, ticket.sequence, ordinal, history=history,
                                  before_io=before_io)
        session._check_ticket(ticket)
        return event

    def observe_idle(self, scope, sequence, ordinal, *, history=None, before_io=False):
        observe = getattr(self.station.exclusion, "observe_activity", None)
        if not callable(observe):
            raise PermissionError("no independent activity observer")
        sampled = (self.command_pins or self.station.profile.diagnostics) and history is None
        station = commands = event = None
        if sampled and self.command_pins:
            history,event,station,commands = self.station.exclusion.sample(
                scope, sequence, self.selected, ordinal, history=True, before_io=before_io)
        elif sampled:
            history = sas_wire.observe(self, "diagnostics", timeout_ms=sas_wire.COMMAND_TIMEOUT_MS)
            commands = (history,)
        # A returned history is already evidence. A later observation or
        # diagnostic callback can fail before returning its own result.
        adverse = False
        if history is not None:
            log = results(history.payload) if history.clean else None
            adverse = (log is None or bool(log and log[0].result == 15)
                       or (self.quiet_log is not None and history.payload != self.quiet_log))
            if adverse:
                self.revoke()
        if not (sampled and self.command_pins):
            event = observe(scope, sequence, self.selected, ordinal)
        try:
            if adverse:
                raise PermissionError("active, missing or changed diagnostic history")
            if (type(event) is not ActivityEvent or not event.bound_to(scope, sequence, self.row.drive, ordinal)
                    or (self.command_pins and not event.idle)):
                self.revoke()
                raise PermissionError("firmware activity is unresolved")
            if not event.idle:
                # A separately held provider can report a temporary busy
                # observer. It grants nothing until a new check succeeds.
                raise PermissionError("independent activity observer is busy")
            if history is not None:
                self.quiet_log = history.payload
        finally:
            trace = observer.get()
            if trace is not None and type(event) is ActivityEvent and type(event.ordinal) is int:
                if commands is not None:
                    trace.commands.observe(commands)
                trace.activity(asdict(event), encode_reply(history) if history is not None else None, station=station)
        # A Linux lease already checked identity inside its ordered command
        # group. A file station has no such group, but the same live replies
        # are mandatory before it can dispatch data or start a diagnostic.
        if before_io and not self.command_pins:
            self.recheck_device(before_io=True)
        self.check_descriptor()
        return event

    @property
    def host(self):
        return linux_view if self.host_access is None else self.host_access

    def _view(self):
        # During an accepted command only collection is allowed. Every
        # observation checks custody and the live file stamp, then reads back
        # its own append. Settlement and every new effect verify the prefix.
        if self.host_access is None:
            linux_owner.require_host(self._proc)
        session = self.binding._session if self.recorder else None
        run = session._diagnostic if session is not None else None
        observing = (run is not None and run.accepted and not run.finished
                     and session.active is run.ticket)
        # During a claimed read the record is immutable. Check its name,
        # descriptor, size, reservation and stamp at every submission. Hash
        # the entire prefix again as soon as a receipt is offered for credit.
        if self.recorder and not observing and not self.binding.reading():
            try:
                self._verify()
                self.recorder.verify()
            except (OSError, ValueError):
                self.revoke()
                raise
        # A full native reread can take considerably longer than the final
        # descriptor check. Observe topology and use after that reread.
        snapshot = super()._view()
        if self.destinations:
            for fd, original in self.destinations:
                if linux_view.output_backing(snapshot, fd, self.host.backing_device) != original:
                    self.revoke()
                    raise PermissionError("output backing changed after review")
        # Repeated descriptor checks bracket the same observation. Sample
        # cumulative sectors once after a complete view and at each effect.
        self._block_activity()
        return snapshot

    def _block_activity(self, length=0):
        if type(self.station.exclusion) is LinuxLease:
            try:
                self.station.exclusion.observe_changes(length)
            except (OSError, ValueError):
                self.revoke()
                raise

    def _inventory(self):
        # Repeat discovery against its original hardware-only projection.
        ports = _match(replace(self.row,drive=self.selected),self._sysfs,self.discovered)
        if ports != self.ports:
            raise PermissionError("reviewed route changed")
        return super()._inventory()

    def _verify(self):
        super()._verify()
        self.station.check(self.selected)
        if not fcntl.fcntl(self.disk_fd,fcntl.F_GETFL) & os.O_DIRECT:
            raise PermissionError("lost aligned access")
        if self._image_version is not None and self._file_version() != self._image_version:
            raise PermissionError("image changed outside the submitted write")
        if self.recorder:
            self.recorder.check()

    @contextmanager
    def write_window(self):
        """Protect the regular image between final admission and change accounting.

        A new file stamp alone would adopt simultaneous writes. A Linux write
        lease excludes independent opens during this window, even through hard
        links. This facility cannot protect a block device or another initiator.
        https://man7.org/linux/man-pages/man2/F_SETLEASE.2const.html
        """
        if self._image_version is None:
            yield
            return
        with image_lease(self._pin, self.revoke, settle=True) as check:
            self.image_leased = True
            self._check_window = check
            try:
                yield
            finally:
                self._check_window = None
                self.image_leased = False

    def confirm_write_window(self):
        """The last control poll can itself outlive the admission check."""
        if self._image_version is not None:
            if not self.image_leased:
                raise BindingChanged("image write outside its lease")
            self._check_window()
        if not self._active:
            raise BindingChanged("writer was revoked during admission")

    def observe_write(self, length):
        try:
            self._block_activity(length)
        except (OSError, ValueError) as exc:
            raise BindingChanged("block activity outside the submitted write") from exc
        self.submitted_bytes += length
        if length and self._image_version is not None:
            if not self.image_leased:
                self.revoke()
                raise BindingChanged("image write without its lease")
            self._image_version = self._file_version()

    def confirm_removed_child(self, child):
        """Accept exactly one predicted removal. Keep all original locks and denied numbers."""
        scope = self.row.scope
        if child not in scope.observed_children or self.binding.scope[0] != scope:
            raise BindingChanged("partition scope no longer matches the order")
        remaining = replace(scope, dependants=tuple(n for n in scope.dependants if n != child.device),
                            observed_children=tuple(c for c in scope.observed_children if c != child))
        previous = self.row, self.binding.scope
        self.row = replace(self.row, scope=remaining)
        self.binding.scope = remaining, self.binding.scope[1]
        try:
            self.check_dispatch()
        except BaseException:
            # Keep the last confirmed view for reporting, never for retry.
            self.row, self.binding.scope = previous
            self.revoke()
            raise

    def check_review(self):
        """An operator may have left the settled result open for hours."""
        session = self.binding._session
        # Reopen makes its own fresh external observation on both sides
        # of consent. A temporary busy external observer can recover on
        # an unfinished file order. Never export a complete result on it.
        if self.command_pins or session.decision().complete:
            try:
                self.inspect_idle(session.evidence_scope)
            except BindingChanged as exc:
                raise PermissionError("lost SAS route during review") from exc
        # Cached kernel VPD and a quiet link can outlive a change on the
        # same target. Check the held unit again at each review decision.
        prior = self.checked_link if session.decision().grade=="PASS" else None
        self.recheck_device(review=prior)
        self._check_target(before_io=False)
        if prior is not None:
            # The technician may have paused here for hours. Use the port
            # just confirmed by inspect_idle and refresh the host counters.
            mark = self.station.exclusion.link_sample(session.evidence_scope,session.sequence,prior.count)
            if prior.scope != mark.scope or prior.endpoints != mark.endpoints:
                raise PermissionError("link evidence changed during review")

    def _check_target(self, *, before_io):
        """A live peer and a cumulative block counter give independent evidence."""
        if self.row.drive.transport != "SAS":
            return
        replies = []

        def read(name):
            reply = sas_wire._observe(self, name, sas_wire.COMMAND_TIMEOUT_MS, before_io)
            replies.append(reply)
            return reply

        try:
            # Review already has an independent idle observation. During
            # dispatch the final control poll could have outlived that view.
            if before_io and self.command_pins:
                self.station.exclusion.confirm_idle_link(read)
            if self.received is not None:
                reply = read("statistics")
                if not reply.clean:
                    raise PermissionError("lost SAS write observation")
                self.check_received(received_blocks(reply.payload))
        except (OSError, ValueError):
            self.revoke()
            raise
        finally:
            if replies:
                session = self.binding._session
                batch(3, self.recorder.session, session.active if session else None,
                      tuple(replies), None, phase="recheck")

    def recheck_device(self, *, before_io=False, review=None):
        """Verify the live unit on the held descriptor, independent of cached VPD."""
        drive = self.row.drive
        replies = []

        def read(name):
            # In a dispatch batch each command checks the descriptor.
            # The complete inventory and journal gate follows the batch.
            reply = sas_wire._observe(self,name,sas_wire.COMMAND_TIMEOUT_MS,before_io)
            replies.append(reply)
            return reply

        sample = None
        matched = False
        try:
            if drive.transport == "SATA":
                sample = sat_capture.capture(drive,self.station.profile.revision,read,
                                             expected=self.initial.identity)
                if (sample.epoch, sample.counts, sample.condition) != (
                        self.latest.epoch,self.latest.counts,self.latest.condition):
                    raise PermissionError("ATA health, write count or attachment changed during review")
            else:
                confirm_identity(drive,self.initial.identity,read)
                if self.command_pins:
                    directory = read("supported")
                    pages = supported_pages(directory.payload) if directory.clean else ()
                    if (not directory.clean or (VERIFY_PAGE in pages) != self.verify_counter()
                            or (STATISTICS_PAGE in pages) != (self.received is not None)):
                        raise PermissionError("live counter support changed")
                    if review is not None:
                        counter = read("non-medium")
                        current = non_medium_count(counter.payload) if counter.clean else None
                        if (current is None or current.status!="value" or current.value!=review.count
                                or current!=self.binding._session.scsi_counters[0]):
                            raise PermissionError("non-medium evidence changed during review")
            matched = True
        finally:
            # Do not let a broken diagnostic callback hide a changed device.
            # A partial response set is still useful when investigating loss.
            if not matched:
                self.revoke()
            if replies:
                batch(3, self.recorder.session, None, tuple(replies), sample, phase="recheck")

    def observe_received(self, current):
        """Remember even an incomplete batch's lower bound without resetting the budget."""
        if self.received is None:
            if current is not None:
                raise PermissionError("SAS write observation changed since inspection")
            return
        unit = self.row.drive.target.logical
        if (current is None or not 0 <= (current-self.received)*unit <= self.submitted_bytes
                or self.received_floor is not None and current < self.received_floor):
            raise PermissionError("unexpected SAS write traffic or received-block reset")
        self.received_floor = current

    def check_received(self, current):
        self.observe_received(current)
        if current is not None:
            self.received, self.submitted_bytes = current, 0

    def check_descriptor(self):
        drive = self.row.drive
        t = drive.target
        try:
            self._verify()
            current = self.host.opened_disk(self.disk_fd,drive.path)
            if current != linux_view.Opened(drive.device,t.instance,t.blocks*t.logical,t.logical,False):
                raise PermissionError("changed opened drive")
        except (OSError, ValueError) as exc:
            self.revoke()
            raise BindingChanged("direct descriptor lost") from exc

    def check_reserved_scope(self, *, effect=False):
        """Scan storage first, then close the same file and directory around one host walk."""
        journal = self.journal
        session = self.binding._session if effect else None
        ticket = session.active if session else None
        handoff = session.checkpoint_handoff if session else None
        stamp = journal.require_reservation(self._records)
        try:
            # Check the current peer and any traffic from a departed
            # initiator after reservation, before the closing host walk.
            if effect:
                self._check_target(before_io=True)
            # Includes the cumulative activity sample after the closing inventory.
            self.check()
            # The target can stall after the first confirmation. Ask the
            # same independent process to read the slot again, without
            # advancing its prefix or invoking another operator poll.
            if effect:
                if (session is None or session is not self.binding._session
                        or session.checkpoint_handoff is not handoff):
                    raise PermissionError("independent checkpoint owner changed")
                if handoff is not None:
                    session.confirm_checkpoint(ticket)
        except (OSError, ValueError) as exc:
            self.revoke()
            raise BindingChanged("direct submission lost its approved scope") from exc
        if journal is not self.journal:
            self.revoke()
            raise BindingChanged("submission journal changed")
        journal.confirm_direct_reservation(stamp)
        self.check_descriptor()

    def check_dispatch(self, *, effect=False):
        """Recheck full custody after any potentially slow observation or intent read."""
        try:
            self.check_reserved_scope(effect=effect)
            self._block_activity()
        except (OSError, ValueError) as exc:
            self.revoke()
            raise BindingChanged("direct submission lost its approved scope") from exc

    def native_digest(self):
        # This digest advances only after the append and readback. Never
        # recompute a trusted value from the bytes supplied for projection.
        return self.recorder.digest.hexdigest()

    def ata_revision(self):
        if self.selected.transport == "SATA":
            return self.initial.identity.firmware

    def verify_counter(self):
        return self.initial.verify_counter

    def physical_evidence(self):
        # A Linux entry with substituted regular files is still a rehearsal.
        self.check_descriptor()
        return bool(self.command_pins and self.host_access is None
                    and stat.S_ISBLK(os.fstat(self.disk_fd).st_mode))

    def validate_revision(self, plan):
        if plan.rule_ids and plan.order.long_step == "auto":
            if not any(HOST_SURFACES.get(mode) == plan.surface for mode in self.station.profile.workloads):
                raise PermissionError("site default is outside this station's workloads")
        if (plan.source != self.station.rules or plan.order.long_step not in self.station.profile.workloads
                or plan.received_layout is not self.layout.state
                or plan.received_fingerprint != self.layout.fingerprint or plan.order.scratch or plan.order.discard):
            raise PermissionError("different station rules or unsupported revised work")

    def validate_session(self, session):
        p = self.station
        self.validate_revision(session.plan)
        if (self.approved_input is None or session.plan is not self.approved_input
                or session.plan.transfer
                or session.transfer_blocks*p.profile.logical != p.checkpoint
                or session.journal is not self.journal or session.session_id != self.recorder.session
                or session.inspection != self.initial.inspection()):
            raise PermissionError("unreviewed order, store, geometry or station policy")
        self.journal.require_reservation(self._records)


class _Order:
    session = prepared = None

    def __init__(self, owner):
        self.owner = owner
        self.drive = owner.row.drive
        self.recorder = owner.recorder
        self.link_window = ()
        with self._health_reader() as read:
            if self.drive.transport == "SATA":
                first = sat_capture.capture(self.drive,owner.station.profile.revision,read)
            else:
                first = capture(self.drive,read,observe_spare=self._spare(0),
                                discover=bool(owner.command_pins))
                self._identity(first)
        if self.drive.transport == "SATA":
            # Retain the original sysfs projection for every hardware check.
            # Expand only the policy model, once, before intake or approval.
            target = replace(self.drive.target,model=first.identity.model)
            self.drive = replace(self.drive,target=target)
            owner.row = replace(owner.row,drive=self.drive)
            owner.binding.opened = replace(owner.binding.opened,target=target)
            owner.initial = owner.latest = replace(first,drive=self.drive)
            owner.check()
        else:
            owner.initial = first
        self.reference = owner.initial
        self.initial = owner.initial.inspection()
        self.recorder.record(None, owner.initial.observations, owner.initial)
        if owner.command_pins:
            owner.received = owner.initial.received
            owner.inspect_idle(self.recorder.session)
        self.layout = owner.layout = direct_io.initial_layout(owner)
        if self.layout.state not in (LayoutState.BLANK, LayoutState.TEST_DATA, LayoutState.LABELLED):
            raise PermissionError("unknown or existing layout needs a separate ownership review")

    @property
    def native(self):
        return self.owner.host_access is None

    @property
    def workloads(self):
        from .policy import initial_workloads
        return initial_workloads(self.owner.station.profile.workloads, self.layout.state)

    def begin(self, ui):
        if self.session is None:
            self.owner.check()
            self.owner.inspect_idle(self.recorder.session)
            return self.start(ui, ui.preview)
        if ui is not self.prepared or ui.session is not self.session:
            raise PermissionError("different order during continuation")
        return self.session

    def prepare_records(self, ui):
        if ui is not self.prepared or ui.journal is not self.owner.journal:
            raise PermissionError("different order or journal")
        self.owner.check()
        self.owner.inspect_idle(self.recorder.session)
        return self.recorder.directory

    def pin_outputs(self, directories):
        """Pin before preview. Drafts can add destinations but never release earlier pins."""
        owner = self.owner
        before = owner.destinations or ()
        directories = tuple(directories)
        if (self.session is not None or owner.approved_input is not None
                or directories[:len(before)] != tuple(fd for fd, _ in before)
                or (owner.destinations is not None and len(directories) <= len(before))
                or (owner.destinations is None and self.prepared and self.prepared.preview_witness)):
            raise PermissionError("output destinations must extend the pre-approval set")
        # Use exactly the graph that passed both the target and lease checks.
        snapshot = owner.check()
        owner.destinations = before + tuple(
            (fd, linux_view.output_backing(snapshot, fd, owner.host.backing_device))
            for fd in directories[len(before):])

    def _spare(self, sequence):
        if self.drive.target.media != "ssd":
            return None

        def sample():
            observe = getattr(self.owner.station.exclusion, "observe_spare", None)
            if not callable(observe):
                raise PermissionError("missing station spare evidence")
            start = monotonic_ns()
            event = observe(self.recorder.session, sequence, self.drive)
            if type(event) is not SpareEvent:
                raise PermissionError("missing spare capacity observation")
            event.check(self.drive, self.recorder.session, sequence, start, monotonic_ns())
            return event
        return sample

    @contextmanager
    def _health_reader(self):
        """Group only read-only firmware pages on an isolated dedicated disk.

        The live device guard, pinned descriptors, attachment and writer
        watch are checked on both sides of every ioctl. Validate the entire
        host before the group and before accepting its result. No byte I/O,
        firmware start, journal credit or user input takes place inside.
        """
        owner = self.owner
        lease = owner.station.exclusion
        if not (type(lease) is LinuxLease and lease.dedicated and owner.command_pins):
            yield self._read
            return
        owner.check()
        def read(name):
            return sas_wire._observe(owner,name,sas_wire.COMMAND_TIMEOUT_MS,True)
        yield read
        owner.check()

    def _read(self,name):
        return sas_wire.observe(self.owner,name,timeout_ms=sas_wire.COMMAND_TIMEOUT_MS)

    def _identity(self,sample):
        if (sample.identity.revision != self.owner.station.profile.revision
                or sample.identity.ports != self.owner.ports):
            raise PermissionError("firmware or port changed since selection")

    def intake(self, *, long_step="auto", tail_sample=False, short_self_test=False):
        owner = self.owner
        if self.prepared is not None or long_step not in self.workloads:
            raise PermissionError("order already prepared or workload unavailable")
        ui = Intake(owner.station.rules,allow_writes=True,long_step=long_step,tail_sample=tail_sample,
                    short_self_test=short_self_test, journal=owner.journal,
                    session_id=self.recorder.session,binding=owner.binding,
                    transfer_blocks=owner.station.checkpoint//self.drive.target.logical)
        ui.answer(self.drive.target)
        ui.answer(self.initial,layout=LayoutObservation(self.drive.target,self.layout.state,self.layout.fingerprint))
        self.prepared = ui
        return ui

    def start(self, ui, preview):
        owner = self.owner
        if (self.session is not None or ui is not self.prepared or preview is not ui.preview
                or ui.prompt != "log-header-and-preview" or ui.binding is not owner.binding):
            raise PermissionError("must start the current prepared order once")
        owner.check()
        # VPD files may still be cached. Verify the command replies before
        # consuming approval, then acquire the normal fresh baseline ticket.
        owner.recheck_device()
        if self.drive.transport != "SATA" and owner.command_pins:
            owner.inspect_idle(self.recorder.session)
        if direct_io.initial_layout(owner) != self.layout:
            raise PermissionError("received layout changed during preview")
        owner.approved_input = preview
        try:
            ui.start(preview)
        finally:
            owner.approved_input = None
        s = self.session = ui.session
        if self.drive.transport == "SAS":
            from .diagnostic_checkpoint import bind
            bind(s, self.recorder)
        self.health = HealthStream(s,owner.initial,owner.address,"diskseq-%d"%self.drive.target.instance)
        return s

    def transfer(self,ticket,cancelled):
        return direct_io.transfer(self.owner,self.session,ticket,cancelled)

    def _path(self,ticket,now):
        s = self.session
        s.claim_worker(ticket)
        response = None
        sample = None
        attempts = []
        result = "unknown"
        read = health_read(self.reference,self._read,attempts,traffic=self.owner.observe_received,path=True)
        observe = getattr(self.owner.station.exclusion,"observe_path",None)
        if observe:
            try:
                response = observe(s.evidence_scope,ticket.sequence,self.drive,*s.counter_change)
            except (OSError, ValueError):
                pass
        lease = self.owner.station.exclusion
        native = type(lease) is LinuxLease and bool(self.owner.command_pins)
        if native or (type(response) is PathEvent and response.matches(s,ticket,self.drive)):
            try:
                ata = self.drive.transport == "SATA"
                if ata:
                    prior = self.owner.latest
                    sample = sat_capture.capture(self.drive,prior.identity.firmware,read,expected=prior.identity)
                    reading = sample.inspection()
                    valid = (sample.epoch == prior.epoch and sample.counts == prior.counts
                             and sample.condition == prior.condition and reading.advisory is None)
                else:
                    sample = capture(self.drive, read, observe_spare=self._spare(ticket.sequence),
                                     discover=bool(self.owner.command_pins))
                    reading, valid, vector = disk_health(s.scsi_counters, sample.pages, self.drive.target.media,
                                                         sample.spare_value())
                    valid = valid and sample.complete and s.scsi_counters == vector
                if sample.identity != self.owner.initial.identity:
                    raise PermissionError("different drive during path investigation")
                self.owner.check_received(sample.received)
                if native:
                    self.owner.require_idle(s,ticket,1)
                    mark = lease.link_sample(s.evidence_scope,ticket.sequence,reading.non_medium)
                    interval = self.link_window+(mark,)
                    matched = sas_link.correlated(interval,s.counter_change,ata=ata)
                    response = PathEvent(s.evidence_scope,ticket.sequence,self.drive.target.identity,
                        self.drive.target.instance,self.drive.namespace,*s.counter_change,
                        "host-link-recovered" if valid and matched else "unattributed",
                        sample.fingerprint,interval)
                # A controller event can explain a path count only. Use the
                # same adverse-reading rule as other interim health batches.
                reading = replace(reading, source=self.health.channel.domain, observation=sample.fingerprint)
                if valid:
                    s._observe_counters(reading)
                    s._early_wear(reading)
                    result = "ok" if response.matches(s,ticket,self.drive) else "unattributed"
                    if native and result == "ok":
                        self.owner.checked_link = mark
                        self.link_window = (mark,)
                else:
                    s._uncertain(reading)
                    s._retain("incomparable-path-evidence", sample.fingerprint)
                    result = "unattributed"
            except MissingTelemetry:
                result = "unknown" if self._still_held() else "lost"
            except (BindingChanged, OSError):
                result = "lost"
            except ValueError:
                s._retain("incomparable-path-evidence","invalid-counter")
                result = "unattributed"
        else:
            response = None
        report = Report(None if result=="lost" else s.plan.target,result,captured_for=ticket)
        self._settle_observation(ticket,now,attempts,sample,report,response,phase="path")

    def _settle_observation(self,ticket,now,attempts,sample,report,event,*,phase=None):
        """Close the claim even if the observation cannot be retained."""
        s = self.session
        try:
            self.recorder.record(ticket,attempts,sample,report,phase=phase,
                                 event=asdict(event) if event else None)
        except (OSError,ValueError):
            self.owner.revoke()
            s.settle(ticket,Report(None,"lost"),now)
            return
        s.settle(ticket,s.binding.witnessed(ticket,report),now)

    def _point(self,ticket,now):
        s = self.session
        sequence = max(ticket.sequence, s.last_observation.sequence+1 if s.last_observation else 1)
        return Capture(s.plan.target,s.evidence_scope,sequence,"pending",now,now)

    def _diagnostic(self,ticket,now):
        s = self.session
        s._check_ticket(ticket)
        if s._diagnostic is not None or s.worker_sequence >= ticket.sequence:
            raise PermissionError("firmware ticket already claimed")
        observe = getattr(self.owner.station.exclusion,"observe_activity",None)
        ordinal = 0
        observed_at = now

        def record(*args,**kwargs):
            try:
                self.recorder.record(ticket,*args,**kwargs)
            except (OSError,ValueError) as exc:
                # The poll may already have advanced the in-memory history.
                # Revoke its only claim before any caller can poll it again.
                self.owner.revoke()
                # Bind the withdrawal marker to the lost settlement, never
                # append it after the journal has acknowledged the digest.
                # A partial append cannot be truncated or reused.
                try:
                    self.recorder.verify()
                    self.recorder.record(ticket,(),None,phase="lost")
                except (OSError,ValueError) as failure:
                    raise OSError("unavailable native store after withdrawal") from failure
                finally:
                    if s.active is ticket:
                        if s.worker_sequence < ticket.sequence:
                            s.refuse_diagnostic_start(ticket,observed_at)
                        else:
                            s.settle(ticket,Report(None,"lost"),observed_at)
                raise OSError("native diagnostic evidence lost, claim withdrawn") from exc
            return s.checkpoint_handoff is None or s.checkpoint_handoff(ticket.action.method)

        def collect(clock):
            nonlocal ordinal
            ordinal += 1
            event = None
            def observe_idle():
                nonlocal event
                if observe:
                    try:
                        proposed = observe(s.evidence_scope,ticket.sequence,self.owner.selected,ordinal)
                        if type(proposed) is ActivityEvent and proposed.matches(s,ticket,self.drive,ordinal):
                            event = proposed
                    except (OSError, ValueError):
                        pass
                return event is not None and event.idle
            try:
                snap, batch = self.health.diagnostic(ticket,self._read,self._point(ticket,clock),
                                                     observe_idle=observe_idle)
            except DiagnosticLoss as exc:
                record(exc.observations,None,phase="lost")
                return None
            data = snap,batch,asdict(event) if event else None
            if event is None:
                retain(data,"lost")
                return None
            # The independent observer may itself discover a revoked grant.
            # Recheck before using or labelling its answer.
            try:
                self.owner.check()
            except (OSError,ValueError):
                retain(data,"lost")
                return None
            return data

        def retain(data,phase):
            snap,batch,event = data
            return record(batch.observations,batch,phase=phase,quiet=snap.quiescent,event=event)

        def cancel(observed):
            try:
                s.check_pending_intent(ticket)
                self.owner.check_dispatch()
            except (BindingChanged,OSError,ValueError):
                s._deny_dispatch(ticket,now)
            else:
                s._cancel_unissued(ticket,now,observed=observed)

        s._check_time(now)
        if s.actor is Actor.DRAINING or s.submission_cancelled(ticket):
            return cancel(False)
        before = collect(now) if s.actor is Actor.RUNNING else None
        if (before is None or idle_history(before[0]) is None
                or (self.owner.quiet_log is not None and before[0].log != self.owner.quiet_log)):
            if before:
                retain(before,"lost")
            s.refuse_diagnostic_start(ticket,now)
            return
        # An explicit short test can be the first operation that supplies
        # history. Bind its quiet page before recording or claiming intent.
        self.owner.quiet_log = before[0].log
        if not retain(before,"before"):
            s.refuse_diagnostic_start(ticket,now)
            return
        if s.actor is Actor.DRAINING or s.submission_cancelled(ticket):
            return cancel(True)
        try:
            run = DiagnosticRun(s,ticket,before[0],lun=self.health.state.route.unit,accepted=None)
        except DispatchWithdrawn:
            return
        try:
            # The final live check is independent of the earlier log sample.
            # Consume its ordinal so the first poll can never reuse it.
            ordinal += 1
            reply = sas_wire.start_diagnostic(self.owner,run,ordinal=ordinal)
        except sas_wire.Withdrawn:
            if run.submitted:
                raise
            return cancel(True)
        except (BindingChanged,OSError,ValueError):
            if not run.submitted:
                s._deny_dispatch(ticket,now)
                return
            reply = None
        record((reply,) if reply else (),None,phase="accepted" if run.accepted else "lost")
        if not run.accepted:
            s.settle(ticket,Report(None,"lost"),now)
            return

        def poll(clock):
            nonlocal observed_at
            s._check_ticket(ticket)
            s._check_time(clock)
            observed_at = clock
            data = collect(clock)
            if not data:
                s.settle(ticket,Report(None,"lost"),clock)
                return
            result = run.poll(data[0],now=clock)
            phase = run.phase(result)
            retain(data,phase)
            if phase == "lost":
                s.settle(ticket,result,clock)
                return
            if phase != "terminal":
                return
            s.settle(ticket,s.binding.witnessed(ticket,result),clock)
            if not s.lost and ticket.action.method in s.diagnostics:
                self.owner.quiet_log = data[0].log
            # A late withdrawal is recorded by the unknown settlement itself.
            # Its digest already binds the observed terminal response.
        return poll

    def _link_health(self, mark, opening, report):
        s = self.session
        prior = self.owner.checked_link
        if mark is None or report.result != "ok" or report.health is None:
            # A short page and a failed command both leave a gap. Neither
            # establishes a new count or erases endpoint movement that we
            # already saw. Keep an unchanged interval usable on retry.
            last = self.link_window[-1] if self.link_window else None
            for sample in (opening, mark):
                if sample is None:
                    continue
                if last is not None and (sample.scope, sample.endpoints) != (last.scope, last.endpoints):
                    self.link_window = ()
                if prior is not None and (sample.scope, sample.endpoints) != (prior.scope, prior.endpoints):
                    s._retain("incomparable-path-evidence",sample,prior)
            return
        mark = mark._replace(count=report.health.non_medium,opening=opening.endpoints)
        if prior is not None and (prior.scope != mark.scope or mark.opening != mark.endpoints
                or (prior.count == mark.count and mark.endpoints != prior.endpoints)):
            # The post after an interim correlation is itself mandatory.
            # A reset, missing source or later movement voids that attribution.
            s._retain("incomparable-path-evidence",mark,prior)
        self.link_window = self.link_window[-1:]+(mark,)

    def _still_held(self):
        try:
            self.owner.check()
        except (OSError,ValueError):
            return False
        return True

    def submit(self,ticket,now):
        s = self.session
        if ticket.action.method == "path":
            return self._path(ticket,now)
        if ticket.action.method in HEALTH | FIRMWARE:
            if self.health.state.scope != s.evidence_scope:
                self.health = HealthStream(s,self.owner.initial,self.owner.address,
                                           "diskseq-%d"%self.drive.target.instance)
            if ticket.action.method in FIRMWARE:
                return self._diagnostic(ticket,now)
            s.claim_worker(ticket)
            attempts = []
            measurement = event = None
            lease = self.owner.station.exclusion
            opening = mark = None
            try:
                with self._health_reader() as observe:
                    read = health_read(self.reference,observe,attempts,traffic=self.owner.observe_received)
                    if type(lease) is LinuxLease and not s.unresolved_path:
                        opening = lease.link_sample(s.evidence_scope,ticket.sequence,None,before=observe)
                    # An explicitly ordered short test has a separate checked
                    # pre-start log. Ordinary work needs the same idle proof.
                    need_idle = self.owner.quiet_log is not None or not s.plan.order.short_self_test
                    measurement = self.health.collect(
                        ticket, read, terminal_log=self.owner.quiet_log, observe_spare=self._spare(ticket.sequence),
                        include_history=need_idle and bool(self.owner.station.profile.diagnostics))
                if need_idle:
                    event = self.owner.require_idle(s, ticket, 1, history=measurement.history_reply)
                self.owner.check_received(measurement.received)
                mark = (lease.link_sample(s.evidence_scope,ticket.sequence,None)
                        if opening is not None and event is not None else None)
                point = self._point(ticket,now)
                report = self.health.receive(ticket,measurement,point,now=now)
                if report.result == "ok":
                    self.reference = measurement
                if self.drive.transport == "SATA":
                    self.owner.latest = measurement
            except MissingTelemetry:
                # The acquisition was spent. Check custody again before
                # returning the ticket to the scheduler's normal backoff.
                report = (Report(self.drive.target,"stale",captured_for=ticket)
                          if self._still_held() else Report(None,"lost"))
            except (OSError, ValueError, BindingChanged):
                # A descriptor or device guard can disappear between two
                # read-only pages. Settle the active ticket as custody loss.
                report = Report(None,"lost")
            if opening is not None:
                self._link_health(mark,opening,report)
            self._settle_observation(ticket,now,attempts,measurement,report,event)
            return
        # An interrupt during a sample read can outlive the blocking call.
        # At the next boundary the helper is idle and the owner can safely
        # wait for the command before advancing this same ticket.
        from .inflight import pause_preparation
        with self.transfer(ticket,lambda:False) as job:
            while not job.settled:
                pause_preparation(s,ticket)
                job.poll(now)


@contextmanager
def acquire(row, leases, records, *, proc=Path("/proc"), sysfs=Path("/sys"),
            station=None, transport=None):
    """Selection does not grant a single ticket. Intake and approval remain mandatory."""
    if type(station) is not Station or type(transport) is not ImageTransport:
        raise PermissionError("direct orders require their own disposable transport")
    with _order(row, leases, records, proc, sysfs, station, transport.open, transport) as order:
        yield order


@contextmanager
def acquire_native(row, leases, records, *, station):
    """For a privileged provider holding a live, independent station lease.

    Never accept a transport, path override or idle assertion from the UI.
    Integrity tuples must be managed by the matching Linux SCSI path.
    """
    if type(station) is not Station or type(station.profile) is not Profile:
        raise PermissionError("need an observed SAS station")
    station.profile.validate()
    if (station.profile.io_pi != row.drive.target.pi
            or (station.profile.io_pi and (type(station.exclusion) is not LinuxLease
                                          or station.exclusion.expected is None))):
        raise PermissionError("integrity transfer unverified on this path")
    hold = getattr(station.exclusion, "hold", None)
    if not callable(hold):
        raise PermissionError("independent custody needed before acquiring a Linux disk")

    def open_direct(drive):
        station.check(drive)
        return linux_owner._open_node(drive, os.O_RDWR | os.O_DIRECT)

    linux_owner.require_host(PROC)
    from .diagnostic_checkpoint import for_order
    watch = for_order(records) if row.drive.transport == "SAS" else nullcontext()
    with watch, hold(row.drive) as lease:
        if lease is not station.exclusion:
            raise PermissionError("exclusion observer differs from held lease")
        with _order(row, leases, records, PROC, SYSFS, station, open_direct, None) as order:
            yield order


@contextmanager
def _order(row, leases, records, proc, sysfs, station, opener, transport):
    from .diagnostic_checkpoint import reservation
    ports = _match(row,sysfs,station)
    polls = station.diagnostic_polls*len(station.profile.diagnostics)
    check_storage(records, station.evidence_bytes, native_reservation(polls), checkpoint=reservation())
    def factory(*args):
        return _Owned(station,ports,transport,*args)
    with _hold(row,leases,records,proc,sysfs,opener,factory) as owner:
        if type(station.exclusion) is LinuxLease:
            owner.isolate()
            if owner.station is not station:
                station = owner.station
                polls = station.diagnostic_polls * len(station.profile.diagnostics)
                check_storage(records, station.evidence_bytes, native_reservation(polls), checkpoint=reservation())
        elif stat.S_ISBLK(os.fstat(owner.disk_fd).st_mode):
            raise PermissionError("physical access needs device-number exclusion")
        trace = observer.get()
        name = trace.claim_id() if trace is not None else token_hex(16)
        with new_journal(records,limit=station.evidence_bytes,reserve=True,grow=True) as journal, \
                new_record(records,name,reserve=True,polls=polls) as recorder:
            owner.journal, owner.recorder = journal, recorder
            journal.require_reservation(records)
            yield _Order(owner)
