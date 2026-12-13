"""Shared field capture fixtures. Test cases own the expected outcomes."""
import json
from pathlib import Path
from disktest import disk_health
from disktest import models


ROOT = Path(__file__).parents[1] / "fixtures" / "field_06"

CASES = ("ata_hdd_a", "ata_hdd_b", "scsi_hdd_pi", "ata_ssd_a", "ata_ssd_b")

def capture(case, label="initial"):
    return json.loads((ROOT / (case + "_" + label + ".json")).read_text())

def install_field(fixture, case):
    obj = capture(case)
    model = obj.get("model_name", obj.get("scsi_product"))
    logical = obj["logical_block_size"]
    physical = obj.get("physical_block_size", logical)
    fixture.size = obj["user_capacity"]["bytes"]
    fixture.smart = obj
    fixture.smart_status = obj["smartctl"]["exit_status"]
    fixture.nodes[0].update(size=fixture.size, model=model[:16] if case.startswith("ata") else model,
                           serial=obj["serial_number"], vendor=obj.get("scsi_vendor", "ATA"),
                           rev=obj.get("firmware_version", obj.get("scsi_revision")), tran="sas",
                           rota=obj["rotation_rate"] != 0, wwn=disk_health.smart_wwn(obj),
                           **{"log-sec": logical, "phy-sec": physical})
    fixture.write(fixture.base / "size", str(fixture.size // 512))
    fixture.write(fixture.base / "queue/logical_block_size", str(logical))
    fixture.write(fixture.base / "queue/physical_block_size", str(physical))
    old_run = fixture.runner.run
    def run(argv, **kwargs):
        if argv[0] == "sg_requests":
            fixture.runner.history.append(list(argv))
            return models.CommandResult(argv, 0, (ROOT / "scsi_hdd_pi_requestsense.txt").read_text())
        return old_run(argv, **kwargs)
    fixture.runner.run = run
