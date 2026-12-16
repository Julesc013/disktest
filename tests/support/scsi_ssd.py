"""Synthetic selective SCSI SSD observation fixture; no native device access."""
from disktest import models
from support.scsi_smart import Queue
from support.scsi_statistics import capture, device, reply
from support.scsi_sense import fixed_sense, sense_hex


class SelectiveScsiSsdFixture:
    def target(self):
        d = device()
        d.media, d.rpm = "ssd", 0
        d.kernel_identity = {"serial": d.serial, "wwn": d.wwn}
        d.block_geometry = {"size": d.size, "logical": d.logical, "physical": d.physical, "ioctl_verified": True}
        return d

    def sample(self, counter=50):
        obj = capture("core")
        obj["rotation_rate"] = 0
        obj.pop("temperature", None)
        obj.pop("scsi_grown_defect_list", None)
        obj["scsi_error_counter_log"].pop("verify", None)
        ext = capture("extended")
        for key in ext:
            if key.startswith("scsi_sas_port_"):
                obj[key] = ext[key]
        obj["smartctl"]["output"] = [line for line in obj["smartctl"]["output"]
            if not line.strip().startswith(("Rotation Rate:", "Current Drive Temperature:", "Drive Trip Temperature:",
                                            "Elements in grown defect list:", "Non-medium error count:"))]
        obj["smartctl"]["output"] += ["Rotation Rate: Solid State Device", "Non-medium error count: %s" % counter]
        return obj

    def queue(self, samples, idle=True, page_status=0, verify=0, verify_sequence=None, log=None):
        class PageQueue(Queue):
            def run(inner, argv, **kwargs):
                if argv[0] == "sg_logs" or "--desc" in argv:
                    inner.history.append(list(argv))
                    status = 0
                    if "--page=0x10" in argv:
                        output = log.hex(" ")
                    elif "--desc" in argv and log is not None:
                        output = sense_hex(bytes.fromhex("72 00 00 00 00 00 00 12 02 06 00 00 80 00 00 00 03 02 00 00 80 04 00 00 00 00"))
                    elif "--desc" in argv:
                        output = sense_hex(bytes([0x72, 0, 0, 0, 0, 0, 0, 0])) if idle else sense_hex(data)
                    elif "--list" in argv:
                        output = "Supported log pages log page  [0x0]:\n" + "".join(
                            "  0x%02x        synthetic page\n" % page for page in (0,2,3,5,6,13,16,17,21,24))
                    elif "--page=0x05" in argv:
                        status = page_status
                        value = verify if verify_sequence is None else next(verify_sequence)
                        output = "Verify error counter log page  [0x5]\n  Total bytes processed = 100\n  Total uncorrected errors = %d\n" % value
                    elif "--page=0x0d" in argv:
                        output = "Temperature log page  [0xd]\n  Current temperature = 23 C\n  Reference temperature = 60 C\n"
                    else:
                        raise AssertionError(argv)
                    return inner.command_finished(models.CommandResult(argv, status, output), inner.command_started(argv))
                return super().run(argv, **kwargs)
        data = fixed_sense()
        data[15] = 0x80
        return PageQueue([reply(x) for x in samples], sense=models.CommandResult(["sg_requests"], 0, sense_hex(data)))

