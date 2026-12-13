"""Shared linux probe fixtures. Test cases own the expected outcomes."""
import contextlib
import copy
import io
import json
import os
from pathlib import Path
import stat
import tempfile
import types
from unittest import mock
from disktest import command_runner
from disktest import linux_discovery
from disktest import value_parsing
from disktest import storage_state
from disktest import models
from disktest import terminal_ui


class FixtureRunner(command_runner.Runner):
    def __init__(self, fixture):
        super().__init__(terminal_ui.UI("never", io.StringIO()))
        self.fixture = fixture
        self.simulated = True

    def available(self, command):
        return True

    def run(self, argv, **kwargs):
        self.history.append(list(argv))
        return self.capture_fixture(self.reply(argv))

    def capture_fixture(self, result):
        return self.command_finished(result, self.command_started(result.argv))

    def reply(self, argv):
        if argv[0] == "blockdev" and argv[1:4] == ["--getss", "--getpbsz", "--getsize64"]:
            # Independent kernel-ioctl observation, distinct from lsblk/SMART.
            values = getattr(self.fixture, "ioctl_geometry", None)
            if values is None:
                def kernel_value(relative):
                    path = self.fixture.base / relative
                    return path.read_text().strip() if path.exists() else "unavailable"
                sectors = kernel_value("size")
                values = [kernel_value("queue/logical_block_size"),
                          kernel_value("queue/physical_block_size"),
                          str(int(sectors) * 512) if sectors.isdecimal() else sectors]
            return models.CommandResult(argv, getattr(self.fixture, "ioctl_status", 0), "\n".join(map(str, values)) + "\n",
                                    truncated=getattr(self.fixture, "ioctl_truncated", False))
        if argv[0] == "lsblk":
            return models.CommandResult(argv, 0, json.dumps({"blockdevices": self.fixture.nodes}))
        if argv[0] == "wipefs":
            return models.CommandResult(argv, self.fixture.signature_status,
                                    json.dumps({"signatures": self.fixture.signatures.get(argv[-1], [])}))
        if argv[0] == "fuser":
            return models.CommandResult(argv, 0 if self.fixture.users else 1, self.fixture.users)
        if argv[0] == "smartctl":
            return models.CommandResult(argv, self.fixture.smart_status, json.dumps(self.fixture.smart))
        raise AssertionError("Unexpected command in discovery fixture: %r" % argv)

class LinuxFixture:
    def __init__(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="disktest-probe-")
        self.root = Path(self.temporary.name)
        self.base = self.root / "sys/devices/pci0000:00/0000:00:01.0/host0/target0:0:0/0:0:0:0/block/sdz"
        self.base.mkdir(parents=True)
        self.mapping = {"/sys/dev/block/240:0": str(self.base)}
        self.node_numbers = {"/dev/sdz": (240, 0)}
        self.regular_numbers = {}
        self.size = 64 * 2**20
        self.nodes = [{"name": "/dev/sdz", "kname": "/dev/sdz", "maj:min": "240:0", "type": "disk",
                       "size": self.size, "model": "Model A", "serial": "SNA", "vendor": "TEST", "rev": "1",
                       "tran": "sata", "rota": True, "ro": False, "log-sec": 512, "phy-sec": 4096,
                       "mountpoints": [None], "wwn": "0x5000000000000001", "pkname": None, "fstype": None}]
        self.signatures = {}
        self.signature_status = 0
        self.users = ""
        self.smart_status = 0
        self.smart = {"device": {"protocol": "ATA", "type": "ata"}, "model_name": "Model A",
                      "serial_number": "SNA", "vendor": "TEST", "rotation_rate": 7200,
                      "logical_block_size": 512, "physical_block_size": 4096,
                      "user_capacity": {"bytes": self.size}, "smart_status": {"passed": True},
                      "ata_smart_attributes": {"table": [{"id": 199, "raw": {"value": 0}}]},
                      "ata_smart_data": {"capabilities": {"self_tests_supported": True},
                                         "self_test": {"status": {"value": 0}}}}
        for name, value in (("dev", "240:0"), ("diskseq", "7"), ("size", str(self.size // 512)),
                            ("queue/zoned", "none"), ("queue/logical_block_size", "512"),
                            ("queue/physical_block_size", "4096"), ("device/type", "0")):
            self.write(self.base / name, value)
        (self.base / "holders").mkdir()
        self.write(self.root / "proc/swaps", "Filename Type Size Used Priority\n")
        self.write(self.root / "proc/7/ns/mnt", "fixture-namespace")
        self.write(self.root / "proc/7/mountinfo", "1 0 8:1 / / rw - ext4 /dev/host rw\n")
        self.runner = FixtureRunner(self)
        self.probe = linux_discovery.Probe(self.runner)
        self.original_realpath = os.path.realpath
        self.original_stat = os.stat
        self.stack = contextlib.ExitStack()

    @staticmethod
    def write(path, contents):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(contents)

    def path(self, *parts):
        candidate = Path(*parts)
        text = str(candidate)
        if text == "/sys" or text.startswith("/sys/") or text == "/proc" or text.startswith("/proc/"):
            return self.root / text.lstrip("/")
        return candidate

    def realpath(self, path, *args, **kwargs):
        text = str(path)
        if text in self.mapping:
            return self.mapping[text]
        if text in self.node_numbers:
            return text
        return self.original_realpath(path, *args, **kwargs)

    def stat(self, path, *args, **kwargs):
        text = str(path)
        if text in self.node_numbers:
            major, minor = self.node_numbers[text]
            return types.SimpleNamespace(st_mode=stat.S_IFBLK | 0o660, st_rdev=os.makedev(major, minor))
        if text in self.regular_numbers:
            major, minor = self.regular_numbers[text]
            return types.SimpleNamespace(st_mode=stat.S_IFREG | 0o600, st_dev=os.makedev(major, minor), st_rdev=0)
        if text.startswith("/dev/"):
            raise AssertionError("Fixture refused an unmapped device stat: " + text)
        return self.original_stat(path, *args, **kwargs)

    def add_partition(self, mounted=False, signature=None):
        child = copy.deepcopy(self.nodes[0])
        child.update(name="/dev/sdz1", kname="/dev/sdz1", **{"maj:min": "240:1", "type": "part",
                     "size": 32 * 2**20, "mountpoints": ["/mnt"] if mounted else [None], "pkname": "/dev/sdz"})
        self.nodes[0]["children"] = [child]
        childbase = self.base / "sdz1"
        (childbase / "holders").mkdir(parents=True)
        self.write(childbase / "start", "2048")
        self.write(childbase / "dev", "240:1")
        self.write(childbase / "partition", "1")
        self.mapping["/sys/dev/block/240:1"] = str(childbase)
        self.node_numbers["/dev/sdz1"] = (240, 1)
        if signature:
            self.signatures["/dev/sdz1"] = [{"type": signature}]

    def __enter__(self):
        for owner in (linux_discovery, value_parsing, storage_state):
            self.stack.enter_context(mock.patch.object(owner, "Path", side_effect=self.path))
        self.stack.enter_context(mock.patch.object(os.path, "realpath", side_effect=self.realpath))
        self.stack.enter_context(mock.patch.object(os, "stat", side_effect=self.stat))
        return self

    def __exit__(self, *args):
        self.stack.close()
        self.temporary.cleanup()
