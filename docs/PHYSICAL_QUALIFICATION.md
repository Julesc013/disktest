# First physical evaluation

**Still open.** A candidate download is permission to evaluate software under local authority. It is not an instruction to erase a particular disk.

## Before approval

1. Use the [dedicated-station checklist](INSTALLATION.md#workshop-station-checklist). Start with one expendable, independently identified unit. Do not use a live or shared target.
2. Keep the exact package, release identity, kernel, station layout, HBA and firmware, drive identity and sector sizes private. Record how the operating system and other devices are protected.
3. Start with `--inspect`. Compare the label, capacity, identity, mounted volumes and native health with an independent observation. Confirm that the running system and active swap cannot reach Start. Stop on any disagreement.
4. Decline a preview first. Confirm there was no release of data mounts or target write. Only the technician with local authority decides whether a destructive run should proceed.

## Suggested first cases

Use an ordinary dedicated SAS HDD and then a separate SSD. Record first and last confirmed bytes, post-flush state, ext4 comparison, final partition state, warnings and health changes. Independently verify the intended outcome. A zero write and a read order have different postconditions. A sample pass alone does not count as full coverage. Keep a separate case for a known adverse unit. Exercise interruption on expendable media under supervision. Never manufacture an error by disconnecting an active target.

Expand to concurrent orders only after reviewing a successful single order. Record actual overlap, scope of failures and any unaffected jobs. Work with [the stability requirements](0.9.0/STABLE-ACCEPTANCE.md). A32 and G11 require physical, operator and company review.

[Current operator guide](../README.md) · [Earlier guide through RC23](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/docs/PHYSICAL_QUALIFICATION.md)
