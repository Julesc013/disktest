"""Stream a single verified history across private, ordered sibling files."""
import hashlib
import os
from pathlib import Path
import stat

from . import runtime_errors


MARKER_ALLOWANCE = 1024


def closure_bytes(record_size):
    return 8 * record_size + MARKER_ALLOWANCE


def reserve_space(parent, count):
    """Hold real blocks on this filesystem without creating a public name."""
    if type(count) is not int or count <= 0:
        raise runtime_errors.CheckError("Invalid job closure reserve")
    fd = None
    try:
        fd = os.open(".", os.O_TMPFILE | os.O_RDWR | os.O_CLOEXEC, 0o600, dir_fd=parent)
        os.posix_fallocate(fd, 0, count)
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink or info.st_dev != os.fstat(parent).st_dev
                or info.st_size != count or info.st_blocks * 512 < count):
            raise runtime_errors.CheckError("Job closure allocation is sparse, named or on another filesystem")
        held, fd = fd, None
        return held
    except (OSError, AttributeError) as exc:
        raise runtime_errors.CheckError("Cannot reserve job closure space on this backing. "
            "Use a separate persistent local filesystem with anonymous file and allocation support: " + str(exc)) from exc
    finally:
        if fd is not None:
            os.close(fd)


def check_capacity(space, record_size, pending, actors):
    """Admission floor sampled on the verified backing, never a promise of allocation."""
    # Allow an intent, then a terminal observation, settlement and proof
    # for each outstanding actor and the next one. Also protect space for
    # cleanup, post, job close and the independently committed decision.
    needed = pending + closure_bytes(record_size) + 3 * actors * record_size
    if space.f_frsize <= 0 or space.f_bavail * space.f_frsize < needed:
        raise runtime_errors.CheckError("Insufficient job storage for pending evidence and closure")
    # Some filesystems supply no finite inode count. Where one is exposed,
    # require one possible handover plus one decision inode.
    if space.f_files and space.f_favail < 2:
        raise runtime_errors.CheckError("Insufficient free inodes for job history and decision")


def part_name(root, index):
    """Derive the next name locally. No record can select another directory."""
    return Path(root).with_suffix(".part-%08d.jsonl" % index).name


def fingerprint(info):
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns,
            info.st_nlink, info.st_uid, info.st_gid, info.st_mode)


class SegmentIndex:
    """Fixed-size record of file identities in deterministic chain order.

    The content hash chain is checked by the job parser. This second digest
    catches changes to previously read files without keeping their paths or
    open descriptors in memory. No digest from the job itself is trusted.
    """
    def __init__(self):
        self.count = 0
        self._digest = hashlib.sha256()

    def append(self, info):
        self._digest.update((str(fingerprint(info)) + "\n").encode("ascii"))
        self.count += 1

    def verify(self, parent, root):
        current = SegmentIndex()
        for index in range(self.count):
            name = part_name(root, index) if index else root
            current.append(os.stat(name, dir_fd=parent, follow_symlinks=False))
        if current._digest.digest() != self._digest.digest():
            raise runtime_errors.CheckError("Job history changed during inspection")


class Reader:
    """Keep one stream open, then recheck every named file before returning."""

    def __init__(self, parent, root, first, uid, file_limit, count_limit, scan_budget, index=None):
        self.parent, self.root, self.uid = parent, root, uid
        self.file_limit, self.count_limit, self.scan_budget = file_limit, count_limit, scan_budget
        self.index = SegmentIndex() if index is None else index
        if self.index.count:
            raise runtime_errors.CheckError("Job history needs a fresh segment index")
        self._start(os.dup(first))

    def _start(self, fd):
        try:
            info = os.fstat(fd)
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != self.uid or info.st_nlink != 1
                    or stat.S_IMODE(info.st_mode) != 0o600 or info.st_size > self.file_limit):
                raise runtime_errors.CheckError("Job record is not the intended account's bounded private regular file")
            if self.scan_budget is not None:
                if info.st_size > self.scan_budget:
                    raise runtime_errors.CheckError("Automatic history scan bound reached. Inspect this job explicitly.")
                self.scan_budget -= info.st_size
            self.index.append(info)
            self.count = 0
            self.file = os.fdopen(fd, "rb")
        except BaseException:
            os.close(fd)
            raise

    def readline(self, limit):
        raw = self.file.readline(limit)
        if raw:
            self.count += 1
            if self.count > self.count_limit:
                raise runtime_errors.CheckError("Job segment exceeds its record bound")
        return raw

    def advance(self, payload, job_id):
        index = self.index.count
        if (type(payload.get("next_segment")) is not int or payload["next_segment"] != index
                or payload.get("job_id") != job_id or self.file.read(1)):
            raise runtime_errors.CheckError("Job segment ordering or boundary differs")
        self.file.close()
        name = part_name(self.root, index)
        try:
            fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK, dir_fd=self.parent)
        except OSError as exc:
            raise runtime_errors.CheckError("Missing or invalid history segment %d" % index) from exc
        self._start(fd)

    def __enter__(self):
        return self

    def __exit__(self, kind, value, trace):
        self.file.close()
        if kind is None:
            self.index.verify(self.parent, self.root)
