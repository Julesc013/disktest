# Direct-order test design

Start in [the repository root](../../README.md). [B01–B15](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.28/docs/0.9.0/rc14/ACCEPTANCE.md#restart-examples) specify the expected behaviours. No skip is accepted. [Picker controls](test_picker.py) test isolated failures, active storage, direct entry, ordering and fresh identity. [Terminal tests](test_inline.py) use private PTYs to check key sequences, resize, restoration and the final log. The offline guest reads actual menu numbers, reveals live boot storage, edits a draft, declines and separately completes an installed order.

## What exists

- [order_cost.py](fixtures/order_cost.py) compares direct selection and SMART calls across synthetic populations, then checks helper exit after its output pipes close. Run `python3 -IB tests/engine/fixtures/order_cost.py` from the root. See [scope and measurements](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.28/docs/PERFORMANCE.md#how-many-observations-repeat).
- [test_scaffold.py](test_scaffold.py) checks fresh launch and import origin.
- [test_fixtures.py](test_fixtures.py) checks the independent input tables for consistency. No input table is imported by production code.
- [intake.json](fixtures/intake.json) gives synthetic rows of case name, host attachment, reported command family and medium. Vary active use independently. Exercise every attachment with both an eligible device and protected system backing from the first proof. Add native sanitised captures as they become available.
- [assessment.json](fixtures/assessment.json) gives eleven grading witnesses and a zero-long-byte case. Check grade and disclosure text independently of order completion, current contents and delivery.
- [menu.json](fixtures/menu.json) declares the intended ordering, H-only rows and exclusions. It is future evidence. Do not build this menu in front of direct input.

## Reproduce the direct order

Run `python3 -IB -m unittest discover -s tests/engine -t . -v`. [bench.py](bench.py) substitutes only controlled observations and access in the local journey. Its targets are regular files. The application executes GNU dd and compares actual bytes. [The device tests](test_device.py) and [topology tests](test_topology.py) isolate rejection decisions. [The assessment tests](test_assessment.py) use known answers independent of the command runner.

[The guest exercise](guest/exercise.py) is only for the offline station launched by [CI](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.28/.github/workflows/direct-order.yml). It requires its dedicated virtual kernel flag, a specific file-backed hardware inventory and PID 1 as its parent. Use the container and QEMU command in the workflow, never launch the internal script on a station. Its PTYs exercise ordinary account to sudo, loose and installed entries, boot, active swap, named data mounts, busy mounts, competing claims, direct transfers, GPT and ext4, two Skips, End and competing orders. [The trace guard](guest/trace_guard.py) distinguishes a capability query from a discard request. A regular-file pass cannot establish these kernel behaviours.

Check [command](test_command.py), [procedure](test_procedure.py), [transfer](test_media.py), [output](test_output.py), [health](test_health.py), [layout](test_filesystem.py) and [packaging](test_package.py) controls before changing any corresponding observation or policy. Keep the old API-dependent suite with its [original runtime](https://github.com/Julesc013/disktest/tree/v0.9.0-rc.23/tests/engine).

## Test the downloaded program

Use a trusted checkout that builds the same application and README as the release. Run these checks unprivileged from the root. Supply one exact filename per command. The first command covers the checkout, launcher and builder. The other three compare the supplied file with a fresh build before loading it and exercise the runtime suite with the package as the import source.

```sh
python3 -IB -m unittest discover -s tests/engine -t . -v
python3 -IBS tests/engine/fixtures/packed_suite.py /path/to/DiskTest-0.9.0-rc.28.pyz
python3 -IBS tests/engine/fixtures/packed_suite.py /path/to/DiskTest-0.9.0-rc.28-source.zip
python3 -IBS tests/engine/fixtures/packed_suite.py /path/to/DiskTest-0.9.0-rc.28-setup.zip
```

The [replay](fixtures/packed_suite.py) uses a private copy of the checked bytes. It checks the application import paths, reports the module count and rejects an unexpected skip. The package, scaffold, activation and setup modules run in checkout discovery. Publication tests require the full repository. [Setup controls](test_setup.py) build from curated files and use disposable prefixes. [Activation controls](test_activation.py) interrupt fresh installs and upgrades before repeating recovery. The package replay uses synthetic observations and temporary files. The separate guest exercises the real launchers and kernel operations.

## Mixed-controller Linux guest

Reproduce from the repository root in a disposable Linux environment with Docker and a working Debian package mirror for the image build. The running guest is offline. The container has no inherited device or host directory mounts. Use [the workflow](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.28/.github/workflows/direct-order.yml) for the current launch conditions.

```sh
set -o pipefail
docker build -t direct-guest -f tests/engine/guest/Dockerfile .
docker run --rm --read-only --network none --cap-drop ALL --security-opt no-new-privileges --tmpfs /tmp:rw,nosuid,nodev,noexec,size=2560m direct-guest | tee console
```

The harness first checks the synthetic station marker, inventory, QEMU models, capacities and driver ancestry. Failure before this point is a guest construction problem. The original 14 virtio-scsi devices and the additional fault device stay separate from eight SAS, one AHCI, one USB and one NVMe unit. For a full source order, type the absolute device path at the unmodified launcher’s prompt. For the eight simultaneous SAS orders, start each PYZ with no order arguments and type the kernel name. Check the proposed HDD default and device before accepting Start, then verify the stored input and final bytes. Require eight `Verified full SAS order` lines, the final overlap confirmation and `DISKTEST_SYNTHETIC_COMPLETE`. Compare both guest package hashes with the [release evidence](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.28/docs/0.9.0/QUALIFICATION-STATUS.md#rc28-software-review) when checking the published release.

After the 27 orders used for the release, `dev` adds a return test on a throttled 4K-sector read. Send Skip at the first progress report and Resume after the return health check. Compare both command lengths and the final receipt with the [per-process kernel offsets](guest/trace_guard.py). Require `Verified resumed read against kernel offsets` with the confirmed prefix, remainder and total. A prefix from one process and a matching suffix from another must fail even if the sums agree.

A separate 32 MiB file uses [QEMU blkdebug](https://www.qemu.org/docs/master/devel/testing/blkdebug.html) to fail reads at byte 8,388,608. Before running DiskTest, verify an actual Linux EIO there and readable sectors at zero and the centre. Require two failed transfers with a health check after each, a retry from the unconfirmed byte and final health on End. Even with a verified sample, the unresolved operation must leave the order incomplete and the drive without a grade. Compare [the diagnostic index](../../tools/order_index.py) against all 29 assessments and check the earlier refusals separately. The reader lives outside the shipped application.

## Workshop regressions

- [Direct intake](test_start.py) checks a lost review, an unavailable test log, a missing tool, a live writer and changes of identity or use. Rebinding uses clean, missing and changed serials.
- [SMART evidence](test_workshop_health.py) includes standard ATA device statistics, SCSI verification and pending defects, unsupported queries, invalid values and an adverse supplement to a clean first page.
- [Station journey](test_workshop_journey.py) uses invented readings in previously observed formats, actual parsing, a virtual process tree, scripted input, real regular-file sample and GNU dd. Mount release and raw acquisition are substituted. The offline guest owns those kernel checks.
- [Outcome evidence](test_receipt.py) distinguishes a cancellation from a helper failure on the same last byte. The guest compares the separate diagnostic record with the test log for each completed and interrupted order. [Publication controls in the full checkout](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.28/tests/engine/test_publication.py) reject missing, duplicate and short SAS measurements.

## Additional checks on the released application

[Station population](test_population.py) supplies private block and mount observations with 0, 1, 8, 11, 16 and 24 disks. The last neighbour has lost its device number. Additional cases pair the selected unit with a boot disk whose device number or graph is unreadable. A matching world-wide identifier blocks testing. An unrelated peer remains isolated. Each populated case compares a named disk with a live-root twin. The real Linux parser checks the simulated mounts and block graph. Initial name resolution, access to media and health use the file fixture. This covers direct selection independently of B15.

[Assessment](test_assessment.py) includes 1,536 combinations of initial and final observations, long coverage, verified sample, acceptance of absent health, settlement, uncertainty and order completeness. [Overnight retry](test_procedure.py) advances a simulated clock through 12 hours of repeated command failure and requests End. Each retry must cover the same unconfirmed range. No failed attempt can manufacture a transfer or a PASS.

Run `python3 -IB tests/engine/fixtures/parallel_probe.py` separately. This [file-only test](fixtures/parallel_probe.py) starts groups of 1, 8, 11 and 16 independent processes. Each group meets immediately before dispatch. Every job checks its own content and transcript after a real GNU dd transfer. This checks process overlap in the CLI. The guest separately tests isolation with a slow peer. Neither is an overnight physical run.

## Independent GPT observation

From the repository root run `python3 -IB tests/engine/fixtures/gpt_probe.py` on Linux with `wipefs` available. The script accepts no target. It creates six private 32 MiB sparse regular files with 512-byte synthetic geometry, queries only those files using the no-action inspection mode and checks their contents did not change. It records detected signatures alongside the known backup header and entry-array markers. It does not create a loop device, mount a filesystem, issue an erasure or invoke DiskTest.

Probe output depends on the installed tool. The key control is an image containing both entry arrays with no headers. Compare that with a blank image. Absence of recognised signatures cannot establish that the intended metadata extents were cleared. The [guest exercise](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.28/docs/0.9.0/rc14/PROCEDURE.md#temporary-partition-and-file-test) must also prove actual child binding, ext4, release, removal of both GPT copies and scoped persistence on both supported sector sizes.
