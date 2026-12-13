"""Shared scsi statistics fixtures. Test cases own the expected outcomes."""
import copy
import json
from pathlib import Path
from disktest import disk_health
from disktest import models


FIXTURE = Path(__file__).parents[1] / "fixtures" / "field_084" / "scsi_optional_statistics.json"

OPTIONAL = "Device does not support General statistics and performance logging"

def capture(kind="core", with_background=True):
    stored = json.loads(FIXTURE.read_text(encoding="utf-8"))
    obj = stored[kind]
    if kind == "core" and with_background:
        # RC9 deliberately asks for the background page alongside the core
        # report if it was observed on -x. This is a synthetic derivative of
        # the two frozen observations, NOT a newly captured hardware response.
        obj["scsi_background_scan"] = copy.deepcopy(stored["extended"]["scsi_background_scan"])
    return obj

def reply(obj, **flags):
    return models.CommandResult(obj["smartctl"]["argv"], obj["smartctl"]["exit_status"],
                            json.dumps(obj), **flags)

def parsed(obj):
    return disk_health.smart_response(reply(obj))

def device():
    obj = capture()
    return models.Device(obj["device"]["name"], kname="SYNTHETIC-SCSI-084",
        major_minor="240:84", diskseq="84", model=obj["scsi_product"],
        serial=obj["serial_number"], firmware=obj["scsi_revision"],
        vendor=obj["scsi_vendor"], wwn=obj["logical_unit_id"],
        protocol="scsi", smart_type="scsi", transport="sas", media="hdd",
        logical=obj["logical_block_size"], physical=obj["physical_block_size"],
        size=obj["user_capacity"]["bytes"])

def prepend_record(obj, kind=1, status=0):
    current = copy.deepcopy(obj)
    records = [obj["scsi_self_test_" + str(i)] for i in range(5)]
    for i, record in enumerate(records, 1):
        current["scsi_self_test_" + str(i)] = copy.deepcopy(record)
    current["scsi_self_test_0"] = {
        "code": {"value": kind}, "result": {"value": status},
        "power_on_time": {"hours": 46016},
    }
    return current
