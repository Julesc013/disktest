This supervised Linux prerelease addresses a failure after disk selection during direct SAS inspection. It has not been qualified on physical media.

## Start a trial

Run `python3 -IBS DiskTest-0.9.0-rc.23.pyz --device sdc` as an ordinary user with the actual whole disk name. Temporary physical use requires internet, sudo and an executable temporary location. After a system installation use `sudo disktest --device sdc`.

If prompted, choose the dedicated adapter number. The selected disk is requested again automatically. Confirm YES only for a single direct cable to the designated HBA with no other connection or writer. If unsure cancel. Review the exact model, serial, capacity and plan before Start.

**Use only disposable disks. Even managed Read and Extended SMART may overwrite samples.**

## What changed

A supervised mpt2sas or mpt3sas station can confirm an individual port address within the controller address group. The disk port must match. The live connection is pinned for the order. Two connected ports, changed identity, unresolved activity and ambiguous ownership still prevent work. A vacant second port and supported idle fixed sense responses no longer block these inspections.

Diagnostics accept H for health and R for an ungraded read when offered. Some SSDs and NVMe devices still have diagnostics only. No automatic unmount, protocol conversion or fabricated grade is included.

## Checks

Focused regression and distribution checks are recorded in VALIDATION.json. The full stable matrix and the technician hardware trial remain outstanding.
