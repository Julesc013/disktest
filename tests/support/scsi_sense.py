"""Shared scsi sense fixtures. Test cases own the expected outcomes."""
import io
import json
from disktest import models
from disktest import terminal_ui


SENSE_FIXTURE_SERIAL = "SENSE-FIXTURE"


def sense_hex(data, ascii_column=False):
    lines = []
    for start in range(0, len(data), 16):
        row = bytes(data[start:start + 16])
        body = " ".join("%02x" % x for x in row[:8])
        if len(row) > 8:
            body += "  " + " ".join("%02x" % x for x in row[8:])
        text = " %02x     %s" % (start, body)
        if ascii_column:
            text = text.ljust(60) + "".join(chr(x) if 32 <= x <= 126 else "." for x in row)
        lines.append(text)
    return "\n".join(lines) + "\n"

def fixed_sense(key=0, asc=0, ascq=0):
    data = bytearray(18)
    data[0], data[2], data[7], data[12], data[13] = 0x70, key, 10, asc, ascq
    return data

def empty_scsi_json():
    return {"smartctl": {"exit_status": 0, "output": ["smartctl 7.4", "No Self-tests have been logged", ""]},
            "device": {"protocol": "SCSI", "type": "scsi"}, "smart_status": {"passed": True}}

def completed_scsi_json():
    obj = empty_scsi_json()
    obj["smartctl"]["output"] = ["smartctl 7.4", "SMART Self-test log", "1 Background short Completed"]
    obj["scsi_self_test_0"] = {"code": {"value": 1}, "result": {"value": 0},
                               "power_on_time": {"hours": 77}}
    return obj

class SmartSenseRunner:
    """Only serializes supplied objects; no native executable is dispatched."""
    simulated = True

    def __init__(self, obj=None, sense=None, code=0, missing=False):
        self.ui = terminal_ui.UI("never", io.StringIO())
        self.obj = empty_scsi_json() if obj is None else obj.copy()
        self.obj.setdefault("serial_number", SENSE_FIXTURE_SERIAL)
        self.sense = fixed_sense() if sense is None else sense
        self.code, self.missing, self.history = code, missing, []
        self.pass_fds = []
        self.resume_check = None
        self.tick_check = None

    def available(self, name):
        return not (self.missing and name == "sg_requests")

    def run(self, argv, **kwargs):
        self.history.append(list(argv))
        if argv[0] == "smartctl":
            return models.CommandResult(argv, self.code, json.dumps(self.obj))
        if argv[0] == "sg_requests":
            return models.CommandResult(argv, 0, sense_hex(self.sense))
        raise AssertionError("Unexpected fixture command: %r" % argv)

def install_sense_fixture(fixture, sense=None, missing=False):
    fixture.smart.update(empty_scsi_json())
    fixture.nodes[0]["tran"] = "sas"
    fixture.runner.available = lambda name: not (missing and name == "sg_requests")
    original = fixture.runner.run
    def run(argv, **kwargs):
        if argv[0] == "sg_requests":
            fixture.runner.history.append(list(argv))
            return fixture.runner.capture_fixture(models.CommandResult(argv, 0, sense_hex(fixed_sense() if sense is None else sense)))
        return original(argv, **kwargs)
    fixture.runner.run = run
