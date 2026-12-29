"""Linux SAS observation custody. No write, order execution or device picker.

A Linux exclusive block open and cooperative locks protect separate things.
Inspect all visible tasks as well. An inaccessible or changing scope is
unusable. Neither visible procfs nor an exclusive open proves absence of
invisible external actors. A deployment must independently establish that
scope before allowing effects.

https://man7.org/linux/man-pages/man2/open.2.html
https://man7.org/linux/man-pages/man7/mount_namespaces.7.html
https://man7.org/linux/man-pages/man5/proc_pid_task.5.html
"""
from contextlib import ExitStack, contextmanager
from dataclasses import replace
import errno
import fcntl
import os
from pathlib import Path
import re
import stat
import threading
from time import monotonic

from .binding import guard, ObservationOnly, _same_description, _has_lock
from .evidence import _open_directory, _identity, _private
from .inflight import parked_helper
from .linux_view import LinuxView, _dev, _number, _read
from .picker import Row
from .topology import admit


# Bound one attempt to get a consistent process view. Never reuse an older
# clearance when a busy host cannot supply one.
# A 1024-task, 256-fd fixture took 3.08 s for one complete custody
# observation. Allow two such observations with scheduling headroom.
TASK_SETTLE_SECONDS = 8.0

# Linux include/linux/proc_ns.h, PROC_PID_INIT_INO and PROC_USER_INIT_INO.
# Checking self alone can miss a procfs mounted for a child PID namespace.
_HOST_NAMESPACES = (("pid",0xEFFFFFFC),("user",0xEFFFFFFD))


def require_host(proc):
    if os.geteuid() != 0:
        raise PermissionError("Linux device custody requires administrator access")
    for name, inode in _HOST_NAMESPACES:
        own = _identity((proc/"self"/"ns"/name).stat())
        first = _identity((proc/"1"/"ns"/name).stat())
        if own != first or own[1] != inode:
            raise PermissionError("need the initial Linux %s namespace and host procfs" % name)


def _require_fresh_observation(now, deadline):
    # Even a matching pair can finish late. Never publish that view or
    # begin another pair under a new timeout.
    if not now < deadline:
        raise PermissionError("cannot obtain a consistent task observation within %g s (%.1f s elapsed). "
                              "Refresh after other processes settle." %
                              (TASK_SETTLE_SECONDS, now-deadline+TASK_SETTLE_SECONDS))


def _retired(proc, exc):
    """Only the loss of a named task or fd can invalidate a partial scan."""
    if (not exc.filename or (not isinstance(exc,FileNotFoundError)
            and exc.errno not in (errno.ESRCH, errno.EINVAL, errno.EACCES))):
        return False
    try:
        parts = Path(exc.filename).relative_to(proc).parts
    except ValueError:
        return False
    # Linux mounts_open_common can return EINVAL when the task or
    # namespace went away. Only task mountinfo has this interpretation.
    if exc.errno == errno.EINVAL and (len(parts) != 4 or parts[-1] != "mountinfo"):
        return False
    if len(parts) < 2 or not parts[0].isdecimal() or parts[1] != "task":
        return False
    if len(parts) > 2 and not parts[2].isdecimal():
        return False
    path = proc.joinpath(*parts[:3]) if len(parts) > 2 else proc/parts[0]
    if exc.errno == errno.EACCES:
        # A denied namespace read never supplies clearance. Invalidate
        # the collection only when both the entire thread directory and
        # the process itself have since vanished. A live, unreadable or
        # immediately reused group still ends this attempt.
        if parts[3:] != ("ns", "mnt"):
            return False
        try:
            (proc/parts[0]/"task").lstat()
        except FileNotFoundError:
            path = proc/parts[0]
        else:
            return False
    if len(parts) == 5 and parts[3] == "fd" and parts[4].isdecimal():
        path = path/"fd"/parts[4]
    try:
        path.lstat()
    except FileNotFoundError:
        return True
    return False


def _scope_of(collection):
    # Bind the caller and device for the order. The full peer population
    # must agree across all sweeps of each individual _view, including all
    # per-task mount tables and descriptors. Clean peer churn between views
    # does not change the identity or the authority of this attachment.
    address, endpoints, (own, _) = collection
    return address, endpoints, own


def _open_selected(drive):
    return _open_node(drive, os.O_RDONLY)


def _open_node(drive, flags):
    if (drive.transport not in ("SAS", "SATA") or type(drive.path) is not str
            or not re.fullmatch("/dev/sd[a-z]+", drive.path)):
        raise PermissionError("need a canonical SCSI disk path")
    info = os.lstat(drive.path)
    if not stat.S_ISBLK(info.st_mode) or _dev(info.st_rdev) != drive.device:
        raise PermissionError("drive node changed before open")
    fd = os.open(drive.path, flags | os.O_EXCL | os.O_CLOEXEC | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        opened = os.fstat(fd)
        if not os.path.samestat(info, opened) or not stat.S_ISBLK(opened.st_mode) or opened.st_rdev != info.st_rdev:
            raise PermissionError("drive node changed during open")
        return fd
    except BaseException:
        os.close(fd)
        raise


def _raw_device(path):
    item = path.stat()
    # One stat per descriptor even on a busy host. Most are ordinary files.
    kind = stat.S_IFMT(item.st_mode)
    if kind == stat.S_IFBLK:
        return "block", _dev(item.st_rdev)
    if kind == stat.S_IFCHR:
        return "char", _dev(item.st_rdev)
    return None


def _endpoints(sysfs, scope, namespace):
    result = {("block", n) for n in (scope.device,) + scope.dependants}
    root = sysfs/"dev"/"block"/("%d:%d" % scope.device)/"device"
    selected = root.resolve(strict=True)
    address = selected.name
    if (not re.fullmatch(r"(?:0|[1-9][0-9]{0,9})(?::(?:0|[1-9][0-9]{0,9})){3}", address)
            or namespace != "lun-" + address.split(":")[-1]
            or (sysfs/"class"/"scsi_device"/address/"device").resolve(strict=True) != selected):
        raise PermissionError("selected SCSI attachment differs from the inventory")
    entries = []
    for name in ("bsg", "scsi_generic"):
        try:
            paths = list((root/name).iterdir())
        except FileNotFoundError:
            continue
        for entry in paths:
            if ((name == "bsg" and entry.name != address) or
                    (name == "scsi_generic" and not re.fullmatch(r"sg[0-9]+", entry.name))):
                raise PermissionError("different SAS command endpoint")
            number = _number(_read(entry/"dev").strip())
            entries.append((name, entry.name, _identity(entry.stat()), number))
            result.add(("char", number))
    return frozenset(result), (address, selected, _identity(selected.stat()), tuple(sorted(entries)))


def _reaped_resources(task):
    # Linux do_exit() drops files and namespaces before exit_notify().
    # A zombie may still be listed until its parent waits. Never infer
    # this from a missing symlink alone, or exempt the rest of its group.
    before = task.stat()
    rows = _read(task/"status", 1 << 20).splitlines()
    return ([line.split() for line in rows if line.startswith("State:")]
            == [["State:", "Z", "(zombie)"]]
            and [line.split() for line in rows if line.startswith("Pid:")]
            == [["Pid:", task.name]]
            and not os.listdir(task/"fd") and os.path.samestat(before, task.stat()))


@contextmanager
def _descriptors(folder):
    """Resolve each stat against the open task directory for this walk only."""
    fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        with os.scandir(fd) as entries:
            yield entries
    except OSError as exc:
        # Restore the full name for _retired and the station diagnostic.
        # A missing entry still invalidates this entire observation.
        if isinstance(exc.filename, str) and exc.filename.isdecimal():
            exc.filename = str(folder/exc.filename)
        raise
    finally:
        os.close(fd)


def _visible(proc, forbidden, owned, *, observed=None):
    """Check every visible thread, including distinct descriptor tables."""
    mounts = proc/"self"/"mountinfo"
    details = [row.split() for row in _read(mounts, 8 << 20).splitlines()]
    proc_entries = [row for row in details if len(row) >= 10 and row[4] == "/proc" and row[-3] == "proc"]
    if len(proc_entries) != 1 or any(k.startswith(("hidepid=", "subset="))
                                     for k in proc_entries[0][-1].split(",")):
        raise PermissionError("restricted or unresolved process inventory")
    current = _identity((proc/"self"/"ns"/"mnt").stat())
    # A task can have a different filesystem root or descriptor table
    # even when its namespace or thread group is shared.
    views = []
    own = str(os.getpid()), str(threading.get_native_id())
    for group in os.listdir(proc):
        if not group.isdecimal():
            continue
        threads = proc/group/"task"
        ids = os.listdir(threads)
        if not ids:
            # A group can disappear while its open task directory is
            # being read. Only a missing path and independent confirmation
            # in _retired allow a new pair of sweeps. Never skip the group.
            threads.lstat()
            raise PermissionError("incomplete thread list")
        for tid in ids:
            if not tid.isdecimal():
                raise PermissionError("unexpected task identity")
            task = threads/tid
            namespace_path = os.path.join(task,"ns","mnt")
            try:
                namespace = _identity(os.stat(namespace_path))
            except FileNotFoundError as missing:
                try:
                    if _reaped_resources(task):
                        continue
                except FileNotFoundError:
                    pass
                raise missing
            views.append((namespace, task/"mountinfo"))
            caller = (group, tid) == own or parked_helper(group, tid)
            # DirEntry.stat follows the actual procfs link. Never use its
            # cached type or infer identity from the text of a device name.
            with _descriptors(task/"fd") as entries:
                for entry in entries:
                    name = entry.name
                    if not name.isdecimal():
                        raise PermissionError("unexpected file descriptor")
                    if caller and int(name) in owned:
                        continue
                    try:
                        device = _raw_device(entry)
                    except FileNotFoundError:
                        if caller:
                            continue
                        raise
                    if device is None:
                        continue
                    if observed is not None:
                        observed.add(device)
                    if device in forbidden:
                        raise PermissionError("selected disk or command endpoint is already open")
            if _identity(os.stat(namespace_path)) != namespace:
                raise PermissionError("task namespace changed during observation")
    if not any(ns == current for ns, _ in views):
        raise PermissionError("own namespace missing from visible inventory")
    views.sort()
    # PIDs live only for one collection. A newly launched peer in the
    # same namespace must still have every descriptor and mount checked.
    return (current, tuple(views)), (mounts,) + tuple(path for _, path in views)


class _Custody:
    image_leased = False
    command_pins = ()
    host_access = None
    access = os.O_RDONLY
    observation_only = True

    def __init__(self, row, disk, pin, folder, records, proc, sysfs):
        self.row, self.disk_fd, self._pin = row, disk, pin
        self._records, self._folder = records, folder
        self._proc, self._sysfs = proc, sysfs
        self._folder_id = _identity(os.fstat(folder))
        # The map can shrink after an approved replacement. Previously
        # opened child handles remain relevant through final review.
        self._claimed_scope = row.scope
        self._scope = None
        self._pid = os.getpid()
        self._active = True
        self.binding = None

    def _verify(self):
        if not self._active or os.getpid() != self._pid:
            raise PermissionError("inspection is closed or belongs to another process")
        if (not _same_description(self.disk_fd, self._pin) or not _has_lock(self.disk_fd, leased=self.image_leased)
                or fcntl.fcntl(self.disk_fd, fcntl.F_GETFL) & os.O_ACCMODE != self.access
                or any(os.get_inheritable(fd) for fd in (self.disk_fd, self._pin, self._folder))):
            raise PermissionError("lost original inspection descriptor")
        info = self._records.lstat()
        if (not _private(info, stat.S_ISDIR, 0o700) or _identity(info) != self._folder_id
                or _identity(os.fstat(self._folder)) != self._folder_id):
            raise PermissionError("private evidence directory changed")

    @property
    def address(self):
        self.check()
        return self._scope[0][0]

    def revoke(self):
        self._active = False

    def _tasks(self, endpoints):
        return _visible(self._proc, endpoints, (self.disk_fd, self._pin)+self.command_pins)

    def _inventory(self):
        endpoints, address = _endpoints(self._sysfs, self._claimed_scope, self.row.drive.namespace)
        identities, paths = self._tasks(endpoints)
        return (address, endpoints, identities), paths

    def _view(self):
        try:
            row = self.row
            scope = self._scope
            def close_inventory(graph, confirm):
                nonlocal matched
                if admit(graph, row.drive.device) != row.scope:
                    raise PermissionError("selected inventory changed while acquiring the disk")
                closing = self._inventory()
                if _scope_of(closing[0]) != scope:
                    raise PermissionError("visible namespace or endpoint changed during inspection")
                if closing != (collection, inputs):
                    return
                # Check the graph after the second inventory, then look
                # for peers that appeared during that comparison. LinuxView
                # rechecks the same graph when this last walk returns.
                confirm()
                identities, paths = self._tasks(collection[1])
                if identities[0] != scope[2]:
                    raise PermissionError("visible namespace changed during confirmation")
                matched = (identities, paths) == (collection[2], inputs)

            deadline = monotonic() + TASK_SETTLE_SECONDS
            while True:
                self._verify()
                matched = False
                try:
                    collection, inputs = self._inventory()
                    observed = _scope_of(collection)
                    if scope is not None and scope != observed:
                        raise PermissionError("visible namespace or endpoint changed")
                    scope = observed
                    view = LinuxView(row.drive, self.disk_fd, self._folder, inputs,
                                     self._sysfs, self._proc/"swaps", self.host_access)
                    snapshot = view(between=close_inventory)
                except OSError as exc:
                    if not _retired(self._proc, exc):
                        raise
                    # A task may retire on the last mount read even after
                    # all descriptor walks matched. Never reuse that view.
                    matched = False
                if matched:
                    self._verify()
                _require_fresh_observation(monotonic(), deadline)
                if matched:
                    self._scope = scope
                    return replace(snapshot, handle=self, observation_only=self.observation_only)
        except BaseException:
            self._active = False
            raise

    def check(self):
        try:
            self._verify()
            return self.binding.check(self.row.drive.target)
        except BaseException:
            self._active = False
            raise


class _Inspection(_Custody, ObservationOnly):
    pass


@contextmanager
def inspect_sas(row, leases, records, *, proc=Path("/proc"), sysfs=Path("/sys")):
    """Claim one selected disk for inspection. Never infer write authority."""
    with _hold(row, leases, records, proc, sysfs, _open_selected, _Inspection) as held:
        yield held


@contextmanager
def _hold(row, leases, records, proc, sysfs, opener, factory):
    if (type(row) is not Row or row.drive.path not in row.paths or row.drive.device != row.scope.device
            or row.scope.identity != row.drive.target.identity or row.scope.instance != row.drive.target.instance):
        raise PermissionError("selected row and physical scope disagree")
    with ExitStack() as stack:
        records = Path(records).absolute()
        folder = _open_directory(records)
        stack.callback(os.close, folder)
        disk = opener(row.drive)
        stack.callback(os.close, disk)
        pin = os.dup(disk)
        stack.callback(os.close, pin)
        fcntl.flock(disk, fcntl.LOCK_EX | fcntl.LOCK_NB)
        active = factory(row, disk, pin, folder, records, proc, sysfs)
        try:
            active.binding = stack.enter_context(guard(leases, active._view))
            yield active
        finally:
            active._active = False
