This Linux workshop hotfix addresses the empty task mount table that can prevent every drive from being selected. It is a prerelease for supervised testing on disposable disks. Physical hardware qualification is still outstanding.

## Run one download

Start as your ordinary Linux user with `python3 -IBS DiskTest-0.9.0-rc.21.pyz`. Select **1** for a temporary physical session or **6** to install or update the system copy. An extracted installer or GitHub source ZIP starts with `python3 -IBS run.py`. Temporary physical startup and interactive system installation still need internet access, sudo and an executable temporary location.

**Use only drives whose data you can erase. Read and Extended SMART orders also write samples.** Confirm the serial and capacity against the physical label. Stop before Start if the identity or plan is wrong. Inventory and the fictional demo are available separately.

## Drive selection

- A restricted service can have an empty mount table. DiskTest now checks a covering filesystem view. A different mount namespace requires a complete stable kernel listing. Missing permissions, unavailable kernel interfaces or unresolved use still block selection with a reason.
- The picker shows eligible drives only. Recognised SAS controllers come first, including SATA attached to those controllers. Numbers start at 1. Press Down from Refresh or enter a number. A unique number selects immediately. Use Enter when the number could start a longer choice.
- Exiting leaves the last drive panel in the terminal. A failed scan reports the failed check. Capture the full reason and retain the private debug trace if blocked.
- Physical testing still requires a supported direct attachment, safe topology, live identity checks and operator approval. This release does not add a USB or NVMe test backend.

## Validation scope

This hotfix uses focused mount, target protection, picker, synthetic order and package checks with independent review. See VALIDATION.json for the evidence and omissions. The complete environment matrix, historical migrations, performance sweep and full virtual guest suite are deferred. The previous stable release remains available.
