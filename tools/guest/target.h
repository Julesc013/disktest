/* Test-only SCSI target for QEMU's scsi-hd, independent of the guest software.
 * Seagate 100293068J sections 5.2 and 5.3.27. One SAS disk on HBA phy 0.
 * Caller supplies a zeroed buffer of at least 4096 bytes. Never access a file.
 */
static int guest_sas_log(const uint8_t *cdb, uint8_t *data)
{
    static const uint8_t pages[] = { 0, 2, 3, 5, 6, 16, 24 };
    unsigned page = cdb[2] & 0x3f;
    uint8_t *p = data + 4;
    int count;

    if (cdb[1] || (cdb[2] & 0xc0) != 0x40 || cdb[3] || cdb[4] ||
        cdb[5] || cdb[6] || cdb[9]) {
        return -1;
    }
    switch (page) {
    case 0:                         /* Supported log pages */
        count = sizeof(pages);
        memcpy(p, pages, count);
        break;
    case 2:                         /* Write, read and verify errors */
    case 3:
    case 5:
        p[1] = 6;                   /* Total uncorrected errors */
        p[3] = 4;
        count = 8;
        break;
    case 6:                         /* Non-medium errors */
        p[3] = 1;
        p[4] = 10;
        count = 5;
        break;
    case 16:                        /* Twenty unused self-test slots */
        count = 20 * 20;
        break;
    case 24:                        /* Protocol-specific port log */
        p[1] = 1;                   /* Relative port */
        p[2] = 3;
        p[3] = 56;
        p[4] = 6;
        p[6] = 9;                   /* Generation */
        p[7] = 1;
        p[11] = 48;
        p[12] = 0x10;               /* End device */
        p[13] = 9;                  /* 3 Gbit/s */
        p[14] = 8;                  /* SSP initiator */
        p[16] = p[24] = 0x50;
        p[23] = 0x41;
        p[31] = 0x11;
        p[58] = 12;
        count = 60;
        break;
    default:
        return -1;
    }
    data[0] = page;
    data[2] = count >> 8;
    data[3] = count & 255;
    return count + 4;
}
