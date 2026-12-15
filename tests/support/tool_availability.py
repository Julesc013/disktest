"""Shared tool availability fixtures. Test cases own the expected outcomes."""
import io
from unittest import mock
from disktest import command_runner
from disktest import constants
from disktest import execution_flow
from disktest import models
from disktest import terminal_ui


CORE_READ = {"dd", "smartctl", "lsblk"}

TOOLS = CORE_READ | {"blockdev", "fuser", "wipefs", "parted", "partprobe", "udevadm", "mkfs.ext4", "e2fsck", "fio",
                     "nvme", "sg_sync", "sg_start", "hdparm", "blkdiscard", "journalctl",
                     "sg_inq", "sg_readcap", "sg_logs", "sg_requests", "lspci"}

def device(protocol="ata", media="hdd", **changes):
    values = dict(path="/dev/nvme999n1" if protocol == "nvme" else "/dev/sdz",
                  kname="nvme999n1" if protocol == "nvme" else "sdz",
                  major_minor="259:999" if protocol == "nvme" else "8:240",
                  serial="FIXTURE-ONLY-0001", model="CAPABILITY TEST FIXTURE",
                  wwn="fixture-only-identity", protocol=protocol,
                  transport="pcie" if protocol == "nvme" else "sas" if protocol == "scsi" else "sata",
                  media=media, rpm=7200 if media == "hdd" else 0,
                  logical=512, physical=4096, size=4 * constants.GIB,
                  controller="/dev/nvme999" if protocol == "nvme" else "",
                  nsid=1 if protocol == "nvme" else 0,
                  sg="/dev/sg999" if protocol == "scsi" else "",
                  diskseq="999999", selftest_supported=True,
                  health={"passed": True, "temperature": 30})
    values.update(changes)
    return models.Device(**values)

def config(missing=(), **changes):
    values = dict(job_check="yes", allow_destructive=True, audited=True,
                  tool_snapshot={name: name not in missing for name in TOOLS},
                  self_test="both", recovery="auto")
    values.update(changes)
    return models.Config(**values)

class CapturedCommandMock(mock.Mock):
    """A synthetic adapter whose queued results enter the real capture boundary."""
    def __call__(self, *args, **kwargs):
        provenance = self._runner.command_started(args[0])
        result = super().__call__(*args, **kwargs)
        if isinstance(result, models.CommandResult):
            return self._runner.command_finished(result, provenance)
        return result

def execution(dev, cfg, missing=()):
    ui = terminal_ui.UI("never", io.StringIO())
    runner = command_runner.Runner(ui)
    runner.simulated = True
    runner.available = mock.Mock(side_effect=lambda name: name not in missing)
    runner.run = CapturedCommandMock()
    runner.run._runner = runner
    runner.run.side_effect = AssertionError("This test must not execute a native command")
    probe = mock.Mock()
    probe.discover.return_value = dev
    probe.last_smart = {}  # The topology-only stub never produced native health.
    probe.last_smart_limitations = []
    probe.last_smart_recovered = []
    probe.last_smart_query = {}
    probe.last_smart_result = None
    probe.last_sense_result = None
    ex = execution_flow.Execution(dev, cfg, runner, probe, ui)
    ex.gate = mock.Mock(return_value=dev)
    ex.target = mock.Mock(return_value="/SYNTHETIC-PINNED-TARGET")
    return ex, runner, probe
