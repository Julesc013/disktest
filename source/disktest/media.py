"""Checked offsets, exact byte receipts and descriptor-scoped persistence."""
import fcntl
import mmap
import os
import stat

from . import device
from .model import Unsafe
from .output import magnitude
from .command import ready

BLOCK_BYTES = 4 * 1024 * 1024


def check_range(target, span):
    start, end = span
    if not (target.allowed[0] <= start < end <= target.allowed[1]):
        raise Unsafe("Range outside approved target")
    if start % target.device.logical_bytes or end % target.device.logical_bytes:
        raise Unsafe("Unaligned transfer")


def read_back(fd, offset, count):
    """Request uncached block-device readback. Fail explicitly if unavailable."""
    if stat.S_ISREG(os.fstat(fd).st_mode):
        os.posix_fadvise(fd, offset, count, os.POSIX_FADV_DONTNEED)
        return os.pread(fd, count, offset)
    flags = fcntl.fcntl(fd, fcntl.F_GETFL)
    with mmap.mmap(-1, count) as page:
        fcntl.fcntl(fd, fcntl.F_SETFL, flags | os.O_DIRECT)
        try:
            length = os.preadv(fd, [page], offset)
            return page[:length]
        finally:
            fcntl.fcntl(fd, fcntl.F_SETFL, flags)


def persist(target, commands):
    commands.blocking("Flush the selected device", os.fsync, target.fd, effect="target-flush")


def sample(target, span, commands):
    check_range(target, span)
    start, end = span
    payload = os.urandom(end - start)
    commands.log.require_debug()
    if not ready(commands, device.recheck, target):
        return False
    count = commands.blocking(f"Write {len(payload):,} sample bytes at {start:,}",
                              os.pwrite, target.fd, payload, start, writes=True, effect="sample-write")
    persist(target, commands)
    if count != len(payload):
        raise OSError(f"Short sample write at {start}: {count} bytes")
    if not ready(commands, device.recheck, target):
        return False
    observed = commands.blocking("Read back the sample", read_back, target.fd, start, count,
                                 effect="sample-read")
    if len(observed) != count:
        raise OSError(f"Short sample read: {len(observed)} of {count}")
    if observed != payload:
        raise Unsafe("Sample comparison mismatch — investigate storage path")
    commands.log.say(f"  Verified   [{start:,}, {end:,})", "ok")
    return True


def dd_options(count):
    return (f"bs={BLOCK_BYTES}", "iflag=fullblock,count_bytes", f"count={count}", "status=progress")


def transfer(target, span, mode, commands):
    """The parent and dd share an open file description, including its offset."""
    check_range(target, span)
    start, end = span
    writing = mode == "zero"
    if not writing and mode != "read":
        raise Unsafe("Invalid mode")
    os.lseek(target.fd, start, os.SEEK_SET)
    args = ("dd", *dd_options(end-start))
    path = target.device.path
    if writing:
        args += ("if=/dev/zero",)
        streams = {"stdout": target.fd, "description": f"  > {path} (held fd at {start})"}
    else:
        args += ("of=/dev/null",)
        streams = {"stdin": target.fd, "description": f"  < {path} (held fd at {start})"}
    reply = commands.run(args, interruptible=True, progress=end-start, **streams)
    offset = os.lseek(target.fd, 0, os.SEEK_CUR)
    if not start <= offset <= end or offset % target.device.logical_bytes:
        raise Unsafe(f"Uncertain transfer position {offset}")
    if writing and offset > start:
        persist(target, commands)
    commands.log.record("settled", extent=(start, offset), status=reply.code,
                        flush="returned" if writing and offset > start else "not required",
                        cancelled=reply.cancelled)
    commands.log.say(f"  {'Persisted' if writing else 'Read'}   {offset-start:,} of {end-start:,} bytes "
                     f"({magnitude(end-start)} requested)")
    return offset, reply
