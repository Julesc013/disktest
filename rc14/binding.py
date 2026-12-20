"""Cooperative Linux leases for supplied offline snapshots and private regular files.

The host supplies a fresh view of an already opened object. This module never
opens the target. Leases coordinate only participants sharing the same folder.
"""
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
import fcntl
import hashlib
import os
from pathlib import Path
import stat
from typing import Tuple

from .evidence import _check_file, _identity, _open_directory, _private
from .model import Target
from .topology import DeviceNumber, Topology, _devnum, admit


@dataclass(frozen=True)
class OpenView:
    target: Target
    device: DeviceNumber
    namespace: str
    handle: object
    graph: Topology
    backing: Tuple[DeviceNumber, ...]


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
            or any(node.identity == selected.identity for node in backing.values())
            or set(backing).intersection((view.device,) + selected.dependants)):
        raise PermissionError("evidence backing is not independently identified")
    return selected, tuple(backing[k] for k in sorted(backing))


class _Guard:
    def __init__(self, root, folder, observe, opened, scope, locks):
        self.root, self.folder, self.observe = root, folder, observe
        self.opened, self.scope, self.locks = opened, scope, locks
        self.closed = False
        self.folder_id = _identity(os.fstat(folder))
        self.owner = os.getpid()

    def check_return(self, successor, target):
        if (type(successor) is not _Guard or not self.closed or successor is self
                or self.owner != successor.owner or self.folder_id != successor.folder_id
                or successor.opened.handle is self.opened.handle
                or successor.opened.namespace != self.opened.namespace
                or successor.scope[1] != self.scope[1]
                or not self.opened.target.matches(target, returning=True)):
            raise PermissionError("return requires a new lease for the same namespace and backing")
        successor.check(target)

    def check(self, target):
        if self.closed or os.getpid() != self.owner:
            raise PermissionError("lease owner no longer active")
        current = self.observe()
        if (_scope(current) != self.scope or current.handle is not self.opened.handle
                or current.namespace != self.opened.namespace
                or not self.opened.target.matches(current.target) or not current.target.matches(target)):
            raise PermissionError("opened target, namespace, scope or backing changed")
        root = self.root.lstat()
        if not _private(root, stat.S_ISDIR, 0o700) or _identity(root) != _identity(os.fstat(self.folder)):
            raise PermissionError("lease directory replaced")
        for name, fd in self.locks:
            opened = os.fstat(fd)
            _check_file(opened)
            if _identity(os.stat(name, dir_fd=self.folder, follow_symlinks=False)) != _identity(opened):
                raise PermissionError("lease name replaced")


@contextmanager
def guard(directory, observe):
    """Acquire the whole ordered set or unwind all acquired file descriptors."""
    opened = observe()
    scope = _scope(opened)
    selected = scope[0]
    # A target may not be another owner's evidence volume, in either
    # acquisition order. Two readers of the same backing are compatible.
    keys = {"identity-" + selected.identity: fcntl.LOCK_EX}
    for device in (selected.device,) + selected.dependants:
        keys["device-%d-%d" % device] = fcntl.LOCK_EX
    for node in scope[1]:
        keys["identity-" + node.identity] = fcntl.LOCK_SH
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
        held = _Guard(root, folder, observe, opened, scope, tuple(locks))
        held.check(opened.target)
        try:
            yield held
        finally:
            held.closed = True
