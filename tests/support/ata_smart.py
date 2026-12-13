"""Shared ata smart fixtures. Test cases own the expected outcomes."""
import copy
import dataclasses
import io
import json
from disktest import health_observation
from disktest import models
from disktest import terminal_ui


PATH = "/dev/sdz"

MODEL = "SYNTHETIC_5200_LONG_TEST_MODEL"

SERIAL = "SYNTHETIC-SMART-051"

CAUSE = "Read SCT Status failed: scsi error unsupported scsi opcode"

OPTIONAL_MESSAGES = (
    CAUSE,
    "Read SCT Status failed: scsi error unsupported field in scsi command",
    "Write SCT Data Table failed: scsi error unsupported scsi opcode",
    "Read SCT Data Table failed: scsi error unsupported field in scsi command",
    "Write SCT (Get) Error Recovery Control Command failed: scsi error unsupported scsi opcode",
    "SCT Data Table command not supported",
)

def evidence(status=0, diagnostics=()):
    return {
        "json_format_version": [1, 0],
        "smartctl": {
            "version": [7, 4], "exit_status": status,
            "output": ["smartctl 7.4 - SYNTHETIC TEST EVIDENCE", "",
                       "Device Model: " + MODEL, "Serial Number: " + SERIAL,
                       "SMART overall-health self-assessment test result: PASSED"] + list(diagnostics),
            "messages": [{"string": item, "severity": "error"} for item in diagnostics],
        },
        "device": {"name": PATH, "info_name": PATH, "type": "sat", "protocol": "ATA"},
        "model_name": MODEL, "serial_number": SERIAL, "firmware_version": "S051",
        "wwn": {"naa": 5, "oui": 0, "id": 1},
        "user_capacity": {"blocks": 131072, "bytes": 67108864},
        "logical_block_size": 512, "physical_block_size": 4096,
        "rotation_rate": 0,
        "smart_support": {"available": True, "enabled": True},
        "smart_status": {"passed": True},
        "temperature": {"current": 30},
        "ata_smart_attributes": {
            "revision": 16,
            "table": [{"id": ident, "raw": {"value": 0, "string": "0"}}
                      for ident in (5, 187, 197, 198, 199)],
        },
        "ata_smart_data": {
            "capabilities": {"self_tests_supported": True},
            "self_test": {"status": {"value": 0, "string": "Completed without error"}},
        },
        "ata_smart_error_log": {"extended": {"revision": 1, "count": 0, "table": []}},
        "ata_smart_self_test_log": {"extended": {"revision": 1, "count": 0, "table": []}},
    }

def result(obj=None, status=None, stderr="", **flags):
    obj = evidence() if obj is None else copy.deepcopy(obj)
    code = obj.get("smartctl", {}).get("exit_status", 0) if status is None else status
    return models.CommandResult(["smartctl", "--json=o", "-x", PATH], code,
                            json.dumps(obj), stderr, **flags)

def synthetic_device(**changes):
    values = dict(path=PATH, kname="sdz", major_minor="240:0", model=MODEL,
                  serial=SERIAL, wwn="0x5000000000000001", firmware="S051",
                  protocol="ata", transport="sas", media="ssd", rpm=0,
                  logical=512, physical=4096, size=67108864, diskseq="7",
                  smart_type="sat", selftest_supported=True,
                  health=health_observation.decode_health(evidence()))
    values.update(changes)
    return models.Device(**values)

class QueueRunner:
    """Run only queued fabricated smartctl replies; reject any other command."""
    def __init__(self, replies):
        self.ui = terminal_ui.UI("never", io.StringIO())
        self.simulated = True
        self.pass_fds = []
        self.replies = list(replies)
        self.history = []
        self.diagnostics = []

    def available(self, command):
        return True

    def run(self, argv, **kwargs):
        if not argv or argv[0] != "smartctl" or not self.replies:
            raise AssertionError("Unqueued native command: %r" % (argv,))
        self.history.append(list(argv))
        return dataclasses.replace(self.replies.pop(0), argv=list(argv))

    def remember_diagnostic(self, reply, reason=""):
        self.diagnostics.append((reply, reason))
