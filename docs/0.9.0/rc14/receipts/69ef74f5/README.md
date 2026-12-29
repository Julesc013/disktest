# DiskTest 0.9 RC20 software review

Three independent reviewers approved all nine software gates on [69ef74f5](https://github.com/Julesc013/disktest/commit/69ef74f586036d25b2f1d0777265aaf6cd32bd02). They separately rejected [24858fcb](https://github.com/Julesc013/disktest/commit/24858fcbbc39cad23660f9b24b6a71d682235d35). The review covers a prerelease for Linux. No physical drive was qualified.

| Responsibility | Decisions | Original findings | Recheck |
| --- | --- | --- | --- |
| Operator controls, reports and overlapping orders | [G1](G1.json), [G5](G5.json), [G8](G8.json) | [Operator rejection](operator-first.json) | [Operator review](operator.json) |
| Settings, terminal identity, effect ownership and coverage | [G2](G2.json), [G3](G3.json), [G4](G4.json) | [Station rejection](station-first.json) | [Station review](station.json) |
| Distribution, qualification and publication | [G6](G6.json), [G7](G7.json), [G9](G9.json) | [Delivery rejection](delivery-first.json) | [Delivery review](delivery.json) |

## What broke during review

The first launcher supplied a separate terminal device for standard input. Its identity did not match standard output. The parent directory denied access to the ordinary technician after privileges were dropped. Ctrl+C could also terminate a child that was still handling the operator's pause. The [new test](../../../../../tests/engine/test_distribution_entry.py) failed before the [correction](https://github.com/Julesc013/disktest/commit/882460358f681b897b8ae86f185a045b445a1718). A separate [guide correction](https://github.com/Julesc013/disktest/commit/69ef74f586036d25b2f1d0777265aaf6cd32bd02) links to a virtual machine fixture deliberately excluded from the user ZIP.

Rechecks used the real terminal guard in a pseudo-terminal, an ordinary disposable installation, substitute release metadata and simulated sudo. The new handoff preserved foreground identity and access to settings even under umask 077. Both Resume and End reached the foreground child. Incorrect identities, malformed or incomplete input, cancelled consent and failed setup did not reach selection. These controls do not establish actual sudo policy, access to GitHub from a workshop network or support for executable temporary files on a particular host.

## From download to installed release

The [activation replay](activation.json) used the published RC15, RC16 and RC19 installer files and a build from the reviewed tree. A single changed version declaration, eight changed modules and an edited inactive release each allowed a separate RC20 activation. Hashes and modes of the old tree survived cleanup and uninstall. A clean RC19 activation rolled back and upgraded again. A separate review confirmed that restoring an already edited tree reports verification attention.

An [ordinary invocation](ordinary.json) also passed with a standalone portable file, spaces and non-ASCII names, a relocated portable prefix, and an explicit repair after loss of launcher configuration. All 81 application and setup inputs matched across the checkout, extracted installer, portable file and source tarball. The tarball contains one additional generated build record. Installing that form can retain a separate same-version directory when switching formats. The wheel remains for ordinary Python environments. Six upgrade checks cover RC4, RC15, RC16, RC17, RC18 and RC19.

The [development workflow](https://github.com/Julesc013/disktest/actions/runs/52634201188) checks this exact review input. The [superseded run](https://github.com/Julesc013/disktest/actions/runs/52633352866) was cancelled after the first rejection. The release workflow repeats qualification on the separate sealed commit before it can publish. Public downloads require their own verification after publication.

## Hosted results

All 31 [development jobs](https://github.com/Julesc013/disktest/actions/runs/52634201188) passed. The [receipt and measurements](hosted.json) identify the exact source, jobs, archives and rehearsal checks. Each of nine Python environments ran 1,404 tests. The hosted checks verified 63 command-line reports and 144 Linux reports across twelve userspaces. The rehearsal covered 38 virtual boots, 73 terminal orders, four payloads and six predecessor installations. All four distribution hashes matched local builds at the same commit.

The separate local suite had no failures or errors. Missing e2fsprogs skipped three filesystem checks, so the local qualification tool rejected that report. The hosted result includes the native cases. No software run qualifies a physical station.
