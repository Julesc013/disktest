"""Existing grouped renderer checks, outside the runtime file."""
def self_test(auto) -> None:
    Column, Settings = auto.Column, auto.Settings
    select_columns, truncate = auto.select_columns, auto.truncate
    display_width, safe_text = auto.display_width, auto.safe_text
    flatten_tree, measure_columns = auto.flatten_tree, auto.measure_columns
    def col(name: str, prio: int, width: int, pos: int, required: bool = False) -> Column:
        return Column(name, prio, 0, 0, "middle", "left", required, pos, width)

    # A large field that cannot fit must not block smaller fields later.
    cols = [col("NAME", 1000, 8, 0, True), col("HUGE", 900, 20, 1),
            col("A", 700, 3, 2), col("B", 600, 3, 3), col("C", 500, 3, 4)]
    selected, used, rem = select_columns(cols, 17, 1)
    assert [c.field for c in selected] == ["NAME", "A", "B"]
    assert used == 16 and rem == 1

    # Equal priority prefers narrower columns first, then original position.
    cols = [col("NAME", 1000, 4, 0, True), col("WIDE", 500, 9, 1),
            col("NARROW", 500, 3, 2)]
    selected, _, _ = select_columns(cols, 8, 1)
    assert [c.field for c in selected] == ["NAME", "NARROW"]

    # Selection priority must never change configured presentation order.
    logical = [col("NAME", 1000, 8, 0, True), col("SIZE", 970, 6, 1),
               col("FSAVAIL", 530, 8, 2), col("FSUSE%", 540, 5, 3),
               col("TYPE", 940, 4, 4), col("MODEL", 900, 20, 5),
               col("RM", 840, 1, 6), col("RO", 830, 1, 7)]
    selected, _, _ = select_columns(logical, 100, 1)
    assert [c.field for c in selected] == [c.field for c in logical]

    # A long synthetic NVMe WWN is abbreviated to the configured display cap.
    long_id = "nvme.8086-" + "50484c4e" * 14 + "-0001"
    abbreviated = truncate(long_id, 22, "middle", "…")
    assert display_width(abbreviated) <= 22 and abbreviated.startswith("nvme.") and abbreviated.endswith("0001")

    # Newline mountpoints are rendered on one physical row.
    assert safe_text(["/", "/boot/efi", "/media/disk\npart"]) == "/ | /boot/efi | /media/disk\\npart"

    # Unicode cell widths and control-character sanitation.
    assert display_width("A界B") == 4
    assert "\\x1b" in safe_text("x\x1by")
    assert safe_text("a\u202eb\u2066c\u2028d") == "a\\u202eb\\u2066c\\u2028d"

    # Tree hierarchy and exact branch endings.
    cfg = Settings()
    tree_cols = [col("NAME", 1000, 1, 0, True)]
    tree = flatten_tree([
        {"name": "sda", "children": [{"name": "sda1"}, {"name": "sda2", "children": [{"name": "dm-0"}]}]},
        {"name": "nvme0n1", "children": [{"name": "nvme0n1p1"}]},
    ], cfg, tree_cols)
    names = [r["NAME"] for r in tree]
    assert names == ["sda", "├─sda1", "└─sda2", "  └─dm-0", "nvme0n1", "└─nvme0n1p1"]

    # Live field measurement catches arbitrary-width identifiers and long device metadata.
    synthetic_cols = [
        Column("NAME", 1000, 8, 28, "middle", "left", True, 0),
        Column("WWN", 600, 0, 22, "middle", "left", False, 1),
        Column("MODEL", 900, 0, 0, "none", "left", False, 2),
        Column("SERIAL", 890, 0, 0, "none", "left", False, 3),
        Column("MOUNTPOINTS", 700, 0, 0, "none", "left", False, 4),
        Column("RM", 840, 0, 1, "none", "right", False, 5),
        Column("RO", 830, 0, 1, "none", "right", False, 6),
    ]
    huge_wwn = "nvme.8086-" + "50484c4e" * 14 + "-0001"
    sample_rows = flatten_tree([{
        "name": "nvme0n1", "wwn": huge_wwn, "model": "Vendor NVMe Controller 4TB Gen4",
        "serial": "SERIAL-" + "X" * 36, "mountpoints": ["/mnt/archive", "/media/a very long mount path"],
        "rm": False, "ro": False,
        "children": [{"name": "nvme0n1p1", "wwn": huge_wwn, "model": None, "serial": None,
                      "mountpoints": ["/boot/efi"], "rm": False, "ro": False}],
    }], Settings(), synthetic_cols)
    measure_columns(synthetic_cols, sample_rows)
    wwn_col = next(c for c in synthetic_cols if c.field == "WWN")
    assert wwn_col.width == 22
    assert len(sample_rows) == 2 and " | " in sample_rows[0]["MOUNTPOINTS"]
    # Width sweep: selected columns never exceed budget. A newly fitting
    # higher-priority field may legitimately displace lower-priority fields.
    for terminal in range(40, 241):
        selected, used, _ = select_columns(synthetic_cols, terminal - 1, 1)
        assert used <= terminal - 1
        assert [c.position for c in selected] == sorted(c.position for c in selected)

    # No non-required fields are selected when only NAME fits.
    cols = [col("NAME", 1000, 8, 0, True), col("SIZE", 900, 6, 1), col("WWN", 800, 22, 2)]
    selected, used, _ = select_columns(cols, 5, 1)
    assert [c.field for c in selected] == ["NAME"] and used == 8

    print("PASS: priority selection and backfill")
    print("PASS: equal-priority narrow-first tie breaking")
    print("PASS: configured display order is independent of priority")
    print("PASS: long synthetic NVMe WWN abbreviation")
    print("PASS: multi-mountpoint flattening")
    print("PASS: Unicode width and control-character safety")
    print("PASS: nested tree rendering")
    print("PASS: live synthetic widths, long fields and 40-240 width sweep")
    print("PASS: narrow terminal fallback")
    print("All built-in tests passed.")


