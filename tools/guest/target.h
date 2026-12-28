/* Test-only SCSI target for QEMU's scsi-hd, independent of the guest software.
 * Seagate 100293068J sections 5.2 and 5.3.27. One SAS disk on HBA phy 0.
 * Caller supplies a zeroed buffer of at least 4096 bytes. Never access a file.
 */
/* One fixture disk per boot. Each profile follows a fixed sequence of
 * inbound commands on that LUN. Nothing in the guest can set the profile.
 */
static bool guest_profile(const char *name)
{
    const char *value = getenv("DISKTEST_GUEST_PROFILE");
    return value && !strcmp(value, name);
}

/* The controller sees one 32 MiB target with 512-byte sectors.
 * Start after its first protocol probe so pre-boot reads cannot help.
 * Count each completed sector once, regardless of splitting or order.
 */
static bool guest_probed;

static void guest_read_sectors(uint64_t wwn, uint64_t sector, uint32_t count)
{
    static uint8_t seen[65536];
    static unsigned total;

    if (!guest_probed || wwn != UINT64_C(0x5000000000000031) ||
        sector >= sizeof(seen) || count > sizeof(seen) - sector) {
        return;
    }
    for (uint64_t i = sector; i < sector + count; ++i) {
        if (!seen[i]) {
            seen[i] = 1;
            if (++total == sizeof(seen)) {
                fprintf(stderr, "Controller observed reads of 65536 distinct target sectors\n");
            }
        }
    }
}

/* OCP Datacenter SAS/SATA 1.5. The spare pool is distinct from endurance.
 * Only the explicitly sized READ BUFFER request may return a large page.
 */
static int guest_spares(const uint8_t *cdb, uint8_t *data, size_t size)
{
    static const uint8_t current[] = { 0x3c,0x1c,0x10,0,0,0,0,0x82,0,0 };
    static const uint8_t guid[] = {
        0xe3,0xf9,0xf6,0x79,0x1c,0xd1,0x16,0xb6,0x2e,0x42,0x33,0x34,0xc0,0xf2,0xda,0xf5
    };
    static unsigned stamp;
    uint8_t *header;

    if (!guest_profile("orderssd") || size != 65 * 512 ||
        memcmp(cdb, current, sizeof(current))) {
        return -1;
    }
    memset(data, 0, size);
    /* SPC current internal status. Data Set A is 64 blocks. */
    data[6] = 0x12;
    data[7] = 0x34;
    data[9] = 64;
    data[11] = data[13] = 65;
    data[382] = 1;
    header = data + 512;
    header[0] = header[2] = 1;
    ++stamp;
    header[8] = stamp;
    header[9] = stamp >> 8;
    header[14] = 25;
    memcpy(header + 16, guid, sizeof(guid));
    memcpy(header + 34, "    E007", 8);
    header[110] = 128;
    header[118] = 8;
    for (unsigned i = 0; i < 2; ++i) {
        uint8_t *entry = data + 1024 + 16 * i;

        entry[0] = 5 + i;
        entry[1] = 32;
        entry[2] = 1;
        entry[4] = 0x12;
        entry[6] = 2;
        entry[8] = i ? 91 : 9;
    }
    return size;
}

static bool guest_disputed(void)
{
    return guest_profile("transient") || guest_profile("persistent") ||
           guest_profile("interrupted") || guest_profile("limits") ||
           guest_profile("alias");
}

/* Current Phy Control and Discover page. DBD, two 48-byte descriptors.
 * Encode the physical observation separately from the logical port log.
 */
static int guest_sas_phy(const uint8_t *cdb, uint8_t *data)
{
    static const uint8_t current[] = {
        0x5a, 8, 0x19, 1, 0, 0, 0, 0x10, 0, 0
    };
    uint8_t *p = data + 16;

    if (!guest_disputed() || memcmp(cdb, current, sizeof(current))) {
        return -1;
    }
    data[1] = 110;
    data[3] = 16;
    data[8] = 0x59;
    data[9] = 1;
    data[11] = 100;
    data[13] = 6;
    data[14] = 9;
    data[15] = 2;

    p[4] = 0x10;
    p[5] = 9;
    p[6] = 8;
    p[8] = p[16] = 0x50;
    p[15] = 0x41;
    p[23] = 0x11;
    p[32] = 0x88;
    p[33] = 0x99;
    p += 48;
    p[1] = 1;
    p[5] = 1;                       /* Disabled, no attached device */
    p[8] = 0x50;
    p[15] = guest_profile("alias") ? 0x31 : 0x43;
    p[32] = guest_profile("limits") ? 0xbb : 0x88;
    p[33] = 0x99;
    return guest_profile("interrupted") ? 64 : 112;
}

/* Diagnostic capability comes from this controller for every managed
 * test. The chosen code and the single allowed submission remain fixed.
 */
static bool guest_long(void)
{
    return guest_profile("ordersmart") || guest_profile("orderfault");
}

static bool guest_diagnostics(void)
{
    return guest_long() || guest_profile("drain") || guest_profile("missed") ||
           guest_profile("issuer") || guest_profile("media");
}

static int guest_diagnostic_info(const uint8_t *cdb, uint8_t *data)
{
    static const uint8_t support[] = {
        0xa3, 0x0c, 1, 0x1d, 0, 0, 0, 0, 0, 10, 0, 0
    };
    static const uint8_t control[] = { 0x5a, 8, 10, 0, 0, 0, 0, 0, 20, 0 };
    static const uint8_t usage[] = { 0, 3, 0, 6, 0x1d, 0xf7, 0, 255, 255, 7 };

    if (!guest_diagnostics()) {
        return -1;
    }
    if (cdb[0] == 0xa3 && !memcmp(cdb, support, sizeof(support))) {
        memcpy(data, usage, sizeof(usage));
        return sizeof(usage);
    }
    if (cdb[0] == 0x5a && !memcmp(cdb, control, sizeof(control))) {
        memset(data, 0, 20);
        data[1] = 18;
        data[8] = data[9] = 10;
        data[19] = 120;
        return 20;
    }
    return -1;
}

static bool guest_test_sent, guest_protection_changed;
static bool guest_delayed, guest_peer_seen;
static unsigned guest_test_polls;
static uint64_t guest_blocks = 700;

static bool guest_metered(void)
{
    return guest_profile("metered") || guest_profile("traffic");
}

/* This guest has a single 512-byte fixture LUN. The adverse profile
 * changes only the observation after the first actual write.
 */
static void guest_account_write(uint64_t bytes)
{
    assert(bytes && !(bytes % 512));
    if (guest_blocks == 700 && guest_profile("traffic")) {
        ++guest_blocks;
    }
    guest_blocks += bytes / 512;
}

static bool guest_sas_start(const uint8_t *cdb)
{
    const uint8_t request[] = { 0x1d, guest_long() ? 0x40 : 0x20, 0, 0, 0, 0 };

    if (guest_test_sent || !guest_diagnostics() || memcmp(cdb, request, sizeof(request))) {
        return false;
    }
    guest_test_sent = true;
    return true;
}

static int guest_sas_log(const uint8_t *cdb, uint8_t *data)
{
    static const uint8_t pages[] = { 0, 2, 3, 5, 6, 16, 24 };
    static unsigned port_reads, history_reads, health_reads, final_history;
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
        if (guest_profile("orderssd")) {
            p[count] = p[count - 1];
            p[count - 1] = 17;
            ++count;
        }
        if (guest_metered()) {
            p[count++] = 25;
        }
        break;
    case 17:                        /* Solid state media, percent used */
        if (!guest_profile("orderssd")) {
            return -1;
        }
        p[1] = 1;
        p[2] = 3;
        p[3] = 4;
        p[7] = 50;
        count = 8;
        break;
    case 25:                        /* General statistics, parameter 0001h */
        if (!guest_metered()) {
            return -1;
        }
        p[1] = 1;
        p[2] = 2;
        p[3] = 64;
        for (unsigned i = 0; i < 8; ++i) {
            p[20 + i] = guest_blocks >> (56 - 8 * i);
        }
        count = 68;
        break;
    case 2:                         /* Write, read and verify errors */
    case 3:
    case 5:
        p[1] = 6;                   /* Total uncorrected errors */
        p[3] = 4;
        count = 8;
        break;
    case 6:                         /* Non-medium errors */
        ++health_reads;
        p[3] = 1;
        p[4] = 10;
        count = 5;
        break;
    case 16:
        count = 20 * 20;
        if (guest_test_sent) {
            /* Foreground interruption cannot affect this progression.
             * The missed control exposes only the terminal result.
             */
            bool active = !guest_profile("missed") && guest_test_polls++ < 2;

            p[1] = 1;
            p[2] = 3;
            p[3] = 16;
            p[4] = (guest_long() ? 0x40 : 0x20) | (active ? 15 : 0);
            p[7] = active ? 0 : 40;
            if (!active && (guest_profile("media") || guest_profile("orderfault"))) {
                /* The accepted test found an unrecovered read at
                 * LBA 2. All later history must retain that same entry.
                 */
                p[4] |= 7;
                p[15] = 2;
                p[16] = 3;
                p[17] = 0x11;
            } else {
                memset(p + 8, 0xff, 8);
            }
        } else if ((guest_profile("history") && ++history_reads == 2) ||
                   /* On the third health survey the first history belongs
                    * to post, the second to the settled review. Supply the
                    * failure once on the next command at Exit.
                    */
                   (guest_profile("late") && health_reads == 3 &&
                    ++final_history == 3)) {
            p[1] = 1;               /* One failed short test at LBA 2 */
            p[2] = 3;
            p[3] = 16;
            p[4] = 0x27;
            p[7] = 40;
            p[15] = 2;
            p[16] = 3;
            p[17] = 0x11;
        }
        if (guest_profile("media")) {
            /* Six earlier entries, including an unrecognised code in
             * slot five. Only the slot numbers change during this test.
             */
            static const uint8_t earlier[] = { 0x40, 0x41, 0x20, 0x20, 0xe0, 0x20 };
            for (unsigned i = 0; i < sizeof(earlier); ++i) {
                unsigned slot = i + (guest_test_sent ? 1 : 0);
                uint8_t *row = p + 20 * slot;

                row[1] = slot + 1;
                row[2] = 3;
                row[3] = 16;
                row[4] = earlier[i];
                row[5] = i == 4 ? 64 : 0;
                row[7] = 32 - 5 * i;
                memset(row + 8, 0xff, 8);
            }
        }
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
        ++port_reads;
        /* Inspection, approval and baseline are clean. The dispatch
         * group reads this port before its live READ CAPACITY(16).
         */
        if (guest_profile("protection") && port_reads == 4) {
            guest_protection_changed = true;
        }
        if (guest_profile("orderpeer") || guest_disputed() || guest_profile("alternate") || guest_profile("peer") ||
            guest_profile("generation")) {
            if (guest_profile("generation") && port_reads >= 3) {
                p[6] = 10;
            }
            p += 60;
            p[1] = 2;
            p[2] = 3;
            p[3] = 56;
            p[4] = 6;
            p[6] = data[10];
            p[7] = 1;
            p[9] = 1;
            p[11] = 48;
            p[13] = 1;
            p[16] = 0x50;
            p[23] = guest_profile("alias") ? 0x31 : 0x43;
            p[58] = 12;
            if (guest_profile("persistent") ||
                (guest_disputed() && port_reads == 1)) {
                p[13] = 8;           /* Claimed rate on vacant port */
            } else if ((guest_profile("alternate") && port_reads >= 3) ||
                       (guest_profile("peer") && guest_delayed && !guest_peer_seen)) {
                /* First observation after the back end accepted the sample.
                 * Return to idle on the next poll to exercise sticky loss.
                 */
                guest_peer_seen = true;
                p[12] = 0x10;
                p[13] = 9;
                p[14] = 8;
                p[24] = 0x50;
                p[31] = 0x12;        /* Different SSP initiator */
            }
            count = 120;
        }
        break;
    default:
        return -1;
    }
    data[0] = page;
    data[2] = count >> 8;
    data[3] = count & 255;
    return count + 4;
}
