"""Deny new opens of one held device set across names on a single Linux host.

Use only a lifetime-bound cgroup v2 device link. No pins, global default
changes, subprocesses or detach-by-name. This cannot revoke existing opens,
control a second host or arbitrate unrelated controller-management interfaces.
https://docs.kernel.org/admin-guide/cgroup-v2.html#device-controller
https://github.com/torvalds/linux/blob/v6.12/include/uapi/linux/bpf.h
https://github.com/libbpf/libbpf/blob/v1.5.0/src/bpf.h
"""
import ctypes as C
from functools import lru_cache
import os
from pathlib import Path
import struct
import sys

from .topology import _devnum

_BLOCK, _CHAR = 1, 2
_READ_WRITE = (2 | 4) << 16
_KIND = {"block":_BLOCK, "char":_CHAR}
_LOAD_WORD, _AND, _NOT_EQUAL, _TEST, _MOVE, _EXIT = 0x61,0x57,0x55,0x45,0xb7,0x95
_DEVICE_PROGRAM, _DEVICE_HOOK, _CGROUP_LINK = 15,6,3
_INITIAL_CGROUP_NS = 0xeffffffb
_HIERARCHY = Path("/sys/fs/cgroup")


def policy(scope):
    """Compile an immutable kernel device-number set, never executable input."""
    if type(scope) is not frozenset or not scope:
        raise ValueError("need the complete immutable station scope")
    for kind,number in scope:
        if (kind not in _KIND or not _devnum(number)
                or number[0] >= 1 << 12 or number[1] >= 1 << 20):
            raise ValueError("invalid Linux device number")
    program = bytearray()

    def emit(op, dst=0, arg=0, *, skip=0, src=0):
        program.extend(struct.pack("<BBhi",op,dst | src << 4,skip,arg))

    # Context r1. Read access_type, major and minor at offsets 0, 4, 8.
    # A creation event alone is harmless. The new name has the same numbers.
    emit(_LOAD_WORD,2,src=1)
    emit(_TEST,2,_READ_WRITE,skip=2)
    emit(_MOVE,0,1)
    emit(_EXIT)
    emit(_AND,2,0xffff)
    emit(_LOAD_WORD,3,src=1,skip=4)
    emit(_LOAD_WORD,4,src=1,skip=8)
    for kind,(major,minor) in sorted(scope):
        emit(_NOT_EQUAL,2,_KIND[kind],skip=4)
        emit(_NOT_EQUAL,3,major,skip=3)
        emit(_NOT_EQUAL,4,minor,skip=2)
        emit(_MOVE,0,0)
        emit(_EXIT)
    emit(_MOVE,0,1)
    emit(_EXIT)
    return bytes(program)


def _root():
    proc = Path("/proc/self")
    if (sys.byteorder != "little" or C.sizeof(C.c_void_p) != 8
            or (proc/"ns/cgroup").stat().st_ino != _INITIAL_CGROUP_NS):
        raise PermissionError("need the host cgroup namespace and 64-bit little-endian kernel ABI")
    fd = os.open(_HIERARCHY,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC)
    try:
        info = (proc/"fdinfo"/str(fd)).read_text().splitlines()
        mount, = [line.split()[1] for line in info if line.startswith("mnt_id:")]
        with (proc/"mountinfo").open(encoding="ascii",errors="surrogateescape") as source:
            row, = [line.split() for line in source if line.startswith(mount+" ")]
        if row[3:5] != ["/",str(_HIERARCHY)] or row[row.index("-")+1] != "cgroup2":
            raise PermissionError("device control requires the complete host cgroup v2 hierarchy")
        return fd
    except BaseException:
        os.close(fd)
        raise


@lru_cache(maxsize=1)
def _library():
    lib = C.CDLL("libbpf.so.1",use_errno=True)
    lib.bpf_prog_load.argtypes = (C.c_int,C.c_char_p,C.c_char_p,C.c_void_p,C.c_size_t,C.c_void_p)
    lib.bpf_link_create.argtypes = (C.c_int,C.c_int,C.c_int,C.c_void_p)
    lib.bpf_obj_get_info_by_fd.argtypes = (C.c_int,C.c_void_p,C.POINTER(C.c_uint))
    return lib


def _checked(result):
    if result < 0:
        raise OSError(-result,"kernel refused device access control")
    return result


def _fields(fd, pattern):
    data = C.create_string_buffer(struct.calcsize(pattern))
    size = C.c_uint(len(data))
    _checked(_library().bpf_obj_get_info_by_fd(fd,data,C.byref(size)))
    if size.value != len(data):
        raise PermissionError("incomplete device control response")
    return struct.unpack(pattern,data.raw)


def _attach(root, program):
    # libbpf's extensible options prefix ends after expected_attach_type.
    options = struct.pack("<Qii",16,0,_DEVICE_HOOK)
    lib = _library()
    fd = _checked(lib.bpf_prog_load(_DEVICE_PROGRAM,b"disktest",b"GPL",program,len(program)//8,options))
    try:
        kind,identity = _fields(fd,"<II")
        if kind != _DEVICE_PROGRAM or not identity:
            raise PermissionError("different device program")
        link = _checked(lib.bpf_link_create(fd,root,_DEVICE_HOOK,None))
        return link,identity
    finally:
        os.close(fd)


def _info(fd):
    # bpf_link_info type, id, prog_id, aligned union.cgroup and attach_type.
    return _fields(fd,"<III4xQI")


class _Link:
    def __init__(self, fd, expected):
        self.fd, self.expected = fd, expected

    def check(self):
        if os.get_inheritable(self.fd) or _info(self.fd) != self.expected:
            raise PermissionError("device access link changed or detached")


def protect(stack, scope):
    program = policy(scope)
    root = _root()
    try:
        link, program_id = _attach(root,program)
        stack.callback(os.close,link)
        target = os.fstat(root).st_ino
        identity = _info(link)[1]
        if not identity or not target:
            raise PermissionError("unbound device link")
        result = _Link(link,(_CGROUP_LINK,identity,program_id,target,_DEVICE_HOOK))
        result.check()
        return result
    finally:
        os.close(root)
