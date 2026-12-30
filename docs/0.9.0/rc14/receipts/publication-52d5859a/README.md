# RC21 focused hotfix evidence

[Public prerelease](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.21) · [Frozen source](https://github.com/Julesc013/disktest/commit/52d5859a1bfa9739858e446cf8b31788d253322e) · [Publication job](https://github.com/Julesc013/disktest/actions/runs/52657814870/job/162958427272) · [Release metadata and seven digests](release.json) · [Reproduce the local controls](../../HANDOFF.md#rc21-baseline-for-rc22)

Published 30 December 2026 at 12:51:00 AEDT as a prerelease. The tag, main and target commit were all `52d5859a1bfa9739858e446cf8b31788d253322e`. Stable remained `v0.8.5`. The [one-time publisher](https://github.com/Julesc013/disktest/tree/d4e793d4a803a5c5f63748b70bd3937531f8031c/.github/rc21) ran from a separate commit, required the application as its exact parent and checked out that parent for testing and building. Review and evidence files are outside the executable input.

The maintainer requested a time-critical, limited candidate validation for an imminent hardware trial. The ordinary complete prerelease register remains open. This delivery used three independent scoped decisions before publication and a fourth review of the public outcome. It did not seal the full gates or qualify stable. The full operating-system and interpreter matrix, all historical upgrades, all guests, sustained performance tests, actual station sudo and physical trials were outside the decision. Future candidates have their own scope. Do not reuse this publisher.

| Check | Evidence and limits |
| --- | --- |
| Regression | [Failing examples](https://github.com/Julesc013/disktest/commit/03da2202b441abfd55f304f36640a086319cfcb2), [mount observation](https://github.com/Julesc013/disktest/commit/f1870633b33dd7f772412d796a2553babab872d5) and [picker](https://github.com/Julesc013/disktest/commit/49d892c16d922050d386bd76fb44be1f06a198f0). The foreign-partition test gained a missing synthetic child in the implementation commit. |
| [Station review](station-review.json) | 18 controls and three additional negative cases. Hidden partition, missing and changing views, denied access and revoked custody. |
| [Operator review](operator-review.json) | 50 controls and a separate pseudo-terminal trial. Failed scan refused a typed number. A fresh eligible list accepted a unique digit without opening a target. |
| [Delivery review](delivery-review.json) | Independent rebuild, five pre-attachment checksums, seven entry checks, user installation, fictional verification and explicit wrong checksum refusal. |
| Hosted checks before publication | 35 tests in 19.911 seconds. The PYZ, extracted ZIP and checked-out source completed fictional Verify. A private user installation reported the expected version. Draft asset metadata and digests were checked before publication. |
| [Public verification](public-review.json) | All seven downloads compared byte for byte. The downloaded PYZ, extracted ZIP and frozen checkout repeated Verify. User installation passed again. The four package digests matched the independent rebuild. Encoder version is different in the manifest. The independent reviewer checked public metadata and job evidence, including changed-tag and changed-digest counterexamples. |
| Additional frozen-source checks | Two local runs passed 84 tests in 127.807 seconds and 95 in 383.407 seconds. They overlapped publication. These and the review selections overlap in coverage. Do not sum them. Five producer checks passed. Adaptive LSBLK 2.0.0 retained its original ZIP and 30 members. Its 142 qualification methods passed in 22.612 seconds. |

The [review hashes](SHA256SUMS) bind these exact review files. The first three also appear with their hashes in the public VALIDATION.json. The application is a candidate for a supervised physical trial. No technician's drive was opened, tested or graded in this work. The two RC19 traces identify an empty task view, without establishing the specific mount topology. A kernel that cannot prove coverage still causes a refusal.

## Independent legacy workflow failure

A [separate automated run](https://github.com/Julesc013/disktest/actions/runs/52657846205) on main also started because the version file changed. All 12 Linux userspace jobs in that workflow called the retired command `inspect --simulate sata-ssd --yes --no-log --color never` and failed at argument parsing. See [Debian](https://github.com/Julesc013/disktest/actions/runs/52657846205/job/162958596713) and [Arch](https://github.com/Julesc013/disktest/actions/runs/52657846205/job/162958596828). This is a failing check. It supplies no coverage of current drive operation. The [release governance work](../../../../../TODO.md#release-governance-and-scope) addresses duplicate triggers, command drift and the distinction between scoped and complete qualification.

## Additional public entry checks

A [fresh Ubuntu runner without a checkout](https://github.com/Julesc013/disktest/actions/runs/52659344888/job/162963460121) fetched GitHub's auto-generated tag ZIP, the installer ZIP, the compressed source distribution and the published RC20 and RC21 portable executables. All 81 privileged staging inputs matched the release manifest in each extracted tree. All three identified RC21, completed a fictional Read and installed into separate user prefixes with spaces. The public RC20 PYZ installed and the RC21 PYZ upgraded it in place. The resulting user command completed a fictional Verify. No administrator handoff or live device is implied by these checks.

## Post-publication Linux station comparison

The [first Debian 13 experiment](https://github.com/Julesc013/disktest/actions/runs/52658112317/job/162959392254) failed overall. It booted four isolated systems under Linux 6.12.122+deb13-amd64 with a synthetic controller, two disposable images and no physical passthrough. The [test harness](https://github.com/Julesc013/disktest/commit/ba67ad35da71edc2f603d544e5a3d9d7691ac815) compared application and setup inputs with the RC21 tag before building. A restricted service had a zero-byte task table. The target image was 32 MiB.

| Trial | Observed outcome |
| --- | --- |
| Managed Read | Confirmed PASS. The external controller saw all 65,536 distinct target sectors. The installed verifier rejected the opposite grade. The entire image matched after shutdown. |
| Existing writer | Excluded at selection. The external image comparison detected no change. |
| Injected firmware fault | Confirmed FAIL. The installed verifier rejected the opposite grade and the complete image matched the expected sample after shutdown. |
| SATA behind SAS, service in a separate mount namespace on bare initramfs | Selection disabled before live inspection. DiskTest reported an incomplete namespace listing. The waiting terminal test timed out. No supported SATA conclusion follows from this trial. |

The [Linux namespace implementation](https://github.com/torvalds/linux/blob/v6.12/fs/namespace.c) selects a child of the namespace root when observing another namespace. The [count query](https://github.com/torvalds/linux/blob/v6.12/fs/nsfs.c) excludes the internal root. On a bare initramfs several mounts can be siblings. A list rooted at a single child may then be incomplete. Preserve the refusal. The actual service, mount tree and kernel on the technician's station were not established by the RC19 traces.

The [paired single-root run](https://github.com/Julesc013/disktest/actions/runs/52659179501/job/162962940120) passed. The [harness change](https://github.com/Julesc013/disktest/commit/924d2d4250928e287e434880cbea3ee0beb033f7) gave the guest a single mounted OS root before mounting the remaining filesystems and printed the actual kernel counts. The application, launcher, installer and controller inputs remained unchanged. The service still had a private namespace, a restricted root and a zero-byte view. Both guests reported ten foreign mounts and returned all ten entries. The earlier writer stayed excluded. The SATA disk behind the emulated SAS adapter completed a managed Read with retained ATA identity and final health. The controller observed 65,536 distinct target sectors. Post-shutdown bytes matched. The verifier accepted PASS and rejected the opposite grade.

This comparison demonstrates a supported path through the private namespace code and a remaining availability limit on a different mount layout. It does not establish the topology of the original workstation, support for every service filesystem, all controllers or a full-size physical test. The bare initramfs failure remains recorded. Do not disable the count check to turn an incomplete view into authorisation. [Operator troubleshooting](../../../../QUICKSTART.md#if-the-picker-stops).
