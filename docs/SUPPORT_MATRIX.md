# DiskTest support envelope

This matrix describes the 0.9.0 software candidate and retained supported scope. Its exact-source software validation is tracked in [qualification status](0.9.0/QUALIFICATION-STATUS.md) and the selected release's permanent validation asset. **Physical qualification of the workshop's hardware remains pending** until completed records name the bench, controller/firmware, tools, target classes and results. A technical PASS applies to the selected procedure and obtained evidence; it is not a guarantee of future reliability or acceptance by an intended storage system.

The [RC5 delivery and compatibility plan](0.9.0/rc5/DELIVERY-AND-COMPATIBILITY.md) tracks the next actual interpreter, Linux guest/userspace, rescue-boot and target-free non-Linux investigations. It does not expand the currently implemented support envelope. Rocky userspace evidence is not RHEL qualification; an extracted rescue image is not a boot test, and no Windows/macOS/BSD native runtime or device operation has been qualified at intake.

## Runtime and deployment

| Area | Implemented scope | Boundary |
| --- | --- | --- |
| Host | Linux, standard-library Python 3.8 or newer, a trusted root-owned installation and installed native utilities | Executed interpreter/tool versions are those in the release receipt; syntax compatibility does not certify every OS/tool combination |
| Deployment | Complete source directory or portable pyz with a shared runtime; no daemon, service, database, network access or Python package installation needed for ordinary use | Development tests, screenshot rendering and release tooling have separate dependencies |
| Operator interfaces | Keyboard and line-mode Review with Options, Details, Change drive, Help and Quit; explicit command-line invocation; plan-only review; target-free doctor; synthetic demonstration | No GUI, remote array orchestration or automatic package installation |
| Configuration | Typed optional preferences and restrictive, source-labelled JSON policy | Preferences cannot persist approval, target identity, exceptions or destructive consent; policy cannot add native commands or override hard gates |
| Concurrency | Separate independent-device processes; cooperative local endpoint, identity and relevant controller ownership | No remote fencing or global HBA queue/power/thermal/bandwidth scheduler; actual safe concurrency is a bench measurement |
| Evidence | Exact command results, captured-observation provenance, independently selectable activity logs and settings-recovery sidecars and qualification JSON, separate required/completed coverage and source-bound release reports | Command metadata is not cryptographic executable attestation; unknown versions remain unknown; saved records do not authorize crash resume or import old completion |
| Installation and inventory | Previewed user/custom/system/portable installation, explicit Bash/Zsh hooks, independently owned products and explicit advisory inventory and journal-first internal inventory | External providers/configuration remain externally owned; inventory text never supplies target authority; elevated launch skips user providers |

## Environment-specific RC 4 qualification matrix

| Environment | Candidate check | Qualification boundary |
| --- | --- | --- |
| CPython 3.8, 3.12, 3.15 on Linux | Full offline suite, all synthetic CLI cases and extracted package | Exact patch releases and per-method outcomes are recorded in VALIDATION.json |
| RC5 planned/implemented lane policy | Eight pinned stable series 3.8–3.15 and separate 3.16 preview; expanded Debian/Rocky/UBI userspaces | Actual new-lane qualification pending; a configured job is not a passing receipt |
| Debian 13, Ubuntu 24.04 | Source, pyz, managed lifecycle, actual doctor journals, exact disposable-file utility controls | The exact userspace images share the CI kernel |
| Arch Linux base, Fedora 44, Rocky Linux 9 | Same delivery, synthetic inspection, doctor journaling and native regular-file controls | Image digests identify the tested snapshots. SELinux enforcement, Btrfs and vendor kernels need separate evidence |
| Alpine 3.23 | Minimal musl userspace, delivery, native regular-file controls and missing-tool handling | The doctor result enumerates actually present commands |
| SystemRescue 13.03 amd64 | Exact ISO hash, extracted userspace, portable/installed entries, available real file utilities and explicit absent fio route | Boot media, persistent overlay, actual controller access and reboot persistence remain unverified |
| Physical Debian workshop | Operator and hardware acceptance procedure | Unverified until the named expendable device and actual results are recorded |

These are the required RC4 checks. Only the actual source-bound published receipt records which executions passed. In the six container lanes the regular-file controls include exact zero/read, supported direct read, fio, and temporary ext4 creation, read-only filesystem check and signature observation. SystemRescue exercises available utilities and reports absent capability explicitly. The receipt distinguishes a passed check from an unavailable operation with a missing utility and an available tool whose hardware behavior remains unverified. The sdist and wheel use Python packaging. Native deb/rpm products are not part of this RC. [Release notes](RELEASE_0.9.0-rc.4.md)

## Device and connection paths

**HP/HPE policy is already clarified:** the owner's 4 December correction and DT090-013 preserve full read as the workshop default and selected/required HDD zeroing through ordinary gates. RC5's erroneous brand-only dd hold was corrected at d500212 with focused regressions; exact-source and physical qualification remain separate. Existing fio samples, temporary metadata and eligible opt-in discard retain their ordinary effect and approval boundaries. The clarified general policy supplies no missing per-target authority or physical result. See [policy reconciliation](0.9.0/rc5/POLICY-RECONCILIATION.md).

| Class or condition | Available procedure | Required observations and restrictions | Evidence still needed on the bench |
| --- | --- | --- | --- |
| Ordinary ATA/SATA rotating disk | Applicable metadata/sample work, supported short self-test, one full zero write with persistence | Verified ordinary block endpoint, exact bounds, no active use, consistent identity/security/geometry and deliberate erasure permission | Actual adapter/HBA path, native final reports and completed/persisted byte counts |
| ATA/SATA SSD | Applicable metadata and bounded compared samples plus one full logical read | Same admission checks; final discard is opt-in and must be permitted | Actual SATA-behind-SAS/bridge telemetry, sample/read completion, cache and discard behavior where selected |
| Native SCSI/SAS HDD or SSD | Media-appropriate local procedure, supported native health/self-test observations and device-scoped synchronization | Actual block/management endpoint binding, native/kernel geometry and any protection configuration must agree | Real sense/log variants, firmware, HBA and synchronization behavior |
| NVMe namespace | Explicit namespace/controller binding, permitted samples/full read and namespace-bound synchronization | Correct NSID/controller and geometry; shared controller ownership; supported tool features and self-test capability | Actual namespace sharing, async engine, firmware and exact tail behavior |
| HP/HPE HDD or SSD | Common applicable metadata/filesystem/front/tail sample stages and a default full read; selected/required HDD full zeroing is restored through the ordinary gates; eligible SSD opt-in discard remains independently scoped | Normal effect, capability, preservation, ownership, approval and explicit policy checks remain required. The corrected route still needs exact-candidate and actual per-target qualification. SSDs retain sample-and-read without full zero | Actual sample/read or selected write/discard completion and intended-system requirements; the already-clarified full-read preference is supplied workshop policy |
| EMC/Sun or explicit specialist route | Supported identity/health diagnostics and transfer guidance | No local formatting, low-level conversion or blanket generic qualification | The separately approved specialist/destination-system procedure |
| USB bridge | Only what authoritative identity, telemetry and the exposed endpoint support | Opaque or inconsistent passthrough remains limited or diagnostic-only | The exact bridge/firmware/transport combination; the limited fixture does not certify all USB devices |
| Unknown media type with verified block geometry | Safe read-only fallback and supported diagnostics | No automatic payload or metadata mutation based on guessed media type | Reliable classification if a different procedure is required |
| Inactive encrypted container | Permitted nonmutating reads/diagnostics | Preserve encryption metadata; no generic erasure exception, unlock, rekey or reset | Actual configuration and the authorized preservation requirement |
| ATA locked or unresolved security state | Scoped restricted or diagnostic-only behavior | Do not infer unlocked state or send security setters; exposed ATA fields are separate from unseen TCG keys | Actual state and an independently authorized specialist workflow |
| Inactive non-encrypted array/member metadata | Read-only by default; eligible scoped erasure exception only after explicit review | Current-use checks and explicit approval of the displayed scope remain required; no exception for active storage or hard OEM/protection restrictions | Actual inactive membership and valid work-order/exception authority |
| Bounded missing-health evidence after supported recovery | Independent safe work, or an eligible explicitly confirmed `H-DIAGNOSTIC-EVIDENCE` host-workload scope | Independent identity, geometry, ownership, required security observations and current activity; no actual adverse/unreliable evidence is waived; original missing health keeps final HOLD | Fresh actual evidence, the approved operations and truthful resulting coverage; a simulated continuation is not physical qualification |
| Active/mounted/swap/held/system target | Affected operations refused before work | No broad `yes`, exception or forced process termination bypasses current use | Resolve the actual consumer outside the procedure and perform fresh discovery/review |

## Geometry, protection and workload semantics

The program uses capability and observed endpoint conditions rather than assuming that a sector-size label alone establishes a usable path. Native capacity, Linux logical/physical data geometry and separate protection metadata retain their own units.

| Feature | Software behavior | Claim excluded |
| --- | --- | --- |
| Conventional and corroborated power-of-two block geometry | Exact aligned ranges and tails through the verified Linux block path; physical 8 KiB is not a blanket prohibition | Every large-logical-sector/backend combination is supported |
| Unexposed 520/528 or sg-only native format | Bounded useful diagnostics and handoff without conversion | Active native surface I/O through a new generic SCSI reader |
| Reported PI type/length and kernel integrity controls | Bind known values to identity and revalidate preservation | Complete generation, transport and verification of end-to-end protection tags |
| ATA security observations | Preserve known enabled/locked/frozen/raw fields and reject contradictory or changed evidence | Complete TCG/Opal key, locking-range or encryption validation |
| Full zero write | Exact accepted and persisted bytes are accounted separately | Independent readback, secure sanitization or hidden-media coverage |
| Full read | One exact read stream; a supported asynchronous engine may use an equivalent read-only fallback | Full payload write, independently measured optimal queue depth or parallel segmented reads |
| Optional discard | Exact approved range through the existing `blkdiscard` contract, no outward rounding or forced alternative | Sanitization, automatic SCSI UNMAP/NVMe DSM retry or proof of physical zeroes |
| Conditional extended self-test | Supported long fallback included in the reviewed default short-test scope; run only when no full host pass completes and continued testing is permitted, with fresh completion evidence and ordinary activity checks | Host read/write/compare coverage or satisfaction of an unavailable explicit host requirement |
| Interruption | Owned-worker pause/resume where possible; confirmed quit with a safe No default; truthful boundary/firmware semantics; quiescence before conflicting work; matching saved settings for a fresh approved run | Guaranteed kernel D-state exit, destructive rollback, automatic crash resume or carrying old coverage into a new run |

## Release evidence and acceptance

The [0.9 requirement map](0.9.0/REQUIREMENT-STATUS.md) records the retained 129 requirements, implementation/test references and explicit conditional dispositions. The [qualification method and 0.8.3 baseline](QUALIFICATION_0.8.3.md), inherited [requirements crosswalk](REQUIREMENTS_CROSSWALK.md), [0.8.4 work record](WORK_0.8.4.md) and [0.8.5 work record](WORK_0.8.5.md) retain their historical source and scope. The permanent validation asset for the selected release records the checks actually run against that packaged version; the presence of a test or a historical receipt does not establish a current pass.

Physical compatibility should be advertised only for completed rows in a named bench record. Keep untested hardware classes explicit, preserve unresolved observations, and update the support record after a relevant runtime, kernel, utility, controller or firmware change.
