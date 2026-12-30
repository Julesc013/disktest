# DiskTest 0.9 RC20 public delivery

**G10 passed.** GitHub published [v0.9.0-rc.20](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.20) on 30 December 2026 at 11:56:14 AEDT. The tag and main resolved to [d32136ae](https://github.com/Julesc013/disktest/commit/d32136ae2fc656fc0ad548ba07356a4fcaa459a0) during verification. The latest stable release was [0.8.5](https://github.com/Julesc013/disktest/releases/tag/v0.8.5). The checks covered anonymous downloads, software installation and simulated work. They did not qualify a physical station.

[Publisher](candidate-publication.json) · [Public verification](postpublication-verification.json) · [Independent review](g10-independent.json) · [Delivery evidence](delivery.json) · [Run and install](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.20/docs/INSTALLATION.md)

## Review and promotion

- Three reviewers first rejected the temporary handoff and then approved [G1–G9](../69ef74f5/README.md) on [69ef74f5](https://github.com/Julesc013/disktest/commit/69ef74f586036d25b2f1d0777265aaf6cd32bd02). The [remaining changes](https://github.com/Julesc013/disktest/compare/69ef74f586036d25b2f1d0777265aaf6cd32bd02...d32136ae2fc656fc0ad548ba07356a4fcaa459a0) covered documentation, evidence and the release register. The drive procedure stayed at RC19.
- The reviewed source passed [all 31 development jobs](https://github.com/Julesc013/disktest/actions/runs/52634201188). The exact sealed commit passed [preflight](https://github.com/Julesc013/disktest/actions/runs/52640378322). [Sealed development verification](https://github.com/Julesc013/disktest/actions/runs/52640378295) and the [publication run](https://github.com/Julesc013/disktest/actions/runs/52640440868) then overlapped. All 31 and 33 jobs respectively passed. The release workflow performed its own qualification before publication.
- Each of nine Python versions ran 1,404 methods. The application checks covered 63 CLI reports, 144 reports from twelve Linux environments, 73 terminal pairs and 38 virtual boots. The installed transitions included RC4, RC15, RC16, RC17, RC18 and RC19. The separate companion run passed 142 tests. The Adaptive LSBLK 2.0.0 distribution was unchanged.
- Rebuilt with `python3 -B tools/build_formats.py --output-dir ../builtsealed` at the tag. All four local payload digests matched the public release. The hosted development and candidate builds agreed on those four files and the delivery manifest. The candidate checksum index and validation record matched the files downloaded from the release. Rechecked 0.8.5 and RC7 through RC19 with their existing release and asset identities.
- The [independent G10 record](g10-independent.json) covers the published assets and adverse controls. Run `python3 -B tools/release_readiness.py --check` on the tag. This additional record changes tracked inputs on dev, so that branch has an open development register.

## Additional user journeys

After downloading all seven public files, compared sizes and SHA-256 with GitHub metadata and verified the checksum index. Compared the 81 station inputs with the release manifest. Ran 71 commands in 33.068 seconds with 60,324 KiB maximum child RSS. The command list in [delivery.json](delivery.json) includes deliberate refusals. Used only disposable directories and ordinary accounts for this repeat.

1. From each application entry run `python3 -IBS ENTRY --version`, a fictional order with `--scripted verify --report`, then `setup --prefix TEMP --scope user --dry-run`. Confirm no prefix was created. Apply in a private prefix, check the installed command and `doctor --smoke`, update from PYZ and ZIP and check compatibility status.
2. Start with an RC15 installation. Change the version file, then in a separate copy substitute all eight different RC16 application files. Repeat with an edited RC15 retained behind RC19. Check the refusal for an incorrect digest. Apply RC20 from the portable file without a checksum sidecar. Check smoke, cleanup and uninstall against the original hashes and modes. On a separate clean installation verify RC19 rollback and a second activation.
3. Use a fresh home for each of the checkout, GitHub source ZIP, installer ZIP, source tarball and portable file. Run ordinary Python without options in a pseudo-terminal. Exit at the menu. Decline temporary and system entry before elevation. Cancel personal setup, confirm no prefix was created and then accept a personal plan. The portable case displayed the preserved RC15 path before consent. All installed versions and smoke checks agreed. Interactive tests took 17.504 seconds with 27,840 KiB maximum child RSS.
4. Check paths containing spaces and Unicode, move a portable installation and confirm smoke. Remove the active launcher configuration in another test prefix, use the installed command to report drift and explicitly repair from the new portable file. The extracted source tarball had 88 planned actions, compared with 87 for the other primary forms. Its extra build record can leave a second identity.
5. Run the handoff from the public portable file as an ordinary account with the live HTTPS delivery manifest. Substitute the technician identity and process launch. The 81 unchanged inputs reached simulated setup in both modes. A one-byte difference stopped the handoff before launch. The simulation returned a deliberate failure code to avoid starting the station.

## Published files

| File | Bytes | SHA-256 |
| --- | ---: | --- |
| [DELIVERY_MANIFEST.json](https://github.com/Julesc013/disktest/releases/download/v0.9.0-rc.20/DELIVERY_MANIFEST.json) | 18,088 | `a93148aad64852ab3b795ce90e59209b3ca4cef0579e21028041e7ec682b0484` |
| [DiskTest-0.9.0-rc.20-python.zip](https://github.com/Julesc013/disktest/releases/download/v0.9.0-rc.20/DiskTest-0.9.0-rc.20-python.zip) | 7,152,027 | `14a39e9adeb772dec8ffd3fbc37ba89aa315cdea6b1f4ac31287aac102114351` |
| [DiskTest-0.9.0-rc.20.pyz](https://github.com/Julesc013/disktest/releases/download/v0.9.0-rc.20/DiskTest-0.9.0-rc.20.pyz) | 546,765 | `9e38f7f92f3f793b1b7949d0040f8613da826a5938ce761b067dc9c8d1737c2c` |
| [SHA256SUMS](https://github.com/Julesc013/disktest/releases/download/v0.9.0-rc.20/SHA256SUMS) | 555 | `aa1ab6e9e144cf9698372a65081207347671a7f907d3a10f45439c26f08bf808` |
| [VALIDATION.json](https://github.com/Julesc013/disktest/releases/download/v0.9.0-rc.20/VALIDATION.json) | 2,146,123 | `2c626e17a15caef795a694d51f877b1233695a11eab6b8e002c44f67b0018f55` |
| [disktest-0.9.0rc20-py3-none-any.whl](https://github.com/Julesc013/disktest/releases/download/v0.9.0-rc.20/disktest-0.9.0rc20-py3-none-any.whl) | 350,574 | `22d9b2188719d1b83ae378d08c73c8c5e8708b12e7f389124c96c5d55ecf7f02` |
| [disktest-0.9.0rc20.tar.zst](https://github.com/Julesc013/disktest/releases/download/v0.9.0-rc.20/disktest-0.9.0rc20.tar.zst) | 280,998 | `80835e6fbc4960b45dfd414d45736ee89ee746d85752743cb4ebb2cf6590b033` |

## Limits

No operator device was inspected or changed. The temporary handoff used simulated sudo and a real pseudo-terminal during review. Live technician elevation and physical controller behaviour remain unverified. A changed shared launcher or modified same-identity destination still blocks replacement. Read and Extended SMART may overwrite data. [Stable acceptance](../../../STABLE-ACCEPTANCE.md) remains separate.
