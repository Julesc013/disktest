"""Shared target tree fixtures. Test cases own the expected outcomes."""
import contextlib
import os
import stat
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock
from disktest import storage_state
from support.host_model import disk


class TargetTree:
    def __init__(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="disktest-target-state-")
        self.root = Path(self.temporary.name)
        self.proc = self.root / "proc"
        self.sys = self.root / "sys"
        self.node = self.sys / "devices/fake/block/TEST"
        self.node.mkdir(parents=True)
        self.proc.mkdir()
        self.device = disk(sys_path=str(self.node), path=str(self.root / "target"))
        self.put(self.node / "dev", self.device.major_minor)
        self.put(self.node / "diskseq", self.device.diskseq)
        self.put(self.node / "size", self.device.size // 512)
        self.put(self.node / "queue/logical_block_size", self.device.logical)
        self.put(self.node / "queue/physical_block_size", self.device.physical)
        (self.sys / "dev/block" / self.device.major_minor / "holders").mkdir(parents=True)
        self.put(self.proc / "swaps", "Filename\tType\tSize\tUsed\tPriority\n")

    @staticmethod
    def put(path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(str(text), encoding="utf-8")
        return path

    def child(self, number="240:1", name="TEST1"):
        path = self.node / name
        self.put(path / "partition", "1")
        self.put(path / "dev", number)
        (self.sys / "dev/block" / number / "holders").mkdir(parents=True)
        return path

    def process(self, pid=41001, mounts=None, namespace=None):
        path = self.proc / str(pid)
        (path / "fd").mkdir(parents=True)
        (path / "ns").mkdir()
        if namespace is None:
            self.put(path / "ns/mnt", "synthetic mount namespace")
        else:
            os.link(str(namespace), str(path / "ns/mnt"))
        self.put(path / "mountinfo", mounts if mounts is not None else self.mount("0:1", "/"))
        return path

    @staticmethod
    def mount(number, mountpoint="/mnt/target"):
        return "35 27 %s / %s rw,relatime - ext4 /dev/SYNTHETIC rw\n" % (number, mountpoint)

    def observe(self, **kwargs):
        return storage_state.collect_target_state(self.device, proc_root=str(self.proc), sys_root=str(self.sys), **kwargs)

    def close(self):
        self.temporary.cleanup()

@contextlib.contextmanager
def synthetic_path_stats(records):
    """Override only explicitly named fake records; real files retain real stat."""
    original = Path.stat
    def observe(path, *args, **kwargs):
        value = records.get(str(path))
        if isinstance(value, BaseException):
            raise value
        if value is not None:
            return value
        return original(path, *args, **kwargs)
    with mock.patch.object(Path, "stat", observe):
        yield

def block_record(number="240:0"):
    major, minor = map(int, number.split(":"))
    return SimpleNamespace(st_mode=stat.S_IFBLK | 0o600, st_rdev=os.makedev(major, minor))

def char_record(number="21:7"):
    major, minor = map(int, number.split(":"))
    return SimpleNamespace(st_mode=stat.S_IFCHR | 0o600, st_rdev=os.makedev(major, minor))

@contextlib.contextmanager
def synthetic_os_stats(records):
    original = os.stat
    original_path = Path.stat
    def observe(path, *args, **kwargs):
        value = records.get(str(path))
        if isinstance(value, BaseException):
            raise value
        if value is not None:
            return value
        return original(path, *args, **kwargs)
    def observe_path(path, *args, **kwargs):
        # Python 3.8 Path.stat uses a cached accessor rather than os.stat;
        # patch both public entry points so the fixture models the same facts.
        value = records.get(str(path))
        if isinstance(value, BaseException):
            raise value
        if value is not None:
            return value
        return original_path(path, *args, **kwargs)
    with mock.patch.object(os, "stat", observe), mock.patch.object(Path, "stat", observe_path):
        yield
