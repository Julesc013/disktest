"""Build-time edits to a private Debian QEMU 10.0 source tree.

Use the configured target port on the virtual SAS fabric and teach just the
fixture LUN to answer LOG SENSE and Phy Control and Discover. Exercise a late
protection change, firmware diagnostics and fixed SAT command replies.
Preserve ATA return descriptors across autosense. Leave QEMU's DMA, block
I/O, Linux driver and the application unchanged.
"""
from pathlib import Path
from shutil import copyfile


def replace_once(body, old, new):
    if body.count(old)!=1:
        raise ValueError("Unexpected QEMU source at "+old)
    return body.replace(old,new)


def ata_responses(bad):
    """One fictional 32 MiB SATA HDD with 512-byte sectors. No application imports."""
    def words(text, width):
        raw = text.encode("ascii").ljust(width)
        return bytes(raw[i ^ 1] for i in range(width))

    def sector(raw):
        raw[-1] = -sum(raw) & 255
        return bytes(raw)

    identify = bytearray(512)
    identify[20:40] = words("DTGUEST01",20)
    identify[46:54] = words("AB12E007",8)
    identify[54:94] = words("Example HDD ABCD-V123",40)
    for i,value in ((0,0x40),(82,1),(83,0x4400),(84,0x4120),(85,1),(101,1),
                    (106,0x4000),(108,0x5000),(111,0x31),(217,7200)):
        identify[2*i:2*i+2] = value.to_bytes(2,"little")
    identify[510] = 0xa5
    smart = bytearray(512)
    smart[0] = 1
    registers = bytearray.fromhex("7201001d0000000e090c000000000000004f00c20050")
    if bad:
        registers[19] = 0x2c  # Neither a healthy nor a threshold-exceeded register pair.
    replies = {
        bytes.fromhex("85080e0000000100000000000000ec00"): sector(identify),
        bytes.fromhex("85080e00d000010000004f00c200b000"): sector(smart),
        bytes.fromhex("85062000da00000000004f00c200b000"): bytes(registers),
    }
    for number, counters in ((1,((8,5),(24,123))),(3,((32,0),(56,0))),(4,((8,0),)),(6,((24,0),))):
        page = bytearray(512)
        page[0],page[2] = (3 if number==1 else 1),number
        for offset,total in counters:
            page[offset:offset+8] = ((3 << 62) | total).to_bytes(8,"little")
        replies[bytes.fromhex("85090e00000001000400%02x0000002f00" % number)] = bytes(page)
    return replies


def ata_fixture():
    """Generate a fixed target reply table, never a host pass-through."""
    def array(data):
        return "{" + ",".join("[%d]=%d"%(n,b) for n,b in enumerate(data) if b) + "}"

    clean, broken = ata_responses(False), ata_responses(True)
    status, = (c for c in clean if clean[c]!=broken[c])
    packets = ",\n".join("{%s,%s}"%(array(cdb),array(body))
                           for cdb,body in clean.items() if cdb!=status)
    return """
static int guest_ata(const uint8_t *cdb, uint8_t *data, size_t size, uint8_t *sense)
{
    static const uint8_t status[16] = %s;
    static const uint8_t registers[2][22] = { %s, %s };
    static const struct {
        uint8_t command[16];
        uint8_t response[512];
    } packets[] = {
        %s
    };

    if (!guest_profile("ordersat") && !guest_profile("ordersatbad")) {
        return -1;
    }
    guest_probed = true;
    if (!size && !memcmp(cdb, status, sizeof(status))) {
        memcpy(sense, registers[guest_profile("ordersatbad") ? 1 : 0], 22);
        return 0;
    }
    for (size_t i = 0; i < ARRAY_SIZE(packets); i++) {
        if (size == 512 && !memcmp(cdb, packets[i].command, 16)) {
            memcpy(data, packets[i].response, 512);
            return 512;
        }
    }
    return -1;
}
""" % (array(status),array(clean[status]),array(broken[status]),packets)


def configure(root):
    disk = root/"hw/scsi/scsi-disk.c"
    config = root/"hw/scsi/mptconfig.c"
    if not (root/"VERSION").read_text().strip().startswith("10.0."):
        raise ValueError("Review the controller against this QEMU revision")
    sas = config.read_text()
    if sas.count("dev->wwn")!=3:
        raise ValueError("Unexpected MPT address fields")
    sas = sas.replace("dev->wwn","(dev->port_wwn ? dev->port_wwn : dev->wwn)")
    # Linux mptsas_probe_hba_phys resolves the controller and attached device
    # through separate SAS Device Page 0 handles. Stock QEMU reuses the latter.
    sas = replace_once(sas, "                 dev_handle,\n                 dev_handle,",
                       "                 dev_handle,\n                 phy_handle,")
    sas = replace_once(sas, "dev_handle, s->sas_addr, dev_handle, i,",
                       "phy_handle, s->sas_addr, dev_handle, i,")
    header = "size_t mptsas_config_sas_device_0(MPTSASState *s, uint8_t **data, int address)\n{"
    sas = replace_once(sas,header,header+"""
    uint32_t form = (uint32_t)address >> MPI_SAS_PHY_PGAD_FORM_SHIFT;
    int handle = address & MPI_SAS_DEVICE_PGAD_H_HANDLE_MASK;

    if (form == MPI_SAS_DEVICE_PGAD_FORM_HANDLE &&
        handle > 0 && handle <= MPTSAS_NUM_PORTS) {
        /* The initiator is an end device with the SSP initiator bit. */
        return MPTSAS_CONFIG_PACK_EXT(0, MPI_CONFIG_EXTPAGETYPE_SAS_DEVICE, 0x05,
                                      "*w*wqwbbwbblwb*b",
                                      s->sas_addr, 0, handle - 1,
                                      MPI_SAS_DEVICE0_ASTATUS_NO_ERRORS,
                                      handle, handle - 1, 0,
                                      MPI_SAS_DEVICE_INFO_END_DEVICE | 0x40,
                                      MPI_SAS_DEVICE0_FLAGS_DEVICE_PRESENT,
                                      handle - 1);
    }
""")
    # MPI SAS Device Info, SATA_DEVICE (0x80) in the attachment and
    # controller pages. The neighbour stays SSP even in the mixed guest.
    target = "MPI_SAS_DEVICE_INFO_END_DEVICE | MPI_SAS_DEVICE_INFO_SSP_TARGET"
    if sas.count(target)!=3:
        raise ValueError("Unexpected MPT device type fields")
    sas = sas.replace(target, "MPI_SAS_DEVICE_INFO_END_DEVICE | guest_protocol(dev)")
    anchor = "#define MPI_SAS_DEVICE_INFO_SSP_TARGET                0x00000400"
    sas = replace_once(sas,anchor,anchor+"""
static uint32_t guest_protocol(const SCSIDevice *dev)
{
    const char *mode = getenv("DISKTEST_GUEST_PROFILE");

    if (dev->wwn == UINT64_C(0x5000000000000031) && mode &&
        (!strcmp(mode, "ordersat") || !strcmp(mode, "ordersatbad"))) {
        return 0x80;
    }
    return MPI_SAS_DEVICE_INFO_SSP_TARGET;
}
""")
    # Stock autosense forces fixed format and loses the ATA registers.
    # Preserve descriptor sense only for an ATA pass-through response.
    bus = root/"hw/scsi/scsi-bus.c"
    anchor = "ret = scsi_convert_sense(req->sense, req->sense_len, buf, len, true);"
    sense = replace_once(bus.read_text(),anchor,"""ret = scsi_convert_sense(req->sense, req->sense_len, buf, len,
                             !(req->cmd.buf[0] == ATA_PASSTHROUGH_16 &&
                               req->sense_len == 22 && req->sense[0] == 0x72));""")
    s = disk.read_text()
    start = "static void scsi_write_do_fua(SCSIDiskReq *r)"
    delay = r"""#include "qemu/timer.h"
#include "guest-target.h"

/* A single TCG guest with one fixture unit in the main AioContext.
 * The write already returned. Keep the request's existing reference
 * through the timer and run the original completion path exactly once.
 */
static void scsi_write_do_fua(SCSIDiskReq *r);
static QEMUTimer *guest_timer;

static void guest_write_ready(void *opaque)
{
    SCSIDiskReq *r = opaque;

    timer_free(guest_timer);
    guest_timer = NULL;
    if (r->req.io_canceled) {
        scsi_req_unref(&r->req);
    } else {
        scsi_write_do_fua(r);
    }
}

"""
    s = replace_once(s,start,delay+ata_fixture()+start)
    anchor = """    assert(!r->req.io_canceled);

    if (r->need_fua_emulation) {"""
    s = replace_once(s,anchor,"""    assert(!r->req.io_canceled);

    if (guest_metered() && s->qdev.wwn == UINT64_C(0x5000000000000031) &&
        s->qdev.port_wwn == UINT64_C(0x5000000000000041)) {
        guest_account_write(r->req.cmd.xfer);
    }
    if (!guest_delayed && (guest_profile("delayed") || guest_profile("peer")) &&
        s->qdev.wwn == UINT64_C(0x5000000000000031) &&
        s->qdev.port_wwn == UINT64_C(0x5000000000000041)) {
        guest_delayed = true;
        guest_timer = timer_new_ms(QEMU_CLOCK_VIRTUAL, guest_write_ready, r);
        timer_mod(guest_timer, qemu_clock_get_ms(QEMU_CLOCK_VIRTUAL) + 6000);
        return;
    }

    if (r->need_fua_emulation) {""")
    # Count successful completions on both scatter/gather and buffered
    # paths. A failed request, another LUN or a write earns no credit.
    anchor = "    r->sector += r->sector_count;"
    s = replace_once(s,anchor,"""    if (ret == 0 && r->req.cmd.mode == SCSI_XFER_FROM_DEV) {
        guest_read_sectors(r->req.dev->wwn, r->sector, r->sector_count);
    }
"""+anchor)
    anchor = """    r->sector += n;
    r->sector_count -= n;
    scsi_req_data(&r->req, r->qiov.size);"""
    s = replace_once(s,anchor,"""    if (ret == 0) {
        guest_read_sectors(r->req.dev->wwn, r->sector, n);
    }
"""+anchor)
    anchor = "            outbuf[buflen++] = 0xb2; /* thin provisioning */"
    s = replace_once(s,anchor,anchor+"""
            if (s->qdev.wwn == UINT64_C(0x5000000000000031) && guest_profile("orderssd")) {
                outbuf[buflen++] = 0xdf;
            }""")
    anchor = "    case 0x80: /* Device serial number, optional */"
    s = replace_once(s,anchor,"""    case 0xdf: {
        static const uint8_t guid[] = {
            0xb5,0x4a,0x40,0x62,0xc5,0xe8,0x35,0xb3,0x4e,0x47,0x13,0x94,0x2a,0x83,0xef,0xc0
        };

        if (s->qdev.wwn != UINT64_C(0x5000000000000031) || !guest_profile("orderssd")) {
            return -1;
        }
        outbuf[4] = 0x10;
        outbuf[5] = 0x11;
        memcpy(outbuf + 48, guid, sizeof(guid));
        buflen = 64;
        break;
    }
"""+anchor)
    anchor = "    case INQUIRY:\n        buflen = scsi_disk_emulate_inquiry(req, outbuf);"
    s = replace_once(s,anchor,"""    case ATA_PASSTHROUGH_16:
        if (s->qdev.wwn != UINT64_C(0x5000000000000031) ||
            s->qdev.port_wwn != UINT64_C(0x5000000000000041) ||
            (buflen = guest_ata(req->cmd.buf, outbuf, req->cmd.xfer, req->sense)) < 0) {
            goto illegal_request;
        }
        if (!buflen) {
            req->sense_len = 22;
            scsi_req_complete(req, CHECK_CONDITION);
            return 0;
        }
        r->buflen = buflen;
        break;
    case READ_BUFFER:
        if (s->qdev.wwn != UINT64_C(0x5000000000000031) ||
            s->qdev.port_wwn != UINT64_C(0x5000000000000041) ||
            (buflen = guest_spares(req->cmd.buf, outbuf, req->cmd.xfer)) < 0) {
            goto illegal_request;
        }
        r->buflen = buflen;
        break;
    case MAINTENANCE_IN:
        if (s->qdev.wwn != UINT64_C(0x5000000000000031) ||
            s->qdev.port_wwn != UINT64_C(0x5000000000000041) ||
            (buflen = guest_diagnostic_info(req->cmd.buf, outbuf)) < 0) {
            goto illegal_request;
        }
        r->buflen = buflen;
        break;
    case SEND_DIAGNOSTIC:
        if (s->qdev.wwn != UINT64_C(0x5000000000000031) ||
            s->qdev.port_wwn != UINT64_C(0x5000000000000041) ||
            !guest_sas_start(req->cmd.buf)) {
            goto illegal_request;
        }
        break;
    case LOG_SENSE:
        if (s->qdev.wwn != UINT64_C(0x5000000000000031) ||
            s->qdev.port_wwn != UINT64_C(0x5000000000000041)) {
            scsi_check_condition(r, SENSE_CODE(INVALID_OPCODE));
            return 0;
        }
        guest_probed = true;
        buflen = guest_sas_log(req->cmd.buf, outbuf);
        if (buflen < 0) {
            goto illegal_request;
        }
        r->buflen = buflen;
        break;
"""+anchor)
    anchor = "        buflen = scsi_disk_emulate_mode_sense(r, outbuf);"
    s = replace_once(s,anchor,"""        if (req->cmd.buf[0] == MODE_SENSE_10 && req->cmd.buf[2] == 10 &&
            s->qdev.wwn == UINT64_C(0x5000000000000031) &&
            s->qdev.port_wwn == UINT64_C(0x5000000000000041) && guest_diagnostics()) {
            buflen = guest_diagnostic_info(req->cmd.buf, outbuf);
            if (buflen < 0) {
                goto illegal_request;
            }
            r->buflen = buflen;
            break;
        }
        if (req->cmd.buf[0] == MODE_SENSE_10 &&
            req->cmd.buf[2] == 0x19 && req->cmd.buf[3] == 1 &&
            s->qdev.wwn == UINT64_C(0x5000000000000031) &&
            s->qdev.port_wwn == UINT64_C(0x5000000000000041)) {
            buflen = guest_sas_phy(req->cmd.buf, outbuf);
            if (buflen < 0) {
                goto illegal_request;
            }
            r->buflen = buflen;
            break;
        }
"""+anchor)
    anchor = "            /* Protection, exponent and lowest lba field left blank. */"
    s = replace_once(s,anchor,"""            if (guest_protection_changed &&
                s->qdev.wwn == UINT64_C(0x5000000000000031) &&
                s->qdev.port_wwn == UINT64_C(0x5000000000000041)) {
                outbuf[12] = 3;  /* Protection enabled, type 2 */
            }""")
    # The stock emulator transmits the entire allocation for REQUEST SENSE,
    # even when it constructed only 18 bytes. Report the genuine residual.
    anchor = """        break;
    case MECHANISM_STATUS:
        buflen = scsi_emulate_mechanism_status(s, outbuf);"""
    s = replace_once(s,anchor,"        r->buflen = buflen;\n"+anchor)
    copyfile(Path(__file__).with_name("target.h"),disk.with_name("guest-target.h"))
    config.write_text(sas)
    bus.write_text(sense)
    disk.write_text(s)


if __name__=="__main__":
    configure(Path.cwd())
