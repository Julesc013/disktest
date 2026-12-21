"""Qualification of the optional filesystem tools on a new regular file.

No supplied path, block target, mount, repair, live session or grading authority.
The image exists only during exercise(). See the kernel ext4 superblock table
https://www.kernel.org/doc/html/latest/filesystems/ext4/super.html and the
mke2fs(8) and e2fsck(8) manual pages.
"""
from dataclasses import dataclass
from hashlib import sha256
import os
import stat
from struct import unpack_from
import subprocess
from uuid import UUID, uuid4

from .disposable import disposable_file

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
            or len(identity) != 16 or not any(identity) or type(size) is not int or size != _SIZE):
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
    if (not stat.S_ISREG(info.st_mode) or info.st_size != _SIZE or info.st_nlink != 1
            or info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o600):
        raise PermissionError("only the new private regular image is eligible")
    # Keep the file description, never resolve a name from the work order.
    target = "/proc/self/fd/%d" % fd
    if tool == _CREATE:
        if any(os.pread(fd, _BLOCK_BYTES, offset) != bytes(_BLOCK_BYTES) for offset in range(0, _SIZE, _BLOCK_BYTES)):
            raise PermissionError("not a fresh zero-filled image")
        args = [tool, "-q", "-F", "-t", "ext4", "-b", str(_BLOCK_BYTES), "-U", str(UUID(bytes=identity)),
                "-E", "nodiscard,lazy_itable_init=0,lazy_journal_init=0", target, str(_SIZE//_BLOCK_BYTES)]
    elif tool == _CHECK:
        args = [tool, "-f", "-n", target]
    else:
        raise ValueError("unknown filesystem tool")
    return subprocess.run(args, pass_fds=(fd,), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL, env={"LC_ALL":"C", "PATH":"/usr/sbin:/usr/bin"},
                          timeout=_TOOL_TIMEOUT_SECONDS, start_new_session=True).returncode


def _inspect(storage, identity):
    validate(storage.read(_SUPERBLOCK_OFFSET, _SUPERBLOCK_BYTES), identity, storage.capacity)
    digest = sha256()
    for offset in range(0, storage.capacity, _INSPECTION_BYTES):
        digest.update(storage.read(offset, _INSPECTION_BYTES))
    return digest.hexdigest()


def exercise():
    """Compare every byte before and after a forced read-only check."""
    identity = uuid4().bytes
    with disposable_file(_SIZE) as storage:
        with storage._writer(0, _SIZE) as (fd, _, arm, confirm):
            arm()
            if _invoke(_CREATE, fd, identity):
                raise OSError("creation did not complete cleanly")
            os.fsync(fd)
            confirm()
        before = _inspect(storage, identity)
        with storage.reader() as reader:
            status = _invoke(_CHECK, reader, identity)
        after = _inspect(storage, identity)
        if status or before != after:
            raise OSError("the checker failed or the image changed")
        return CheckedImage(_SIZE, before, after)
