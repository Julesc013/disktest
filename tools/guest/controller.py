"""Build-time edits to a private Debian QEMU 10.0 source tree.

Use the configured target port on the virtual SAS fabric and teach just the
fixture LUN to answer current LOG SENSE. Keep QEMU's DMA, sense handling,
residuals, block commands and the Linux driver and application unchanged.
"""
from pathlib import Path
from shutil import copyfile


def replace_once(body, old, new):
    if body.count(old)!=1:
        raise ValueError("Unexpected QEMU source at "+old)
    return body.replace(old,new)


def configure(root):
    disk = root/"hw/scsi/scsi-disk.c"
    config = root/"hw/scsi/mptconfig.c"
    if not (root/"VERSION").read_text().strip().startswith("10.0."):
        raise ValueError("Review the controller against this QEMU revision")
    sas = config.read_text()
    if sas.count("dev->wwn")!=3:
        raise ValueError("Unexpected MPT address fields")
    sas = sas.replace("dev->wwn","(dev->port_wwn ? dev->port_wwn : dev->wwn)")
    s = disk.read_text()
    start = "static int32_t scsi_disk_emulate_command(SCSIRequest *req, uint8_t *buf)"
    s = replace_once(s,start,'#include "guest-target.h"\n\n'+start)
    anchor = "    case INQUIRY:\n        buflen = scsi_disk_emulate_inquiry(req, outbuf);"
    s = replace_once(s,anchor,"""    case LOG_SENSE:
        if (s->qdev.wwn != UINT64_C(0x5000000000000031) ||
            s->qdev.port_wwn != UINT64_C(0x5000000000000041)) {
            scsi_check_condition(r, SENSE_CODE(INVALID_OPCODE));
            return 0;
        }
        buflen = guest_sas_log(req->cmd.buf, outbuf);
        if (buflen < 0) {
            goto illegal_request;
        }
        r->buflen = buflen;
        break;
"""+anchor)
    # The stock emulator transmits the entire allocation for REQUEST SENSE,
    # even when it constructed only 18 bytes. Report the genuine residual.
    anchor = """        break;
    case MECHANISM_STATUS:
        buflen = scsi_emulate_mechanism_status(s, outbuf);"""
    s = replace_once(s,anchor,"        r->buflen = buflen;\n"+anchor)
    copyfile(Path(__file__).with_name("target.h"),disk.with_name("guest-target.h"))
    config.write_text(sas)
    disk.write_text(s)


if __name__=="__main__":
    configure(Path.cwd())
