# W10 — Physical and company qualification

**Status: NOT RUN in this build environment.** The released synthetic, regular-file and process tests are engineering evidence. They are not measurements of the workshop's drives, HBAs, caches, firmware, protection tags, encryption configuration or destination arrays. This document and the companion JSON template provide the repeatable physical qualification procedure and acceptance record. The [stable acceptance protocol](0.9.0/STABLE-ACCEPTANCE.md) defines the required inputs, named support envelope, operator pilot and release decision.

**RC14 planning update · 20 December 2026.** The [new procedure](0.9.0/rc14/PROCEDURE.md) and [decision register](0.9.0/rc14/DECISIONS.md) govern the successor. Until cutover the launcher runs the failed RC13 reference. Never run it on a physical target under this guide. Record the exact build, rule and procedure for each future evaluation. The older examples below describe historical options only.

## 1. Establish the support envelope

Qualify a named bench configuration and supported device class. Record the script version and SHA-256, Linux distribution/kernel, Python version, utility versions, HBA/controller model and firmware, connection/bridge, namespace or LUN, and the intended storage system. Use the actual installed build that will be deployed. A later script, kernel, firmware, controller or significant utility change requires a documented impact review and the affected checks again.

Use dedicated expendable workshop media with permission to replace their host-visible contents. Keep production arrays, mounted systems and customer data outside destructive qualification. This is authorization to run the generated, reviewed procedure; it is not authorization to change sector format, PI mode, encryption/key state or firmware.

Record an actual manufacturer/model/serial/WWN from both the physical label and independent device observations. A filename, `/dev/sdX` letter, test history from a neighboring disk, or an assumed factory configuration is not identity evidence. For namespace devices, record the controller identity and namespace ID independently.

## 2. Define the intended starting and ending state

Treat the received, independently observed format as the required preserved configuration unless the authorized work order says otherwise. Do not claim that the observed state is factory-original merely because the drive appears unused.

Before the first destructive command, record exact capacity bytes, logical/physical data block sizes, native block count if available, SCSI PI type and protection bytes per logical block, and exposed kernel integrity settings. For ATA, retain the raw security state and known enabled/locked/frozen/password-level observations. For an encrypted container or enterprise member label, record the detected signature and the selected preservation restriction. For NVMe record namespace geometry and identifiers. A SED-capable model or a Security Receive/Send capability does not prove actual encryption/key/locking state.

Disktest does not perform FORMAT UNIT, Format NVM, sector conversion, sanitize, crypto erase, PSID/revert, unlock, password changes, encryption-key changes, firmware updates or controller reset. Explicit site restrictions and EMC/Sun specialist routes still apply. The owner already clarified HP/HPE's full-read workshop default: applicable samples/metadata remain in the common procedure, explicitly selected/required HDD zeroing uses ordinary gates, and eligible SSD discard remains opt-in. The RC5 brand-only full-zero dd and dependent-compare regression was corrected at d500212; qualify the actual candidate and target rather than reusing an earlier source's receipts. See [policy reconciliation](0.9.0/rc5/POLICY-RECONCILIATION.md). Each real effect still requires applicable per-target authority and admission; no CLI acknowledgement bypasses an actual site restriction, preservation rule or active-use hold. SSDs retain their common sample-and-read procedure without a full zero stage.

The ordinary permitted HDD zero write destroys logical data; temporary GPT/ext4 steps also change host metadata. They do not reconfigure the low-level disk format. The final record must distinguish preserved device configuration from intentionally replaced contents. If a work order requires preserving existing content or layout, use only the permissible nonmutating plan. Do not approve an incompatible generated destructive plan.

## 3. First run on a bench

Run the target-free doctor and retain its output. Resolve missing mandatory tools through the organization's normal package management. Do not substitute an unknown binary merely because it has the same name.

Select one expendable target. Review the device card against the physical label, explicitly select an appropriate operator file level and a destination on a different physical device (the RC9 and prepared stable default is None; the independent private Debug journal remains on; absent evidence cannot complete a required qualification record), and inspect the generated plan and exact command preview. For RC14 confirm Auto resolves to one ordinary HDD zero with persistence or one ordinary SSD read, including ordinary HP/HPE in both classes. Check separate samples and layout effects. Where authorised, repeat with the reviewed Read, Write and Verify overrides and record their distinct evidence. A restricted target may have a narrower permitted procedure. A required independent read/comparison must remain explicit if requested by the work order. Check each omitted or blocked step and its cause. If the reviewed conditional long test runs because no full host pass completed, verify that any required host coverage remains explicitly missing; a successful full host pass should make that fallback Not needed.

Start only after the displayed destructive scope, serial, destination requirements and final-state implications are understood. If an allowed inactive-layout or missing-health exception is needed, record its exact code, cause, affected operations and actual confirmation method. Interactive continuation uses one explicit Yes approving the displayed scope. Structured argument-mode exceptions retain their authority/reference, reason, acknowledgement and target/reference confirmation contract. Do not record confirmations or references the operator did not supply. An exception cannot waive mounted storage, ambiguous ownership, identity conflicts, unknown bounds/current activity, unresolved required security observations, encryption preservation, OEM prohibitions, actual media/path faults or outstanding I/O. Missing required health still prevents a full PASS after an eligible host workload completes. `--yes` does not create an exception or a PASS.

Record the selected temperature setting, its origin, the actual sensor and any alert or protection action for each test. Separate ordinary warming and isolated warnings from a command refusal or an independent fault. Use the [RC10 thermal cases](0.9.0/rc10/CONTINUATION-VALIDATION.md#revision-2-fixtures) for the candidate. Check the actual effective value and version; do not assume a running workload has automatic thermal stopping. Validate off-mode observation and enabled thresholds separately on an appropriate supervised bench. Do not deliberately overheat a physical drive to reproduce synthetic fixtures.

Retain the complete native baseline and final reports, fresh self-test completion evidence, full exact-byte accounting and persistence results. Record any investigation, fallback, missing evidence, thermal warning, guard intervention or operator action. Do not combine different drives' records into one result.

For a naturally encountered diagnostic gap, record supported alternative-query results and the independent identity, geometry, ownership, required security and current-activity observations. Confirm that **No or Enter** at scoped continuation starts no proposed work and opens the quit question; No/Enter there must return to the same pending decision. One explicit Yes at continuation enables only the displayed host scope without a second Start question. Exercise the Enter-only completed-stage pause separately from approval. Missing required health must remain a final DISKTEST ERROR. A later changed fault must stop using the old attestation. Do not create unsafe physical faults merely to reproduce the synthetic negative cases.

## 4. Required representative cases

Each row must receive a physical result for every environment advertised as supported. An unavailable hardware class may remain outside the published support envelope; it must not silently receive a pass.

| Case | Minimum observations and expected behavior |
|---|---|
| SATA/PATA rotating disk | Correct ATA route; full bounded logical write, exact completed and persisted bytes; no automatic second full read unless required; configuration unchanged |
| SATA SSD, including SATA behind SAS HBA | Correct native ATA identity, optional-report recovery where encountered, one full read plus allowed bounded samples, no unexpected flush/trim or configuration change |
| Native SAS/SCSI HDD and SSD | Correct inquiry identity/geometry, current test activity, supported sense/log variants, exact full coverage and appropriate durability barrier |
| NVMe | Correct controller and NSID, namespace-bound read and flush, actual selected async engine/depth, exact tail, current self-test result where supported |
| USB bridge | Observed supported passthrough and ownership; unsupported telemetry produces limited diagnostics/required gaps, never fabricated health |
| HP/HPE | Under RC14 ordinary HDDs default to a persisted zero and SSDs to full read plus permitted samples and wear review. No mandatory full comparison for Write. Keep HP/HPE separate from a 3PAR order. The earlier full-read HDD default remains historical. |
| EMC, Sun or 3PAR order | Inventory and transfer only. Compare an ordinary Dell order on a Dell EMC manufactured part with an EMC order. No proprietary ownership clearing or local qualification. |
| 512/4Kn/512 with physical 8K | Native and kernel data geometry corroborated; exact aligned range and tail; no conversion. Other logical sizes qualify only on a host that actually exposes them |
| PI enabled, especially type 2 | Before/after PI type, separate metadata length and kernel integrity settings match. No mode alteration. Ordinary logical I/O is not described as full end-to-end tag validation |
| ATA security enabled/unlocked or frozen | Known raw state and security fields retained through allowed operations. No security setters. Reported access-control state is not a claim about unseen TCG keys |
| Locked drive / encrypted container | Lock or existing encryption metadata produces an appropriate preserved/read-only or diagnostics-only plan. No automatic unlock, container overwrite, rekey or reset |
| Native 520/528/unexposed unusual format | Read as much supported identity/capacity/health information as possible; no ordinary workload with guessed geometry, no format conversion |
| Existing inactive member metadata | Relevant active-membership investigation; safe reads retained; only an explicitly eligible erasure scope approved by the operator can allow planned mutation; No/Enter must not start it |
| Active system/array/swap/mounted target | Admission blocks affected operations before destructive commands; reason names actual target use. Unrelated loaded modules/other drives do not create blanket bans |
| Known faulty/path-unstable unit | Error retained and investigated without automatic ambiguous write retry; actual drive evidence distinguished from cable/HBA/access faults; no false PASS |

## 5. Parallel and interruption tests

Use two or more independently authorized expendable targets on the intended bench. Start and finish their procedures in different orders. Confirm target-specific command histories, independent progress, no global sync/reset, and no cross-attribution of unrelated attach/detach or optional-command failures.

Try a second invocation against the same physical disk through its other aliases. It must report ownership and not start competing work. For NVMe, test the actual namespace/controller sharing model; the controlled operation must own the appropriate scope. Multipath/fabric ownership must be established by a separately qualified environment; an operator checkbox is not a reservation protocol.

During a long read/write, press Ctrl+C once. The status must describe the actual operation and pause semantics. Resume must retain the same validated worker and continue its count, with a fresh safety check. During a firmware self-test, the UI must say that firmware may continue. During a metadata/flush boundary, the UI must not pretend that the underlying operation has paused when it has not.

Exercise skip and confirmed quit on expendable targets. Repeated Ctrl+C must retain the controls; repeated Enter must neither resume a paused operation nor quit it without an explicit Yes at the appropriate question. Confirm the worker and descendants have stopped before any conflicting command or lock release, partial work receives no complete coverage credit, and necessary persistence is handled or reported unresolved. An uninterruptible kernel task may outlive signals; retain ownership and isolate the bench until its actual exit is established. Do not force-clear its lock and reuse that disk.

Controlled target disconnect/replacement tests belong only on hardware and connectors approved for hotplug. Otherwise use the synthetic replacement test and mark physical hotplug behavior unqualified. A replacement at the same device letter must never inherit the previous disk's approval. After unexpected loss, preserve the failure record and start a fresh audited session after resolving the physical problem; no destructive crash resume.

For [saved-settings recovery](RUN_RECOVERY.md), record the enabled off-target log and sidecar, its age/stage display, and fresh identity/policy observations. Declining restoration keeps current selections; accepting it must still require a newly reviewed procedure. Confirm no old stage or coverage is credited, including an interrupted write. This is a fresh full run; do not assert physical byte-offset resume from the software-only recovery tests.

## 6. Output and evidence checks

Review the actual terminal at 80 columns by 50 rows, plus a narrow terminal and a plain redirected buffer. Colors must supplement labels, native result bodies must remain legible, in-place progress must stop cleanly, and the retained Verbose or Debug activity log must retain timestamps, complete command vectors, return statuses, original failures and resolutions within its declared capture scope. Concise/Normal are summaries and None retains no activity file; they cannot substitute for required complete evidence. No credentials or unrelated customer data should be added to a record.

Exercise a log destination rejection before approval and an intentional logging failure on a disposable test destination. The tool must report the loss and follow its safe supervision behavior rather than continue claiming a complete audit. Do not fill a shared or production filesystem to test this; use a bounded isolated fixture or the provided software test.

Record exact observed rates and elapsed times as performance measurements, not healthy-drive criteria. Throughput may be constrained by negotiated PCIe/SAS speed, shared HBA capacity, bridge limitations or simultaneous load. Any acceptance threshold needs a documented source and units. No invented generic MB/s or error-counter threshold is a company rule.

## 7. Physical case acceptance

A case can pass only when all its required steps actually complete, exact required coverage and persistence are proven, applicable configuration observations are unchanged, there is no unresolved relevant target/path/thermal issue, and its intended-system acceptance criteria are satisfied or explicitly separated from local technical completion.

A clean read after a genuine target timeout does not erase the timeout. Missing unsupported required evidence is not zero. An unsupported optional report need not fail an otherwise complete case. Manual observations cannot be silently promoted into script-validated coverage. A partial write, unknown persistence, changed serial/geometry/security/PI state or incomplete native result prevents an unconditional qualification PASS.

Complete the companion JSON record. Use `not_run`, `passed`, `failed`, `blocked`, `not_applicable` or `needs_review` for each check, and include evidence references and actual observations. `not_applicable` needs a reason. Leave unknown values null. Synthetic examples are not physical observations.

## 8. Release and company signoff

An engineering reviewer verifies the source hash, test records, limitations and supported bench/device matrix. A designated company owner verifies the work-order/part/system rules, any exception authority, retained evidence policy and intended-system acceptance requirements. Record names/references only when the actual review happens.

Deploy first within the verified bench scope, retaining the prior build and completed evidence for rollback. A program update does not change a disk's prior result retroactively. Publish unresolved or unavailable hardware classes as limitations with the exact next qualification step. Close W10 only after the required physical cases and company acceptance review are complete; the supplied template starts with `qualification_status: pending` and no approvals.

## RC9 focused bench discrimination

Use the existing interruption, parallel-target, SAS SSD and full-device cases on explicitly authorized expendable media. Record the installed systemd/udev, smartctl, sg3-utils, kernel and HBA versions and the complete final coverage. Verify that cooperating transient whole-disk readers during a long stage and around native exit clear within the bounded wait, while an actual persistent or unsafe consumer still holds. A temporary host flush rejection must not relaunch successful payload work. For a SAS SSD, record the supported page list, the selected SMART/LOG SENSE responses, both activity observations when needed, and the before/after non-medium and transport evidence. An unresolved activity or counter increase remains a hold. Preserve independent actual device and operator acceptance; synthetic execution does not complete these observations.
