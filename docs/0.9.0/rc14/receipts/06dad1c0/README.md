# DiskTest 0.9 RC15 software review

[Reviewed application](https://github.com/Julesc013/disktest/commit/06dad1c00bc79643b98073f6e582929a589f03f2) · [Application runs](https://github.com/Julesc013/disktest/actions/runs/52406537462) · [Interactive upgrade](https://github.com/Julesc013/disktest/actions/runs/52407275894) · [Independent rebuild](https://github.com/Julesc013/disktest/actions/runs/52416250281) · [Measured results](verification.json)

The command used at the bench previously entered an offline demonstration and returned a result for a fictional 16 KiB file. The existing guest test gave the launcher a separate switch and supplied a station designation. Both choices concealed the first-run problem. The new [entry tests](https://github.com/Julesc013/disktest/commit/cb2f9cbe2da92d2227c65f0374e8989c4a60cfe5) failed on both paths before implementation.

The default sudo entry on a managed system installation now opens the physical selector. When no station policy exists it can identify local adapters and ask which are dedicated. No selection or test follows from adapter confirmation alone. A failed scan can be repeated. An absent or excluded device cannot be replaced by a fictional one. The [connection requirements](../../../../SUPPORT_MATRIX.md) and the [workshop checklist](../../../../INSTALLATION.md#workshop-station-checklist) still apply. Read and Extended SMART can overwrite approved samples.

## Independent reviews

| Subject | Gate decisions |
| --- | --- |
| [Evidence, terminal controls and integration](operator.md) | [G1](G1.json), [G5](G5.json), [G8](G8.json) |
| [Settings, selection and custody](station.md) | [G2](G2.json), [G3](G3.json), [G4](G4.json) |
| [Packaging, compatibility and instructions](delivery.md) | [G6](G6.json), [G7](G7.json), [G9](G9.json) |

The three independent reviewers accepted the application for a software release candidate. Their decisions bind this source only. Package digests in the review describe private builds. Use the release checksums when installing.

## What reached the virtual disk

- The [order guest](https://github.com/Julesc013/disktest/actions/runs/52406537462/job/162107802989) started the installed command through sudo with no option and no initiator file on the Read boot. The technician confirmed the detected adapter, selected a drive and approved the order separately. The controller observed all 65,536 sectors on the 32 MiB image. A complete image comparison after shutdown confirmed only the 512-byte sample had changed.
- For Write, the image began with a recognised MBR and nonzero content throughout the remaining space. An independent comparison found the entire 32 MiB zeroed after shutdown. The firmware orders checked a passing result and a separate expected failure. A prior open writer prevented selection. Competing writers were blocked at approval and review. The installed verifier rejected the opposite grade.
- The [transport guest](https://github.com/Julesc013/disktest/actions/runs/52406537462/job/162107802854) upgraded a system installation through the RC14 shortcut, rolled back, upgraded again and checked activation in Bash, dash, Zsh and fish. The [recovery guest](https://github.com/Julesc013/disktest/actions/runs/52406537462/job/162107802825) covered eleven boots, including interruption and competing use. The three suites exercised 38 isolated boots in total.
- A separate private-prefix session downloaded the published RC14 ZIP, checked its digest and installed the earlier version. The installed shortcut rejected the wrong digest, retained RC14 when the operator pressed Enter, selected RC15 after APPLY and passed its smoke check. Only the later public download verification establishes release identity.

The full checkout passed 1,327 methods on each of the nine interpreter versions. Local discovery initially lacked guide targets and four archived ATA captures. Restoring the unchanged Git blobs resolved all six affected methods. The three native ext4 checks unavailable locally passed on all nine hosted interpreters. Interpreter executions overlap in scope and do not represent different physical devices. No physical disk, controller firmware, site policy or long-duration field result is certified here.
