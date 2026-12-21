"""Closed diagnostic files only. Independent, checksummed frames with bounded decode."""
import ctypes as c
import gzip
from hashlib import sha256
import os
import time

from .evidence import _check_file

FRAME = 512 * 1024
ZSTD_LEVEL = 3
GZIP_LEVEL = 6
CLOSE_SECONDS = 30
_SUFFIXES = (".zst", ".gz")
_CREATE = os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW


class Zstd:
    """Use libzstd's public one-shot API. No executable lookup or worker threads."""
    suffix = ".zst"
    # Public ZSTD_cParameter values in zstd.h.
    _LEVEL = 100
    _CHECKSUM = 201

    def __init__(self):
        library = c.CDLL("libzstd.so.1")
        size, ptr = c.c_size_t, c.c_void_p

        def api(name, result, *args):
            function = getattr(library, "ZSTD_" + name)
            function.restype, function.argtypes = result, args
            return function

        self.create = api("createCCtx", ptr)
        self.free = api("freeCCtx", size, ptr)
        self.configure = api("CCtx_setParameter", size, ptr, c.c_int, c.c_int)
        self.encode = api("compress2", size, ptr, ptr, size, ptr, size)
        self.decode = api("decompress", size, ptr, size, ptr, size)
        self.extent = api("findFrameCompressedSize", size, ptr, size)
        self.failed = api("isError", c.c_uint, size)
        self.bound = api("compressBound", size, size)(FRAME)

    def checked(self, size):
        if self.failed(size):
            raise ValueError("Zstandard frame failed")
        return size

    def compress(self, data):
        output = c.create_string_buffer(self.bound)
        context = self.create()
        if not context:
            raise MemoryError("cannot allocate Zstandard context")
        try:
            self.checked(self.configure(context, self._LEVEL, ZSTD_LEVEL))
            self.checked(self.configure(context, self._CHECKSUM, 1))
            length = self.checked(self.encode(context, output, self.bound, data, len(data)))
            return output.raw[:length]
        finally:
            self.free(context)

    def read(self, source):
        output = c.create_string_buffer(FRAME)
        while True:
            data = source.read(self.bound)
            if not data:
                break
            size = self.checked(self.extent(data, len(data)))
            length = self.checked(self.decode(output, FRAME, data, size))
            if not length:
                raise ValueError("empty Zstandard frame")
            yield output.raw[:length]
            source.seek(size - len(data), os.SEEK_CUR)


class Gzip:
    suffix = ".gz"

    @staticmethod
    def compress(data):
        return gzip.compress(data, compresslevel=GZIP_LEVEL, mtime=0)

    @staticmethod
    def read(source):
        with gzip.GzipFile(fileobj=source, mode="rb") as body:
            yield from iter(lambda: body.read(FRAME), b"")


def preferred():
    try:
        return Zstd()
    except (OSError, AttributeError):
        return Gzip()


def _fingerprint(chunks, deadline, write=None):
    size = 0
    digest = sha256()
    for block in chunks:
        if time.monotonic() > deadline:
            raise TimeoutError("diagnostic compression deadline")
        digest.update(block)
        size += len(block)
        if write:
            write(block)
    if not size:
        raise ValueError("empty diagnostic")
    return size, digest.digest()


def _stat(root, name):
    try:
        return os.stat(name, dir_fd=root, follow_symlinks=False)
    except FileNotFoundError:
        return None


def _same(root, name, expected):
    current = _stat(root, name)
    if current is None or not os.path.samestat(current, expected):
        raise ValueError("diagnostic path changed")
    _check_file(current)
    return current


def _snapshot(info):
    return info.st_size, info.st_mtime_ns, info.st_ctime_ns


def seal(root, name, raw, blocks, *, witness=None):
    """Caller holds the raw flock until both publication and cleanup finish."""
    start = os.fstat(raw.fileno())
    _same(root, name, start)
    deadline = time.monotonic() + CLOSE_SECONDS
    final = [name + ext for ext in _SUFFIXES if _stat(root, name + ext) is not None]
    if len(final) > 1:
        raise FileExistsError("conflicting diagnostic archives")
    codec = (Zstd() if final[0].endswith(".zst") else Gzip()) if final else preferred()
    target = name + codec.suffix
    # The staging name is reserved for this particular source inode. A crash
    # can leave either a partial encoder output or both links to a sealed file.
    stage = ".%s.%x.part" % (name, start.st_ino)
    leftover = _stat(root, stage)
    if leftover is not None:
        if not (final and leftover.st_nlink == 2 and os.path.samestat(leftover, _stat(root, target))):
            _check_file(leftover)
        os.unlink(stage, dir_fd=root)
    if final:
        fd = os.open(target, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=root)
    else:
        fd = os.open(stage, _CREATE, 0o600, dir_fd=root)
    with os.fdopen(fd, "rb" if final else "w+b") as output:
        info = os.fstat(fd)
        _check_file(info)
        try:
            def encode(block):
                packed = codec.compress(block)
                if output.write(packed) != len(packed):
                    raise OSError("short compressed write")

            expected = _fingerprint(blocks(raw), deadline, None if final else encode)
            if witness is not None and expected != witness:
                raise ValueError("damaged diagnostic source")
            output.flush()
            os.fsync(fd)
            output.seek(0)
            sealed = os.fstat(fd)
            if expected != _fingerprint(codec.read(output), deadline):
                raise ValueError("diagnostic verification failed")
            if not final:
                _same(root, stage, sealed)
                os.link(stage, target, src_dir_fd=root, dst_dir_fd=root, follow_symlinks=False)
                os.unlink(stage, dir_fd=root)
            os.fsync(root)
            published = _same(root, target, sealed)
            if (published.st_size, published.st_mtime_ns) != (sealed.st_size, sealed.st_mtime_ns):
                raise ValueError("archive changed during verification")
            if _snapshot(_same(root, name, start)) != _snapshot(start):
                raise ValueError("diagnostic changed during compression")
            os.unlink(name, dir_fd=root)
            os.fsync(root)
            return target
        finally:
            if not final:
                current = _stat(root, stage)
                if current is not None and os.path.samestat(current, info):
                    os.unlink(stage, dir_fd=root)
