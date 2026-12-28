# Supported drives and connections

A drive must satisfy the [station requirements](INSTALLATION.md#workshop-station-checklist) and the tests for its attachment. **Do not approve a disk whose data must survive.** Even a Read or Extended SMART order can include a destructive write sample.

| Observed connection | Available scope when all checks pass |
| --- | --- |
| Single-path, single-port SAS hard disk | Auto selects a zero pass. Read and Verify are alternatives. Short and Extended SMART depend on the live command and control information. |
| SATA hard disk directly attached through a supported SAS adapter | Requires explicit SATA or STP evidence, matching identity, observed ATA statistics and a consistent path. Do not assume that all SATA disks, USB adapters or onboard SATA controllers qualify. |
| SAS SSD with supported current wear and independent replacement counts | Auto selects Read. The sample still needs write authority. Missing spare information cannot be treated as a healthy pool. |
| NVMe, USB, Fibre Channel, multipath, additional SAS ports or other unsupported paths | Passive inventory where available. No managed order on these routes. |
| Array-specific media | Transfer for the appropriate evaluation. Exact names include EMC, SUN and 3PAR. A DACSTORE marker also matters. The words Dell EMC alone do not identify a restricted array disk. |

## Why a disk may be hidden or refused

- Check the actual logical geometry. The usual logical sizes are 512 and 4,096 bytes. The [block model](../source/disktest/geometry.py) can represent powers of two from 512 through 65,536 bytes. The kernel, device and transport must independently support the observed geometry. A raw 520-byte sector cannot be used as an ordinary logical block. DiskTest does not change the format or enable or disable protection to admit a disk. A supported protection type must agree with the host transfer mode and current device replies.
- A drive name can be reused. The owner checks the attachment, activity, serial, geometry, port, uses and integrity of the held device throughout the order. A second quiet SAS port still excludes the dedicated single-port route.
- A recognised partition table requires an explicitly approved complete replacement. A conflicting or unrecognised layout may exclude the disk entirely. Never select Write to circumvent a refusal.
- Check Hidden, fix the actual station issue and use Refresh. A refreshed listing never transfers consent.

See [technical admission rules](0.9.0/rc14/PROCEDURE.md#current-direct-sas-development-route), [limits of software testing](PERFORMANCE.md) and [physical qualification](PHYSICAL_QUALIFICATION.md).
