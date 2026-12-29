"""Cooperative Linux leases for supplied offline snapshots and private regular files.

The host supplies a fresh view of an already opened object. This module never
opens the target. Leases coordinate only participants sharing the same folder.
"""
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, replace
import fcntl
import hashlib
import os
from pathlib import Path
from threading import Lock
import stat
from typing import Optional, Tuple

from .disposable import BindingChanged, _DisposableFile, UNISSUED, image_lease
from .layout import inspect
from .model import LayoutState, Report
from .procedure import METHODS
from .records import LINUX_BUILD, LINUX_SAT_BUILD, ChildWrite, Preview, ScratchScope, identity_digest
from .evidence import _check_file, _identity, _open_directory, _private
from .model import Target
from .topology import DeviceNumber, Edge, Topology, _devnum, admit, physical_key
from .scratch import Reservation, matches
from .ext4 import CheckerUnavailable, _confirm, _require_empty, _verify_copy


def _same_description(fd, pin):
    # Linux fcntl.h, F_LINUX_SPECIFIC_BASE + 3. Equal dev/inode pairs
    # alone would accept an independent reopen without the original claim.
    return fcntl.fcntl(fd, getattr(fcntl, "F_DUPFD_QUERY", 1027), pin) == 1


def _has_lock(fd, mode=fcntl.LOCK_EX, *, leased=False):
    # Re-taking an unlocked flock would hide a lapse in custody. Check
    # the kernel record for this open description without acquiring it.
    with (Path("/proc/thread-self/fdinfo")/str(fd)).open("rb") as info:
        lines = info.read().decode("ascii").splitlines()
    expected = "WRITE" if mode == fcntl.LOCK_EX else "READ"
    locks = [line.split() for line in lines if line.startswith("lock:")]
    if leased:
        # The image owner requires *both* records throughout the write.
        if len(locks) != 2 or any(len(row) != 9 for row in locks):
            return False
        locks.sort(key=lambda row: row[2])
        if (locks[1][2:6] != ["LEASE", "ACTIVE", "WRITE", str(os.getpid())]
                or locks[1][6:] != locks[0][6:]):
            return False
        locks.pop()
    return (len(locks) == 1 and len(locks[0]) == 9
            and locks[0][2:6] == ["FLOCK", "ADVISORY", expected, str(os.getpid())]
            and locks[0][-2:] == ["0", "EOF"])


class DirectOwner:
    """Require provider-specific admission and receipts on direct byte routes."""

    journal = None

    def native_digest(self):
        return None

    def ata_revision(self):
        return None

    def verify_counter(self):
        return None

    def physical_evidence(self):
        return False

    def check_review(self):
        raise PermissionError("no registered direct review provider")

    def validate_session(self, session):
        raise PermissionError("no registered effect provider")


class ObservationOnly:
    """A descriptor observer cannot become an executor by editing a summary."""


@dataclass(frozen=True)
class OpenView:
    target: Target
    device: DeviceNumber
    namespace: str
    handle: object
    graph: Topology
    backing: Tuple[DeviceNumber, ...]
    mapping: Optional[Reservation] = None
    observation_only: bool = False
    evidence_chain: tuple = ()


def _scope(view):
    if (type(view) is not OpenView or type(view.target) is not Target
            or type(view.namespace) is not str or not view.namespace.strip()
            or view.handle is None or type(view.backing) is not tuple or not view.backing
            or any(not _devnum(key) for key in view.backing)):
        raise PermissionError("incomplete opened identity or evidence scope")
    selected = admit(view.graph, view.device)
    if (view.target.identity != selected.identity or type(view.target.instance) is not int
            or view.target.instance != selected.instance or view.target.exclusive is not True):
        raise PermissionError("opened object differs from selected scope")
    backing = {node.device: node for node in view.graph.blocks if node.device in view.backing}
    if (len(backing) != len(view.backing) or any(not node.physical for node in backing.values())
            or any(physical_key(node.identity) == physical_key(selected.identity) for node in backing.values())
            or set(backing).intersection((view.device,) + selected.dependants)):
        raise PermissionError("evidence backing is not independently identified")
    return selected, tuple(backing[k] for k in sorted(backing))


def _reserved_child(graph, child, present):
    """The slot and identity must agree even outside the current dependency tree."""
    key = physical_key(child.identity)
    found = tuple(node for node in graph.blocks
                  if node.device == child.device or physical_key(node.identity) == key)
    if found != ((child,) if present else ()):
        raise PermissionError("reserved child slot or identity changed")


class _LayoutPending(PermissionError):
    """An exact prior observation still awaits the requested transition."""


class _Guard:
    def __init__(self, root, folder, observe, opened, scope, locks, reserve):
        self.root, self.folder, self.observe = root, folder, observe
        self.opened, self.scope, self.locks = opened, scope, locks
        self._reserve = reserve
        self.mapping = None
        self.changed = self.adopted = None
        self.windows = ()
        self._pending_window = self._layout_conflict = None
        self._front_observation = self._withdrawn = None
        self._child_ticket = self._child = None
        self._claimed = self._observed = None
        self._write_progress = None
        self.closed = False
        self.folder_id = _identity(os.fstat(folder))
        self.owner = os.getpid()
        self._admission = Lock()
        self._session = None
        self.object_lock = None
        self._pins = {}

    @property
    def reserve(self):
        return self._reserve

    def pin(self, fd, mode, stack):
        pin = os.dup(fd)
        stack.callback(os.close, pin)
        self._pins[fd] = pin, mode

    def _check_locks(self):
        for fd, (pin, mode) in self._pins.items():
            if (not _same_description(fd,pin) or os.get_inheritable(fd)
                    or os.get_inheritable(pin) or not _has_lock(fd,mode)):
                self.closed = True
                raise PermissionError("lost original lease or changed lock mode")

    def bind(self, session):
        """One lifetime owner even if a caller supplies a second journal."""
        if (self.opened.observation_only is not False
                or isinstance(self.opened.handle, ObservationOnly)):
            raise PermissionError("observation alone does not authorise execution")
        with self._admission:
            if self._session is not None and self._session is not session:
                raise ValueError("this lease already belongs to a different session")
            if self.closed or self.owner != os.getpid():
                raise PermissionError("inactive lease")
            if isinstance(self.opened.handle, DirectOwner):
                self.opened.handle.validate_session(session)
            self._session = session

    def owns_journal(self, session):
        """Direct approval includes the evidence store admitted by this owner."""
        owner = self.opened.handle
        return (not isinstance(owner, DirectOwner)
                or (self._session is session and owner.journal is not None and session.journal is owner.journal))

    def validate_revision(self, plan):
        if isinstance(self.opened.handle, DirectOwner):
            self.opened.handle.validate_revision(plan)

    def check_scratch_end(self, session):
        # End can withdraw a staged label before any parent write. The
        # resulting blank proof is time-sensitive even without a clear.
        if self.reserve is None or not session.plan.order.scratch:
            return
        if self._session is not session or self.mapping is not None:
            raise PermissionError("scratch trial has no settled owner")
        # Read through the issuing provider's exact sample and layout rules.
        # No new worker claim, mutation or execution credit is created here.
        from .file_provider import FileWorker
        FileWorker(session, self.opened.handle).check_end_state()

    def check_review(self, session):
        self.check(session.plan.target)
        if "verify" in session.proofs:
            self.check_scratch_end(session)
        elif "clear" in session.proofs:
            try:
                self.check_cleared_child()
            except BindingChanged as exc:
                raise PermissionError("scratch child changed during review") from exc
        if self.closed:
            raise PermissionError("binding lost during review")
        owner = self.opened.handle
        if isinstance(owner, DirectOwner):
            if self._session is not session:
                raise PermissionError("different direct order at review")
            owner.check_review()
            # A native observation can itself block. Revalidate local use,
            # ownership and changes after the device returns, before export.
            self.check(session.plan.target)

    def observe_reopen(self, session):
        owner = self.opened.handle
        if isinstance(owner, DirectOwner):
            if self._session is not session:
                raise PermissionError("different direct order at review")
            owner.inspect_idle(session.evidence_scope)

    def inherited(self):
        locks = tuple(fd for _, fd in self.locks)
        return locks if self.object_lock is None else locks + (self.object_lock,)

    def claim(self, ticket):
        self._claimed, self._observed = ticket, None

    def submit_file(self, ticket, offset, data, *, first=False, expected=None, observe_front=None):
        """An incomplete first snapshot permits withdrawal only before any effect."""
        admitted = None

        def admit(original, failure):
            nonlocal admitted
            if admitted is not None:
                raise PermissionError("duplicate start of one file request")
            self.check_file_claim(ticket)
            prefix = None
            if observe_front is not None:
                if (first or offset != 0 or self.changed is not ticket or len(self.windows) != 1
                        or self.pending_metadata(ticket) != (0, len(data))):
                    raise PermissionError("primary observation needs the same confirmed backup")
                # The last topology callback must precede the full pair
                # observation and final intent check. Do not call it again.
                original, prefix = observe_front(original, failure)
                self._session.check_pending_intent(ticket)
            complete = type(original) is bytes and len(original) == len(data)
            if complete and expected is not None and not expected(original):
                raise PermissionError("file content changed before submission")
            admitted = not first or (complete and (ticket.action.method == "clear"
                                                    or self._session.file_submission_ready(ticket)))
            if first and self.closed:
                # A peer may have revoked custody inside the final poll.
                # We still know this first call never reached the kernel.
                admitted = False
            if first and admitted:
                self.check(self._session.plan.target)
                if ticket.action.method == "write":
                    self.check_scratch_end(self._session)
                try:
                    self._session.check_pending_intent(ticket)
                except (OSError, ValueError):
                    admitted = False
            if not admitted:
                return UNISSUED
            if prefix is not None:
                self._front_observation = ticket, prefix
            return original if complete else None

        receipt = self.opened.handle.submit(offset, data, admit)
        # A return value alone cannot prove the first call was refused.
        # Keep the pending extent and its charge on any disagreement.
        if receipt is UNISSUED:
            if not first or admitted is not False:
                raise PermissionError("no witnessed withdrawal for this request")
            self._withdrawn = ticket
            if self.pending_metadata(ticket) == (offset, offset+len(data)):
                self._pending_window = None
        elif admitted is not True:
            raise PermissionError("file receipt without an admitted request")
        return receipt

    def refused_before_loss(self, ticket, report):
        return (self.closed and ticket is self._withdrawn and self._claimed is ticket
                and report is self._observed and report.result == "busy")

    def front_read_prefix(self, ticket):
        observation = self._front_observation
        return observation[1] if observation and observation[0] is ticket else None

    def check_file_claim(self, ticket):
        session = self._session
        if (session is None or ticket is None or self._claimed is not ticket or session.binding is not self
                or self._observed is not None or session.active is not ticket
                or METHODS[ticket.action.method].effect not in ("write", "layout")):
            raise PermissionError("no current file write claim")
        session.check_pending_intent(ticket)
        self.check(session.plan.target)
        session.check_pending_intent(ticket)
        if session.active is not ticket or session.lost or not session.approved or session.journal_failed:
            raise PermissionError("file write authority changed")

    def witnessed(self, ticket, report, *, write_progress=None):
        if self._claimed is not ticket or self._observed is not None or type(report) is not Report:
            raise PermissionError("a file receipt requires one outstanding claim")
        if write_progress is not None:
            if (not isinstance(self.opened.handle, DirectOwner)
                    or report.result not in ("lost", "unknown", "fault", "interrupted-write")
                    or ticket.action.method not in ("zero", "pattern")):
                raise PermissionError("unexpected write progress")
            self._write_progress = ticket, write_progress
        self._observed = report
        return report

    def write_progress(self, ticket, *, lost=False):
        saved = self._write_progress
        if saved and saved[0] is ticket:
            return saved[1]
        # A full worker return can precede loss in the settlement check.
        # Preserve its byte boundary only for that loss. A delayed receipt
        # with unchanged custody still follows ordinary reconciliation.
        report = self._observed
        if (lost and ticket.action.method in ("zero", "pattern")
                and report is not None and self.direct_outcome(ticket, report)
                and report.result == "ok" and report.captured_for is ticket
                and self.opened.target.matches(report.target)):
            end = ticket.action.span[1] * self.opened.target.logical
            return end, end
        return None

    def check_report(self, ticket, report):
        direct = isinstance(self.opened.handle, DirectOwner)
        if not direct and type(self.opened.handle) is not _DisposableFile:
            return
        method = ticket.action.method
        spec = METHODS[method]
        if not direct and spec.unit != "blocks" and spec.effect != "layout" and method != "verify":
            return  # Health, firmware and inventory are fixture observations.
        if self._claimed is ticket and self._observed is report:
            return
        if (type(report.result) is str and report.result in ("lost", "unknown")
                and report.content is None and report.hole is None):
            return  # Lost evidence can withdraw credit, never add any.
        raise PermissionError("file outcome differs from the issuing worker")

    def reading(self):
        """A current, claimed read whose receipt has not reached settlement."""
        ticket = self._claimed
        return (ticket is not None and self._session is not None and self._session.active is ticket
                and self._observed is None and ticket.action.method in ("read", "readback", "compare", "stability"))

    def direct_outcome(self, ticket, report):
        return (isinstance(self.opened.handle, DirectOwner)
                and self._claimed is ticket and self._observed is report)

    def check_effect(self, ticket, effect):
        child = self.child_receipt(ticket)
        if child and (effect != "complete" or not (child.checked or child.deferred)):
            raise PermissionError("unconfirmed or contradictory filesystem effect")
        if self.pending_metadata(ticket) is not None:
            raise PermissionError("a metadata write lacks its synced receipt")
        if self.write_progress(ticket) is not None:
            raise PermissionError("a principal write lacks its settled receipt")
        if ((type(self.opened.handle) is not _DisposableFile and not isinstance(self.opened.handle, DirectOwner))
                or METHODS[ticket.action.method].effect != "write"):
            return
        if self._claimed is not ticket:
            if effect != "absent":
                raise PermissionError("no file submission for this ticket")
            return
        if self._observed is None or self._observed.result != "ok" or effect != "complete":
            raise PermissionError("resolution contradicts the file submission")

    def check_return(self, successor, target):
        if (type(successor) is not _Guard or not self.closed or successor is self
                or self.owner != successor.owner or self.folder_id != successor.folder_id
                or successor.opened.handle is self.opened.handle
                or successor.opened.namespace != self.opened.namespace
                or successor.scope[1] != self.scope[1]
                or successor.opened.evidence_chain != self.opened.evidence_chain
                or not self.opened.target.matches(target, returning=True)):
            raise PermissionError("return requires a new lease for the same namespace and backing")
        successor.check(target)

    def native_digest(self):
        owner = self.opened.handle
        return owner.native_digest() if isinstance(owner,DirectOwner) else None

    def preview(self, session, plan, health):
        self.validate_revision(plan)
        header = Preview.from_plan(session,plan,health,scratch=self.prepare_layout(plan))
        owner = self.opened.handle
        if isinstance(owner,DirectOwner):
            firmware = owner.ata_revision()
            build = header.build
            if owner.physical_evidence() is True:
                build = LINUX_SAT_BUILD if firmware else LINUX_BUILD
            return replace(header,build=build,verify_counter=owner.verify_counter(),ata_revision=firmware,
                           native_digest=owner.native_digest())
        return header

    def prepare_layout(self, plan):
        if not plan.order.scratch:
            return None
        self.check(plan.target)
        file = self.opened.handle
        if (self.reserve is None or type(file) is not _DisposableFile
                or plan.received_layout is not LayoutState.BLANK or self.mapping is not None
                or file.capacity != plan.target.blocks*plan.target.logical):
            raise PermissionError("need a reserved blank ordinary file before approving scratch work")
        try:
            if inspect(file, plan.target.logical).state is not LayoutState.BLANK:
                raise PermissionError("scratch metadata is no longer blank")
        except BindingChanged as exc:
            raise PermissionError("scratch file changed during preview") from exc
        child = self.reserve.child
        scope = ScratchScope.for_image(child.device, plan.target.logical, file.capacity)
        if self.reserve.ext4:
            if plan.surface != "read" or plan.order.discard:
                raise PermissionError("filesystem trial requires a read sweep without discard")
            _require_empty(file, scope.extent[0])
        return replace(scope, child_instance=child.instance, child_digest=identity_digest(child.identity),
                       ext4=self.reserve.ext4)

    def child_receipt(self, ticket):
        return self._child if self._child_ticket is ticket else None

    def begin_child(self, ticket, attempt):
        scope = self._session.journal.history.preview.scratch
        creating = ticket.action.method == "label"
        if (self._claimed is not ticket or self._child_ticket is ticket or self.mapping != self.reserve
                or not scope or not scope.ext4 or type(attempt) is not ChildWrite or not attempt.valid(scope)
                or attempt.checked or attempt.synced or ticket.action.method not in ("label", "clear")
                or (creating and (self.adopted is not ticket or self._child is not None))
                or (not creating and replace(attempt, synced=True, checked=True) != self._child)):
            raise PermissionError("unapproved filesystem change")
        self._child_ticket, self._child = ticket, attempt

    def submit_child(self, ticket, attempt, data):
        # Creation follows two metadata writes. Erasure begins a new clear
        # ticket and can still be withdrawn before its very first call.
        previous = self._child_ticket, self._child
        self.begin_child(ticket, attempt)
        clearing = ticket.action.method == "clear"
        def expected(raw):
            return hashlib.sha256(raw).hexdigest() == attempt.digest if clearing else raw == bytes(len(data))
        receipt = self.submit_file(ticket, attempt.span[0], data, first=clearing, expected=expected)
        if receipt is UNISSUED:
            self._child_ticket, self._child = previous
        return receipt

    def confirm_child(self, ticket, *, checked):
        attempt = self.child_receipt(ticket)
        if not attempt or attempt.checked or attempt.synced != checked:
            raise PermissionError("unexpected filesystem acknowledgement")
        self._child = replace(attempt, synced=True, checked=checked)

    def defer_child(self, ticket):
        attempt = self.child_receipt(ticket)
        if (not attempt or not attempt.synced or attempt.checked or ticket.action.method != "label"
                or self.adopted is not ticket):
            raise PermissionError("filesystem creation has no eligible read-only check")
        self._child = replace(attempt, deferred=True)

    def _recheck_child(self, target, ticket, child):
        session = self._session
        if (session.effect_ticket is not ticket or self.adopted is not ticket
                or session.journal.history.last_child != child or ticket.action.method != "label"):
            raise PermissionError("no matching witnessed filesystem copy")
        session.journal.check_ready(session.journal_witness)
        self.check(target)
        _verify_copy(self.opened.handle, child.span[0], bytes.fromhex(child.uuid), child.digest)
        self.check(target)
        session.journal.check_ready(session.journal_witness)
        self._child = replace(child, checked=True, deferred=False)

    def check_cleared_child(self):
        if self.reserve and self.reserve.ext4:
            scope = self._session.journal.history.preview.scratch
            _require_empty(self.opened.handle, scope.extent[0])

    def begin_layout_write(self, ticket, span):
        if (self._claimed is not ticket or self._pending_window is not None
                or ticket.action.method not in ("label", "clear")):
            raise PermissionError("unclaimed or unsettled metadata write")
        self._pending_window = ticket, span

    def pending_metadata(self, ticket):
        attempt = self._pending_window
        return attempt[1] if attempt and attempt[0] is ticket else None

    def note_layout(self, ticket, windows):
        offset, data = windows[-1]
        if self.pending_metadata(ticket) != (offset, offset+len(data)):
            raise PermissionError("metadata receipt has no matching submission")
        self.changed, self.windows = ticket, windows
        self._pending_window = None

    def metadata_bytes(self, ticket):
        return sum(len(raw) for _, raw in self.windows) if ticket is self.changed else 0

    def layout_conflict(self, ticket):
        return self._layout_conflict is ticket

    @contextmanager
    def observe_layout(self, ticket):
        if self._layout_conflict is not None:
            raise PermissionError("conflicting scratch observation")
        try:
            yield
        except (_LayoutPending, CheckerUnavailable):
            raise
        except (BindingChanged, ValueError, OSError) as exc:
            self._layout_conflict = ticket
            raise PermissionError("conflicting scratch observation") from exc

    def adopt_layout(self, target, ticket):
        if ticket is not self.changed or len(self.windows) != 2 or self.reserve is None or ticket is self.adopted:
            raise PermissionError("unwitnessed layout change")
        with self.observe_layout(ticket):
            try:
                self._adopt(target, ticket)
            except _LayoutPending:
                return False
            return True

    def _adopt(self, target, ticket):
        creating = ticket.action.method == "label"
        view = self.observe()
        selected, backing = _scope(view)
        if (selected, backing) == self.scope:
            self._check_view(target, view)
            self._check_lease()
            raise _LayoutPending("await a matching child transition")
        node = self.reserve.child
        if (selected.device != self.opened.device or backing != self.scope[1]
                or selected.observed_children != ((node,) if creating else ())
                or self.mapping != (None if creating else self.reserve)):
            raise PermissionError("unexpected child transition")
        related = [e for e in view.graph.edges if node.device in (e.dependent, e.backing)]
        if creating:
            if related != [Edge(node.device, view.device, "partition")]:
                raise PermissionError("wrong child relation")
        elif related or any(b.device == node.device for b in view.graph.blocks):
            raise PermissionError("reserved child number still in use")
        prior = self.scope, self.mapping
        self.scope = selected, backing
        self.mapping = self.reserve if creating else None
        try:
            # The transition observation is itself evidence. Never let a
            # clean second snapshot hide a different opened object or child.
            self._check_view(target, view)
            self.check(target)
        except BaseException:
            self.scope, self.mapping = prior
            raise
        self.adopted = ticket

    def check_layout(self, target, ticket, *, reconcile=False):
        if self.reserve is None:
            return
        if ticket is not self.changed or len(self.windows) != 2:
            raise PermissionError("missing layout windows")
        with self.observe_layout(ticket):
            if not matches(self.opened.handle, target.logical, self.windows,
                           ticket.action.method == "label", self.reserve.span):
                raise PermissionError("layout changed")
            if self.reserve.ext4:
                child = self.child_receipt(ticket)
                if reconcile and child and child.deferred:
                    self._recheck_child(target, ticket, child)
                    child = self.child_receipt(ticket)
                if not child or not child.checked:
                    raise PermissionError("filesystem not confirmed")
                if ticket.action.method == "label":
                    _confirm(self.opened.handle, child.span[0], bytes.fromhex(child.uuid), child.digest)
                else:
                    self.check_cleared_child()
            if reconcile:
                if self.adopted is not ticket:
                    self._adopt(target, ticket)
                # End delayed confirmation with another read of both windows.
                self.check(target)
                self.check_layout(target, ticket)
            elif self.adopted is not ticket:
                raise PermissionError("await a confirmed child transition")

    def check(self, target):
        if self.closed or os.getpid() != self.owner:
            raise PermissionError("lease owner no longer active")
        current = self.observe()
        self._check_view(target, current)
        self._check_lease()
        return current

    def _check_view(self, target, current):
        if (_scope(current) != self.scope or current.handle is not self.opened.handle
                or current.observation_only is not self.opened.observation_only
                or current.evidence_chain != self.opened.evidence_chain
                or current.mapping != self.mapping
                or current.namespace != self.opened.namespace
                or not self.opened.target.matches(current.target) or not current.target.matches(target)):
            raise PermissionError("opened target, namespace, scope or backing changed")
        if self.reserve is not None:
            _reserved_child(current.graph, self.reserve.child, self.mapping is not None)
        if current.mapping is not None:
            if type(current.mapping) is not Reservation:
                raise PermissionError("invalid current mapping")
            current.mapping.validate(target)

    def isolate_image(self, stack):
        """Reserve the original description before preview and through Exit."""
        image = self.opened.handle
        pin = os.dup(image._file_fd)
        stack.callback(os.close, pin)

        def revoke():
            self.closed = True

        try:
            verify = stack.enter_context(image_lease(pin, revoke))
        except BindingChanged as exc:
            raise PermissionError("scratch image unavailable for exclusive testing") from exc

        def check():
            verify()
            if (self.closed or self.owner != os.getpid() or not _same_description(image._file_fd, pin)
                    or os.get_inheritable(image._file_fd) or os.get_inheritable(pin)
                    or not _has_lock(pin, leased=True)):
                revoke()
                raise BindingChanged("scratch file lost the original lease")
            # Reading fdinfo can block. A successful snapshot taken before
            # a break cannot substitute for the current kernel lease.
            verify()

        image._check_image = check
        stack.callback(setattr, image, "_check_image", None)

    def _check_lease(self):
        if self.object_lock is not None:
            try:
                self.opened.handle._check()
            except BindingChanged as exc:
                raise PermissionError("target name or opened object changed") from exc
            if _identity(os.fstat(self.object_lock)) != self.opened.handle._directory_id:
                raise PermissionError("target lease no longer bound")
        self._check_locks()
        root = self.root.lstat()
        if not _private(root, stat.S_ISDIR, 0o700) or _identity(root) != _identity(os.fstat(self.folder)):
            raise PermissionError("lease directory replaced")
        for name, fd in self.locks:
            opened = os.fstat(fd)
            _check_file(opened)
            if _identity(os.stat(name, dir_fd=self.folder, follow_symlinks=False)) != _identity(opened):
                raise PermissionError("lease name replaced")


@contextmanager
def guard(directory, observe, *, reserve=None):
    """Acquire the whole ordered set or unwind all acquired file descriptors."""
    opened = observe()
    scope = _scope(opened)
    selected = scope[0]
    # A target may not be another owner's evidence volume, in either
    # acquisition order. Two readers of the same backing are compatible.
    keys = {"identity-" + physical_key(selected.identity): fcntl.LOCK_EX}
    for device in (selected.device,) + selected.dependants:
        keys["device-%d-%d" % device] = fcntl.LOCK_EX
    for child in selected.observed_children:
        keys["identity-" + physical_key(child.identity)] = fcntl.LOCK_EX
    if opened.mapping is not None:
        raise PermissionError("cannot inherit a previous reservation")
    if reserve is not None:
        if type(reserve) is not Reservation or selected.dependants:
            raise PermissionError("new scratch trial needs an unused child slot")
        reserve.validate(opened.target)
        _reserved_child(opened.graph, reserve.child, False)
        keys["identity-" + physical_key(reserve.child.identity)] = fcntl.LOCK_EX
        keys["device-%d-%d" % reserve.child.device] = fcntl.LOCK_EX
    for node in scope[1]:
        identity_key = "identity-" + physical_key(node.identity)
        if keys.get(identity_key) == fcntl.LOCK_EX:
            raise PermissionError("a selected child aliases the evidence backing")
        keys[identity_key] = fcntl.LOCK_SH
        keys["device-%d-%d" % node.device] = fcntl.LOCK_SH
    root = Path(directory).absolute()
    with ExitStack() as stack:
        folder = _open_directory(root)
        stack.callback(os.close, folder)
        locks = []
        for key in sorted(keys):
            name = "lease-" + hashlib.sha256(key.encode()).hexdigest()
            fd = os.open(name, os.O_RDWR | os.O_NOFOLLOW | os.O_CREAT | os.O_NONBLOCK,
                         0o600, dir_fd=folder)
            stack.callback(os.close, fd)
            _check_file(os.fstat(fd))
            fcntl.flock(fd, keys[key] | fcntl.LOCK_NB)
            locks.append((name, fd))
        held = _Guard(root, folder, observe, opened, scope, tuple(locks), reserve)
        for key, (_, fd) in zip(sorted(keys), locks):
            held.pin(fd, keys[key], stack)
        if type(opened.handle) is _DisposableFile:
            # The private directory owns exactly one disposable target.
            # Every contender needs a fresh open description, including
            # contenders using an unrelated evidence directory.
            target = opened.handle
            target._check()
            fd = os.open(".", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                         dir_fd=target._directory_fd)
            stack.callback(os.close, fd)
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            if _identity(os.fstat(fd)) != target._directory_id:
                raise PermissionError("target lease identity changed")
            held.object_lock = fd
            held.pin(fd, fcntl.LOCK_EX, stack)
            if reserve is not None:
                held.isolate_image(stack)
            target._before_suffix = lambda: held.check_file_claim(held._claimed)
            stack.callback(setattr, target, "_before_suffix", None)
        held.check(opened.target)
        try:
            yield held
        finally:
            held.closed = True
