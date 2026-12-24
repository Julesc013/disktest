"""Qualification of the optional filesystem tools on a new regular file.

No supplied path, block target, mount, repair or grading authority.
The images exist only during a private trial. See the kernel ext4 superblock table
https://www.kernel.org/doc/html/latest/filesystems/ext4/super.html and the
mke2fs(8) and e2fsck(8) manual pages.
"""
from dataclasses import dataclass
from hashlib import sha256
import os
import stat
from struct import unpack_from
import subprocess
from typing import Tuple
from uuid import UUID, uuid4

from .disposable import disposable_file
from .geometry import EXT4_CHILD_BYTES as _CHILD_SIZE

_CREATE = "/usr/sbin/mke2fs"
_CHECK = "/usr/sbin/e2fsck"
_SIZE = 16 << 20
_BLOCK_BYTES = 4096
_SUPERBLOCK_OFFSET = 1024
_SUPERBLOCK_BYTES = 1024
_FORMAT_LOG_BLOCK = (_BLOCK_BYTES // 1024).bit_length() - 1
_INSPECTION_BYTES = 1 << 20
_TOOL_TIMEOUT_SECONDS = 30


@dataclass(frozen=True)
class CheckedImage:
    size: int
    before: str
    digest: str


def validate(raw, identity, size):
    """Inspect only the 4096-byte block, extent-based trial format."""
    if (type(raw) is not bytes or len(raw) != _SUPERBLOCK_BYTES or type(identity) is not bytes
            or len(identity) != 16 or not any(identity) or type(size) is not int
            or size not in (_SIZE, _CHILD_SIZE)):
        raise ValueError("missing complete ext4 trial identity or superblock")

    def word(offset):
        return unpack_from("<I", raw, offset)[0]
    blocks = word(4) + (word(0x150) << 32)
    if (not word(0) or blocks*_BLOCK_BYTES != size or word(0x14) or word(0x18) != _FORMAT_LOG_BLOCK or not word(0x20)
            or unpack_from("<HH", raw, 0x38) != (0xef53, 1)
            or not word(0x60) & 0x40 or word(0x60) & 4 or raw[0x68:0x78] != identity):
        raise ValueError("unconfirmed format, extent, UUID or clean state")


def _invoke(tool, fd, identity):
    info = os.fstat(fd)
    if (not stat.S_ISREG(info.st_mode) or info.st_size not in (_SIZE, _CHILD_SIZE)
            or info.st_nlink != 1
            or info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o600):
        raise PermissionError("only the new private regular image is eligible")
    # Keep the file description, never resolve a name from the work order.
    target = "/proc/self/fd/%d" % fd
    if tool == _CREATE:
        if any(os.pread(fd, _BLOCK_BYTES, offset) != bytes(_BLOCK_BYTES) for offset in range(0, info.st_size, _BLOCK_BYTES)):
            raise PermissionError("not a fresh zero-filled image")
        args = [tool, "-q", "-F", "-t", "ext4", "-b", str(_BLOCK_BYTES), "-U", str(UUID(bytes=identity)),
                "-E", "nodiscard,lazy_itable_init=0,lazy_journal_init=0", target, str(info.st_size//_BLOCK_BYTES)]
    elif tool == _CHECK:
        args = [tool, "-f", "-n", target]
    else:
        raise ValueError("unknown filesystem tool")
    try:
        return subprocess.run(args, pass_fds=(fd,), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, env={"LC_ALL":"C", "PATH":"/usr/sbin:/usr/bin"},
                              timeout=_TOOL_TIMEOUT_SECONDS, start_new_session=True).returncode
    except subprocess.TimeoutExpired as exc:
        raise OSError("filesystem tool timed out") from exc


def _inspect(storage, identity, offset=0, size=None):
    size = storage.capacity if size is None else size
    validate(storage.read(offset+_SUPERBLOCK_OFFSET, _SUPERBLOCK_BYTES), identity, size)
    digest = sha256()
    for position in range(0, size, _INSPECTION_BYTES):
        digest.update(storage.read(offset+position, _INSPECTION_BYTES))
    return digest.hexdigest()


def _create(storage, identity):
    with storage._writer(0, storage.capacity) as (fd, _, arm, confirm):
        arm()
        status = _invoke(_CREATE, fd, identity)
        if type(status) is not int or status != 0:
            raise OSError("creation did not complete cleanly")
        os.fsync(fd)
        confirm()
    return _inspect(storage, identity)


class CheckerUnavailable(OSError):
    """No checker verdict and the extracted bytes still match the original."""


def _check(storage, identity, before):
    try:
        with storage.reader() as reader:
            status = _invoke(_CHECK, reader, identity)
    except OSError as exc:
        if _inspect(storage, identity) != before:
            raise OSError("extraction changed during the interrupted check") from exc
        raise CheckerUnavailable("read-only checker did not return a verdict") from exc
    after = _inspect(storage, identity)
    if type(status) is not int or status != 0 or before != after:
        raise OSError("the checker failed or the image changed")
    return CheckedImage(storage.capacity, before, after)


def _require_empty(storage, first):
    for delta in range(0, _CHILD_SIZE, _INSPECTION_BYTES):
        if storage.read(first+delta, _INSPECTION_BYTES) != bytes(_INSPECTION_BYTES):
            raise PermissionError("temporary child is not empty")


def _stage():
    """Only a separate blank file can receive the creation command."""
    identity = uuid4().bytes
    with disposable_file(_CHILD_SIZE) as source:
        digest = _create(source, identity)
        image = source.read(0, _CHILD_SIZE)
        if len(image) != _CHILD_SIZE or sha256(image).hexdigest() != digest:
            raise OSError("created image changed before transfer")
        return identity, digest, image


def _confirm(parent, first, identity, digest):
    if _inspect(parent, identity, first, _CHILD_SIZE) != digest:
        raise OSError("partition differs from the created filesystem")


def _verify_copy(parent, first, identity, digest):
    _confirm(parent, first, identity, digest)
    with disposable_file(_CHILD_SIZE) as extracted:
        for offset in range(0, _CHILD_SIZE, _INSPECTION_BYTES):
            extracted.write(offset, parent.read(first+offset, _INSPECTION_BYTES))
        if _inspect(extracted, identity) != digest:
            raise OSError("copied extent differs from the created filesystem")
        result = _check(extracted, identity, digest)
    _confirm(parent, first, identity, digest)
    return result


def exercise():
    """Compare every byte before and after a forced read-only check."""
    identity = uuid4().bytes
    with disposable_file(_SIZE) as storage:
        return _check(storage, identity, _create(storage, identity))


@dataclass(frozen=True)
class PartitionTrial:
    capacity: int
    span: Tuple[int, int]
    image: CheckedImage


def exercise_partition(logical):
    """Round-trip a private ext4 image through a bounded, freshly created GPT.

    Neither utility ever receives the parent. The checker sees only a second
    private file extracted from the observed extent. No input disk, mount,
    production owner or application proof participates in this trial.
    """
    from .model import Target
    from .records import metadata_sizes
    from .scratch import Reservation, _windows, matches
    from .topology import Block

    if type(logical) is not int or logical not in (512,4096):
        raise ValueError("unsupported trial geometry")
    first, tail = metadata_sizes(logical)
    end = first + _CHILD_SIZE
    capacity = end + tail
    identity = uuid4()
    target = Target("trial-"+identity.hex, 1, "fixture", "ssd", capacity//logical, logical,
                    pi=0, exclusive=True, ordinary=True, supported=True)
    reserved = Reservation(Block((8,1), 1, "private-child", False), (first//logical, end//logical))
    reserved.validate(target)
    windows = _windows(target, reserved, identity.hex)
    if tuple((pos,len(data)) for pos,data in windows)!=((end,tail),(0,first)):
        raise ValueError("GPT metadata would overlap the reserved extent")

    with disposable_file(capacity) as parent, disposable_file(_CHILD_SIZE) as source:
        def layout(labelled):
            if not matches(parent,logical,windows,labelled,reserved.span):
                raise OSError("private GPT and reserved partition disagree")

        layout(False)
        for offset, data in windows:
            parent.write(offset,data)
        layout(True)
        digest = _create(source, identity.bytes)
        layout(True)
        for offset in range(0,_CHILD_SIZE,_INSPECTION_BYTES):
            parent.write(first+offset,source.read(offset,_INSPECTION_BYTES))
        parent.barrier()
        layout(True)
        verified = _verify_copy(parent, first, identity.bytes, digest)
        layout(True)
        return PartitionTrial(capacity,(first,end),verified)
