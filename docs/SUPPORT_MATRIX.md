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
| RC5 preceding development baseline `692e634` | [2,128 methods per lane](0.9.0/rc5/receipts/qualification-692e634/README.md), eight pinned stable series 3.8–3.15, separate 3.16.0a2 preview and twelve named userspaces; required 61 native checks and isolated administrator lifecycle passed | Retained exact preceding-source evidence; later runtime changes require a new exact-source matrix. UBI fio/ext4 and SystemRescue fio remain absent; userspace is not booted kernel or physical qualification |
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
| Ordinary HP/HPE HDD or SSD | Common applicable metadata/filesystem/front/tail sample stages and a default full read; selected/required HDD full zeroing is restored through the ordinary gates; eligible SSD opt-in discard remains independently scoped | Normal effect, capability, preservation, ownership, approval and explicit policy checks remain required. Explicit 3PAR evidence takes precedence. SSDs retain sample-and-read without full zero | Actual sample/read or selected write/discard completion and intended-system requirements; the already-clarified full-read preference is supplied workshop policy |
| EMC/Sun/3PAR observations or the closed built-in preservation routes | Baseline observations, one qualified full logical read and final observations through an eligible ordinary block endpoint | Preserve contents/configuration; no firmware-test starts, metadata/sample writes, discard or detach. Fresh ordinary gates and explicit site handoffs still apply | Exact local read behavior on the actual path and separate specialist/destination-system acceptance |
| USB bridge | Only what authoritative identity, telemetry and the exposed endpoint support | Opaque or inconsistent passthrough remains limited or diagnostic-only | The exact bridge/firmware/transport combination; the limited fixture does not certify all USB devices |
| Unknown media type with verified block geometry | Safe read-only fallback and supported diagnostics | No automatic payload or metadata mutation based on guessed media type | Reliable classification if a different procedure is required |
| Inactive encrypted container | Permitted nonmutating reads/diagnostics | Preserve encryption metadata; no generic erasure exception, unlock, rekey or reset | Actual configuration and the authorized preservation requirement |
| ATA locked or unresolved security state | Scoped restricted or diagnostic-only behavior | Do not infer unlocked state or send security setters; exposed ATA fields are separate from unseen TCG keys | Actual state and an independently authorized specialist workflow |
| Inactive non-encrypted array/member metadata | Read-only by default; eligible scoped erasure exception only after explicit review | Current-use checks and explicit approval of the displayed scope remain required; no exception for active storage or hard OEM/protection restrictions | Actual inactive membership and valid work-order/exception authority |
| Bounded missing-health evidence after supported recovery | Independent safe work, or an eligible explicitly confirmed `H-DIAGNOSTIC-EVIDENCE` host-workload scope | Independent identity, geometry, ownership, required security observations and current activity; no actual adverse/unreliable evidence is waived; original missing health keeps final HOLD | Fresh actual evidence, the approved operations and truthful resulting coverage; a simulated continuation is not physical qualification |
| Active/mounted/swap/held/system target | Affected operations refused before work | No broad `yes`, exception or forced process termination bypasses current use | Resolve the actual consumer outside the procedure and perform fresh discovery/review |

The specialist cap is derived policy, not a saved override. It survives step
selection, approval binding and execution checks. Complete local work with only
intended-system obligations outstanding returns `transfer-local`, exit 4, with
those obligations retained. Other missing requirements, warnings or findings
still prevent that local-completion result; actual media, thermal, path and
unsafe-stop states retain precedence. Explicit forbidden requirements are not
satisfied by a read. A site rule requiring another station, unknown ownership or
an unusable endpoint still prevents local surface I/O.

Reviewed exact site-part equivalence is implemented; an operator's `--brand
generic` annotation cannot erase observed EMC/Sun/3PAR evidence. The trusted
record and explicit target-session review do not change measured identity or
bypass technical/site restrictions. Explicit `--self-test short` is now
distinct from the default and remains a requirement even if not permitted. See the
[adaptive procedure decisions](0.9.0/rc5/ADAPTIVE-PROCEDURE-DECISIONS.md).

## Geometry, protection and workload semantics

The program uses capability and observed endpoint conditions rather than assuming that a sector-size label alone establishes a usable path. Native capacity, Linux logical/physical data geometry and separate protection metadata retain their own units.

| Feature | Software behavior | Claim excluded |
| --- | --- | --- |
| Conventional and corroborated power-of-two block geometry | Exact aligned ranges and tails through the verified Linux block path; physical 8 KiB is not a blanket prohibition | Every large-logical-sector/backend combination is supported |
| Native SMART capacity | Optional reported block count must be an exact positive integer, with its own exact positive logical length and byte capacity; checked product must agree within the signed 64-bit bound | Substituting host geometry for missing native fields, adding PI bytes, or inferring a usable Linux endpoint |
| Unexposed 520/528 or sg-only native format | Bounded useful diagnostics and handoff without conversion | Structured sg_readcap READ CAPACITY(16) human-output interpretation is implemented for optional diagnostics; unsupported formats stay explicit. A binary CDB decoder and active native surface I/O through a new generic SCSI reader remain unimplemented |
| Reported PI type/length and kernel integrity controls | Bind known values to identity and revalidate preservation | Complete generation, transport and verification of end-to-end protection tags |
| ATA security observations | Preserve known enabled/locked/frozen/raw fields and reject contradictory or changed evidence | Complete TCG/Opal key, locking-range or encryption validation |
| Full zero write | Exact accepted and persisted bytes are accounted separately | Independent readback, secure sanitization or hidden-media coverage |
| Full read | One exact read stream; a supported asynchronous engine may use an equivalent read-only fallback | Full payload write, independently measured optimal queue depth or parallel segmented reads |
| Optional discard | Exact approved range through the existing `blkdiscard` contract, no outward rounding or forced alternative | Sanitization, automatic SCSI UNMAP/NVMe DSM retry or proof of physical zeroes |
| Conditional extended self-test | Where firmware tests are permitted, supported long fallback included in the reviewed default short-test scope; run only when no full host pass completes, with fresh completion evidence and ordinary activity checks | Firmware-test starts under specialist preservation, host read/write/compare coverage or satisfaction of an unavailable explicit host requirement |
| Interruption | Retained reported progress, separate output/progress ages, managed PID/group/task observations, confirmed-pause accounting and recording status; same-worker controls and safe default-No quit | Complete simultaneous all-actor status, guaranteed kernel D-state exit, destructive rollback, automatic crash resume, or status as proof of coverage/hardware quiescence |

## Release evidence and acceptance

The [0.9 requirement map](0.9.0/REQUIREMENT-STATUS.md) records the retained 129 requirements, implementation/test references and explicit conditional dispositions. The [qualification method and 0.8.3 baseline](QUALIFICATION_0.8.3.md), inherited [requirements crosswalk](REQUIREMENTS_CROSSWALK.md), [0.8.4 work record](WORK_0.8.4.md) and [0.8.5 work record](WORK_0.8.5.md) retain their historical source and scope. The permanent validation asset for the selected release records the checks actually run against that packaged version; the presence of a test or a historical receipt does not establish a current pass.

Explicit settings-only reader mappings for stable 0.9.0 and 1.0.0 are now
prepared in `saved_settings.py` and covered by focused migration tests. RC5 and
older readers continue to reject future stable records. The stable publication
workflow now watches the actual `disktest_core/version.py` owner on `main`;
source-bound validation and release-readiness gates still precede publication.
These code changes do not qualify distinct stable/1.0 packages, their delivered
migrations or physical targets. See the
[stable acceptance protocol](0.9.0/STABLE-ACCEPTANCE.md).

Physical compatibility should be advertised only for completed rows in a named bench record. Keep untested hardware classes explicit, preserve unresolved observations, and update the support record after a relevant runtime, kernel, utility, controller or firmware change.
