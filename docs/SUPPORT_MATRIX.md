# DiskTest support envelope

This matrix describes the implemented product and its declared qualification boundaries. Its exact-source software validation is tracked in [qualification status](0.9.0/QUALIFICATION-STATUS.md) and the selected release's permanent validation asset. **Physical qualification of the workshop's hardware remains pending** until completed records name the bench, controller/firmware, tools, target classes and results. A technical PASS applies to the selected procedure and obtained evidence; it is not a guarantee of future reliability or acceptance by an intended storage system.

Consult the [qualification record](0.9.0/QUALIFICATION-STATUS.md) for exact executed environments and the [roadmap](ROADMAP.md) for separate booted-guest and native-port work. Userspace images do not establish actual distribution-kernel, SELinux, controller or physical support.

## Runtime and deployment

| Area | Implemented scope | Boundary |
| --- | --- | --- |
| Host | Linux, standard-library Python 3.8 or newer, a trusted root-owned installation and installed native utilities | Executed interpreter/tool versions are those in the release receipt; syntax compatibility does not certify every OS/tool combination |
| Deployment | Complete source directory or portable pyz with a shared runtime; no daemon, service, database, network access or Python package installation needed for ordinary use | Development tests, terminal-cell verification and release tooling have separate dependencies |
| Operator interfaces | Keyboard and line-mode Review with Options, Details, Change drive, Help and Quit; explicit command-line invocation; plan-only review; target-free doctor; synthetic demonstration | No GUI, remote array orchestration or automatic package installation |
| Configuration | Typed optional preferences and restrictive, source-labelled JSON policy | Preferences cannot persist approval, target identity, exceptions or destructive consent; policy cannot add native commands or override hard gates |
| Concurrency | Separate independent-device processes; cooperative local endpoint, identity and relevant controller ownership | No remote fencing or global HBA queue/power/thermal/bandwidth scheduler; actual safe concurrency is a bench measurement |
| Evidence | Exact command results, captured-observation provenance, independently selectable activity logs and settings-recovery sidecars and qualification JSON, separate required/completed coverage and source-bound release reports | Command metadata is not cryptographic executable attestation; unknown versions remain unknown; saved records do not authorize crash resume or import old completion |
| Installation and inventory | Previewed user/custom/system/portable installation, explicit Bash/Zsh hooks, independently owned products and explicit advisory inventory and journal-first internal inventory | External providers/configuration remain externally owned; inventory text never supplies target authority; core external advisory providers run with an identified ordinary account, never engine root authority; direct root without one uses the stock/kernel route |

## Environment-specific software qualification

RC6 is now [published and independently verified](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.6) at `5ae4c4f2290a333af066dacf7b028a1c1580580e`. The [original publication and download evidence](0.9.0/rc6/receipts/publication-5ae4c4f/README.md) retains its final source, seven assets and safe entry checks. The table below retains the preceding identical-runtime authored-source execution at its own commit.

RC6 integrated source `91f190e` passed its [complete hosted qualification](https://github.com/Julesc013/disktest/actions/runs/48206606477). The table describes that executed software scope. The separately retained [platform and pinned-fio receipts](0.9.0/rc6/receipts/platform-and-fio/README.md) bind `ccd9cb1` and the identical complete RC6 runtime. Historical RC5 results, including the 2,193-method review at `7e0b6d4`, retain their original source and are not counted as RC6 execution. The release workflow repeats validation against the final candidate commit; the selected release's permanent `VALIDATION.json` records that exact source. See the [qualification record](0.9.0/QUALIFICATION-STATUS.md) and [current RC6 status](0.9.0/rc6/STATUS.md).

| Environment | Executed RC6 scope | Not established |
| --- | --- | --- |
| CPython 3.8–3.15 | Full 2,219-method suite and 44 synthetic CLI scenarios for each of eight pinned stable series; zero failures/errors/skips | Every future Python/platform combination |
| CPython 3.16.0a2 | Same full experimental lane passed | General preview-series compatibility |
| CPython 3.8.0, Linux AArch64 | Six source-entry smoke checks on exact Python 3.8.0; 12 source/portable checks on native Linux AArch64 | Full floor/ARM storage matrix |
| CPython 3.7.17, native Darwin ARM64 | 12 source/portable below-floor refusals and six source-entry Darwin refusals, all before target access | Native macOS storage support or Python below the floor |
| Debian 12/13, Ubuntu 24.04 | Named source/portable/managed userspace and native-file controls | Independent booted kernels and physical controllers |
| Arch Linux, Fedora 44, Rocky 9/10, Alpine 3.23 | Same declared named userspace and available-tool controls | SELinux enforcing systems, vendor kernel and actual bench |
| UBI 8/9/10 | Reduced RHEL-family userspaces and declared available-tool controls | fio/ext4 absent in these lanes; actual RHEL host not certified |
| SystemRescue 13.03 | Extracted verified ISO userspace, delivery/available file utilities | fio absence explicit; no boot, controller or overlay/persistence qualification |
| fio 3.43 and pinned development snapshot | 61 disposable-file controls and nine named native runtime methods passed for each exact source build | Every fio version/build, physical behavior or production approval of the development snapshot |
| Windows, BSD, other native Unix | Native storage backends not provided | All native target access and effect qualification |
| Physical workshop | Named hardware/operator procedure only | No physical acceptance from synthetic or regular-file results |

Required full software lanes ran actual Python interpreters; userspaces shared the hosted Linux kernel. Ordinary-user routes, four formats and the isolated administrator-owned disposable installation lifecycle were exercised. No native DEB/RPM or external package repository is claimed.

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

The specialist cap is derived policy, not a saved override. It survives step selection, approval binding and execution checks. Complete local work with only intended-system obligations outstanding returns `stop-local`, exit 4, with those obligations retained. Other missing requirements, warnings or findings still prevent that local-completion result; actual media, thermal, path and unsafe-stop states retain precedence. Explicit forbidden requirements are not satisfied by a read. A site rule requiring another station, unknown ownership or an unusable endpoint still prevents local surface I/O.

Reviewed exact site-part equivalence is implemented; an operator's `--brand generic` annotation cannot erase observed EMC/Sun/3PAR evidence. The trusted record and explicit target-session review do not change measured identity or bypass technical/site restrictions. Explicit `--self-test short` is now distinct from the default and remains a requirement even if not permitted. See the [adaptive procedure decisions](0.9.0/rc5/ADAPTIVE-PROCEDURE-DECISIONS.md).

## Geometry, protection and workload semantics

The program uses capability and observed endpoint conditions rather than assuming that a sector-size label alone establishes a usable path. Native capacity, Linux logical/physical data geometry and separate protection metadata retain their own units.

| Feature | Software behavior | Claim excluded |
| --- | --- | --- |
| Positive logical block length divisible by 512 with corroborated geometry | Exact aligned ranges and tails through the verified Linux block path; physical 8 KiB is not a blanket prohibition | Every unusual logical size, host transfer buffer or filesystem backend is supported |
| Native SMART capacity | Optional reported block count must be an exact positive integer, with its own exact positive logical length and byte capacity; checked product must agree within the signed 64-bit bound | Substituting host geometry for missing native fields, adding PI bytes, or inferring a usable Linux endpoint |
| Unexposed 520/528 or sg-only native format | Bounded useful diagnostics and handoff without conversion | Structured sg_readcap READ CAPACITY(16) human-output interpretation is implemented for optional diagnostics; unsupported formats stay explicit. A binary CDB decoder and active native surface I/O through a new generic SCSI reader remain unimplemented |
| Reported PI type/length and kernel integrity controls | Bind known values to identity and revalidate preservation | Complete generation, transport and verification of end-to-end protection tags |
| ATA security observations | Preserve known enabled/locked/frozen/raw fields and reject contradictory or changed evidence | Complete TCG/Opal key, locking-range or encryption validation |
| Full zero write | Exact accepted and persisted bytes are accounted separately | Independent readback, secure sanitization or hidden-media coverage |
| Full read | One exact read stream; a supported asynchronous engine may use an equivalent read-only fallback | Full payload write, independently measured optimal queue depth or parallel segmented reads |
| Optional discard | Exact approved range through the existing `blkdiscard` contract, no outward rounding or forced alternative | Sanitization, automatic SCSI UNMAP/NVMe DSM retry or proof of physical zeroes |
| Conditional extended self-test | Where firmware tests are permitted, supported long fallback included in the reviewed default short-test scope; run only when no full host pass completes, with fresh completion evidence and ordinary activity checks | Firmware-test starts under specialist preservation, host read/write/compare coverage or satisfaction of an unavailable explicit host requirement |
| Interruption | Retained reported progress, separate output/progress ages, managed PID/group/task observations, confirmed-pause accounting and recording status; same-worker controls and safe default-No quit | Discovery of unobserved actors, guaranteed kernel D-state exit, destructive rollback, automatic crash resume, or status as proof of coverage/hardware quiescence |

## Release evidence and acceptance

The [0.9 requirement map](0.9.0/REQUIREMENT-STATUS.md) records the retained 129 requirements, implementation/test references and explicit conditional dispositions. The [qualification method and 0.8.3 baseline](QUALIFICATION_0.8.3.md), inherited [requirements crosswalk](REQUIREMENTS_CROSSWALK.md), [0.8.4 work record](WORK_0.8.4.md) and [0.8.5 work record](WORK_0.8.5.md) retain their historical source and scope. The permanent validation asset for the selected release records the checks actually run against that packaged version; the presence of a test or a historical receipt does not establish a current pass.

Explicit settings-only reader mappings for stable 0.9.0 and 1.0.0 are now prepared in `saved_settings.py` and covered by focused migration tests. RC5 and older readers continue to reject future stable records. The stable publication workflow now watches the actual `disktest_core/version.py` owner on `main`; source-bound validation and release-readiness gates still precede publication. The isolated rehearsal exercised distinct-version packages and settings-only migration. Stable-source, final deployment and physical acceptance remain separate. See the [stable acceptance protocol](0.9.0/STABLE-ACCEPTANCE.md).

Physical compatibility should be advertised only for completed rows in a named bench record. Keep untested hardware classes explicit, preserve unresolved observations, and update the support record after a relevant runtime, kernel, utility, controller or firmware change.
