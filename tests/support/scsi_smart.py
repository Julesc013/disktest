"""Shared scsi smart fixtures. Test cases own the expected outcomes."""
import dataclasses
import io
import json
from disktest import command_runner
from disktest import disk_health
from disktest import models
from disktest import terminal_ui
from support.field_capture import capture, ROOT


SCSI_CAUSES = (
    "scsiPrintBackgroundResults: Failed [unsupported scsi opcode]",
    "scsiPrintGStatsPerf: Failed [unsupported field in scsi command]",
    "scsiPrintSasPhy Log Sense Failed [unsupported scsi opcode]",
)

def scsi(status=0, diagnostics=()):
    obj = capture("scsi_hdd_pi")
    obj["smartctl"]["exit_status"] = status
    obj["smartctl"]["output"] += list(diagnostics)
    obj["smartctl"]["messages"] = [{"string": item, "severity": "error"} for item in diagnostics]
    return obj

def reply(obj=None, **flags):
    obj = scsi() if obj is None else obj
    return models.CommandResult(["smartctl", "--json=o", "-x", "/dev/sdz"],
                            obj["smartctl"]["exit_status"], json.dumps(obj), **flags)

def parsed(obj):
    return disk_health.smart_response(reply(obj))

def device(**changes):
    obj = scsi()
    fields = dict(path="/dev/sdz", kname="sdz", major_minor="240:0", diskseq="7",
                  model=obj["scsi_product"], serial=obj["serial_number"],
                  firmware=obj["scsi_revision"], vendor=obj["scsi_vendor"],
                  wwn=obj["logical_unit_id"], protocol="scsi", transport="sas", media="hdd",
                  logical=4096, physical=4096, size=obj["user_capacity"]["bytes"],
                  smart_type="scsi")
    fields.update(changes)
    return models.Device(**fields)

class Queue(command_runner.Runner):
    def __init__(self, replies, sense=None):
        super().__init__(terminal_ui.UI("never", io.StringIO()))
        self.simulated = True
        self.pass_fds, self.history, self.diagnostics = [], [], []
        self.replies = list(replies)
        self.sense = sense or models.CommandResult(["sg_requests"], 0,
            (ROOT / "scsi_hdd_pi_requestsense.txt").read_text())

    def available(self, name):
        return True

    def run(self, argv, **kwargs):
        self.history.append(list(argv))
        provenance = self.command_started(argv)
        if argv[0] == "sg_requests":
            return self.command_finished(dataclasses.replace(self.sense, argv=list(argv)), provenance)
        if argv[0] != "smartctl" or not self.replies:
            raise AssertionError("Unexpected command: %r" % argv)
        return self.command_finished(dataclasses.replace(self.replies.pop(0), argv=list(argv)), provenance)

    def remember_diagnostic(self, value, reason=""):
        self.diagnostics.append((value, reason))
