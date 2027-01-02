# Decision register and technical evidence

[Start](README.md) · [Policy](PROCEDURE.md) · [Engineering queue](../../../TODO.md)

## Restart decisions

**3 January 2027 · RC28.** D33, D34 and D36 reflect the latest operator decision. Hide mounted units until H. Put FC after SCSI. Follow the [Adaptive LSBLK layout principle](https://github.com/Julesc013/disktest/blob/6350d17c68d9e7ec3d82570caa2bc1480ee0ccfc/source/alsblk/alsblk.py) of separate position and inclusion priority. Keep every column left aligned. Use one 80-column test log, offered by default. Earlier 100-column proposals and older examples of default-No export are superseded.

**30 December 2026 · W14-01–08 · [Queue](../../../TODO.md#next-action) · [Engineering design](../../ARCHITECTURE.md) · [Executable examples to build](ACCEPTANCE.md#restart-examples).** The following decisions apply to the replacement. D01–D29 below document earlier discussions. RQ1–RQ12 record the owner’s subsequent answers and supersede older conflicting decisions. Keep compatible requirements. A previous implementation, a fixture label or a proposed default alone has no authority to establish workshop policy.

### Confirmed for the restart

| ID | Decision | Consequence for the previous plan |
| --- | --- | --- |
| D30 | Build a new, small, readable program. Start from direct device input. Keep the procedure independently usable. Sequence setup and interaction work by the current release decision. | D01 stands. No source, ABI, old settings, installed layout or upgrade continuity requirement. Preserve the original trees and records in history. |
| D31 | Include every Linux block transport in the first working journey. Select by name and inspect directly. | Replace any SAS-only first phase, cable confirmation, fixed disk count, transport whitelist or dependency on the selector. Determine real capabilities per operation. |
| D32 | Hide live root, home, boot, EFI and bootloader storage by default. H reveals all observations, including these. Show the reason and allow inspection only. | Technical protection applies to all aliases and underlying members regardless of policy, visibility, input route or transport. |
| D33 | Hide ordinary data mounts until H and allow explicit names. A single default-No Start names the target, unmounts and erasure. Information-only observation needs no release prompt. | Active swap stays hidden by default and inspection-only when revealed. Never disable it automatically. |
| D34 | Default to the table on interactive launch without a device. Sort by actual SAS HBA, separate SCSI HBA, FC, direct ATA family, NVMe, iSCSI, MMC or flash, USB, then hidden other, virtual and unknown devices. | [Physical order](WORKSHOP.md#sas-connector-order) is best effort. No probe or menu prerequisite to direct input. |
| D35 | Discard is off. | Replaces D04's SSD discard default. No hidden discard in filesystem creation, formatting, cleanup or mounted test options. |
| D36 | Format one transcript for the display and the optional 80-column test log with every operation, command and result. Use simple section spacing, alignment, bold and colour for capable terminals. Keep automatic private debug separate. | Native progress refreshes and decoration are terminal-only. Field settings may come later. Preserve history. |
| D37 | Ctrl+C shows current work. End takes the order to assessment. Ordinary Skip ends this step once safe. Long Skip returns to remaining work after health. | Replaces automatic replay of deliberately skipped ordinary steps and permanent omission of the principal operation on its first Skip. |
| D38 | Inspection, initial and final health and assessment cannot be skipped. Check health before revisits, between failed attempts, after completing resumed long work and last before assessment. | A failed observation is evidence of a gap. It cannot count as health or prevent explaining the outcome. |
| D39 | Create and remove the GPT itself, its partition and ext4 signatures. Exercise a known file across a full unmount. Evaluate cleanup independently after skipped or partial creation. | The creation result proves neither presence nor absence of a partition. An empty GPT still counts as a table. |

### Retained intent and proposed implementation

- **Order.** D08, D11 and D28 inform an editable Quality Order reference, order brand, optional test log and one preview. Suggest `QO` plus six digits, allow a stated custom reference, and let the technician correct the brand. Keep the entered order separate from the detected maker. A name containing Dell EMC is insufficient to route a Dell order as EMC.
- **Site rules.** Preserve ordinary HP/HPE handling and exact normalised EMC, 3PAR and SUN specialist routes as the existing policy proposal. Keep suspected array ownership, protected configuration and unsupported geometry visible. Preserve evidence for DACstore, BPB and BPD where present. No automated firmware change, ownership clearing, sector conversion, PI change or security bypass. These are independent of bus order.
- **Proof.** Preserve full persisted zero write for ordinary HDD and full read with disclosed verified write samples for ordinary SSD as the working defaults. Keep 512 and 4,096 byte cases and observational cases for unusual formats including 520 byte sectors. Validate offsets, independence from cache, and return contents before enabling a physical sample. Never guess a write mode from a missing rotation flag.
- **Grading.** D02, D13–D17 and D27 inform a clean, substantiated PASS, attributable FAIL or explicitly insufficient evidence with the cause. A technical or policy stop is an intake outcome. A command failure alone supplies no drive verdict. Temperature alone is advisory by default. Retain the trial SSD rule in percent used, warning at 50–99 and rejection from 100, separately from physical fault evidence. A remap needs specific authorised repair, independent comparison, no pending defect and demonstrated stability under an agreed rule. No silent resolution or fabricated stability threshold.
- **Running orders.** Freeze additional destructive work at Start. Keep findings, completed extents, partial attempts and the explanation for any gap. Use safe independent work and recoverable retries with backoff. A fail finding by itself need not stop the order. With nothing safe to do, remain available for review and End. Never loop a destructive pass simply to improve a grade.
- **Evidence and packaging.** Keep private records off the tested device, test log export optional and early facts replayable. Start from source and the same single-file Python archive while disconnected. No dependency on a setup program. [Independent offline setup](ENGINE.md#installation-and-activation) enters RC26 without becoming a direct-order prerequisite.

### Owner decisions during planning

| ID | Confirmed outcome | Consequence | Case |
| --- | --- | --- | --- |
| RQ1 | Early End may earn a PASS with a verified write and independent readback sample and no unresolved disqualifying evidence. Always attempt initial and final health. RQ8 and RQ9 govern missing information. | State limited coverage, actual ranges and unfinished obligations. Never present the order as complete. | B11 |
| RQ2 | Include temporary partition creation, filesystem exercise and cleanup as explicit, separately skippable steps in the first release. | Recheck cleanup even after skipped or failed creation. Skipping cleanup records outstanding state without permission to clean later. | B08 |
| RQ3 | First long Skip defers. Second long Skip is permanent for this order. | Bind the count to the logical long step across attempts. A repeated keystroke or a late completion does not consume the second choice. | B09 |
| RQ4 | Try all relevant reliable health routes. If none supplies usable evidence, offer Continue or Stop at the same pre-order decision point as policy and capability limits. | Record what was tried. Continue can lead to preview and approval only when no stronger restriction applies. A normal optional gap needs no prompt. | B05 |
| RQ5 | If essential indicators are available and acceptable, missing optional detail permits PASS with a note. Even a complete absence of usable health and controller data permits PASS with a warning when otherwise qualified. | Keep initial and final collection mandatory, disclose the gap and preserve all real adverse evidence. See the [outcome table](PROCEDURE.md#evidence-and-disclosures). | B05/B11 |
| RQ6 | Combine device and order information at a single point before testing. | Offer corrections, only policy-permitted overrides, another disk or stopping. Reset the order when changing disks. No override of live system protection or an unsafe effect. | B02/B06 |
| RQ7 | Create the temporary filesystem, mount, write a known file, flush that file, fully unmount, mount it again, compare and unmount. | Use scoped operations for at least ten simultaneous orders. A stuck worker cannot impose a program-wide wait. | B08/B13 |
| RQ8 | The two exceptions combine. A verified sample can qualify with no long completion and no health or controller data. | PASS must show both the limited coverage and the no-health warning. Do not label the requested whole-device operation complete. | B11f |
| RQ9 | A clean order missing some critical values can earn PASS with a warning naming each one. Optional gaps alone call for a note. | A confirmed disqualifying finding takes precedence. Display health and coverage independently. | B11b/B11c/B11g/B11h |
| RQ10 | Keep choices consecutive and show physical port or bay in a separate column. | Never invent the wiring or change existing numbers when H opens. | B15 |
| RQ11 | One explicit Start names the disk, mounted data to release and erasure. Default No. | Pure inspection has no destructive prompt. Changed use requires a new review. | B04/B06 |
| RQ12 | Hide separate active swap until H, then show as inspection-only. Never turn it off automatically. | Show all applicable reasons when protected roles overlap. H changes visibility only. | B02/B15 |

Before the first physical order, also confirm the actual sample extents and returned content for each destination, acceptable health evidence by device family, conditions for safely repeating an uncertain write, and ownership evidence for shared storage. These are limited to affected operations. No default for a fictional fixture can settle them.

### Release scope after the first direct trials

**2 January 2027 AEDT · Packaging decision.** Use a fresh install from RC27. The product owns its launcher and nested setup in every distribution. Preserve conflicting installations without trying to upgrade them. Keep test evidence and operator records. This decision supersedes earlier upgrade proposals.

**1 January 2027 AEDT · RC27 revision.** The operator changed D32, D34 and RQ12. H reveals the entire observed inventory. The picker is the normal interactive entry when no device is given. This supersedes earlier absolute display exclusions and the proposed opt-in switch. The running system, active swap and affected aliases remain inspection-only. The direct route, destructive consent, procedure, health rules and grading stay the same. Use [B15](ACCEPTANCE.md#rc27-proposed-comparison) to prove each promise.

RC26 already implements independent offline setup. The [sequence](../../ROADMAP.md#development-sequence) brings navigation, accessible output and one-order controls forward. Saved settings, additional methods and a separate 0.10 depend on field need. Recovering an installation cannot resume a disk operation.

Earlier designs that require a shared manager, mandatory prior installation, old installation migration, an inventory screen to resolve one disk or a fixed bundle count are historical. Preserve the safety and evidence requirements of affected cases. Reconcile release obligations with [stable acceptance](../STABLE-ACCEPTANCE.md) explicitly. Planning does not change a published release, authorise hardware operation or settle open site policy.

## Prior decisions through RC23

**20 December 2026 AEDT.** Four states keep uncertainty visible. Adopted means the project owner specified the behaviour for RC14. Proposed means test the engineering choice. Open means a materially different outcome still depends on evidence or a decision. Deferred means explicitly outside the initial implementation. None of these labels is a qualification receipt or permission to touch hardware.

## Decisions already made

- **22 December · W14-05–07.** Use the single aligned presentation at all human levels. Preserve the last progress row at control and settlement boundaries. Show reported motion separately from confirmed coverage. Follow [the installation scope table](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/source/disktest/README.md#settings-and-private-output) for user, administrator and portable settings. Keep compatible operator paths across upgrades. Device approval remains session-specific.

| ID | Adopted direction | Supersedes |
| --- | --- | --- |
| D01 | Start the core from the workshop cases. No 0.8 or 0.9 internal, CLI or data migration requirement. | RC13 incremental replacement and blanket continuity of implementation |
| D02 | One PASS with named evidence, one attributable FAIL, intake STOP only. Automatic recovery, no HOLD, no fast or simple grade. | Treating a stopped workload or a nicer error message as an accepted outcome |
| D03 | Work around unavailable methods, revisit outstanding tasks, preserve confirmed extents, keep testing after failure and keep the session open. One principal pass by default. | End-of-run manual retry as the main recovery mechanism |
| D04 | Ordinary HDD includes HP/HPE and defaults to full persisted zero. Ordinary SSD defaults to full read, verified samples, wear evaluation and conditional end discard offered by default. | Earlier HP read-only preference and generic default-off discard proposal |
| D05 | EMC, Sun and 3PAR remain policy transfers even at standard geometry. Respect known or suspected protected ownership, incompatible formats and unsupported PI routes. | Inferring permission from Linux visibility or the detected maker alone |
| D06 | No low-level conversion, PI removal, firmware or security changes. Preserve relevant configuration. Blank partition layout by default. Verified destination profiles may prescribe another end state. | Restoring the received partition table on every drive or claiming factory restoration |
| D07 | Firmware self-tests are optional unless explicitly ordered. Separate health observations, self-test results and surface proof. | Requiring a particular SMART command as a condition of all work |
| D08 | Quality Order first after drive inspection, then order brand, recording level, preview and deliberate start. Per-session and saved settings separated. | Log-first workflow or inferred brand as the sole policy input |
| D09 | A second technician can review a failed drive. Preserve the original attempt and its evidence even if a later attempt succeeds. A new process starts with no approval or coverage. | Silent resume or replacing the original diagnosis with the last attempt |
| D10 | The Long step offers Auto, Write, Read and Verify. Write means a persisted whole logical zero, with no mandatory whole readback. Verify writes a known test pattern, persists it and independently reads and compares the entire requested range. Auto retains D04. | Q1 is closed for ordinary qualification. A separate erasure service remains outside this procedure. |
| D11 | Use the exact normalised Quality Order brand as the workshop routing key. EMC, 3PAR and SUN transfer. A Dell order and a Dell EMC maker string alone take the ordinary Dell route when otherwise eligible. | Do not search the manufacturer's name for the substring EMC. Preserve independent evidence of restricted ownership, actual conflicting product classification, unsafe use or incompatible geometry. |
| D12 | Prefer exhaustive useful investigation within approval. Keep looking quietly through prolonged interruptions, do other work and resume automatically when the binding is continuous and the prerequisite returns. No overnight timeout verdict or automatic quit. | Silence from a helper proves neither unplug nor controller failure. Positive custody loss still suspends mutation. |
| D13 | A failed run must stand on its own. Retest and second opinion remain available. No dependency on another technician or a second run to finish the diagnosis. Temperature is advisory by default. | Never turn a temperature rise or a host error alone into drive FAIL. |
| D14 | An isolated recoverable incident can be accepted after demonstrated stabilisation. Continued deterioration is adverse. Track SSD endurance in percent **used** with provenance. | D15 and D16 set the follow-on trial rules. Keep constants from fictional fixtures out of production. |
| D15 | One attributable remap can qualify after a settled authorised rewrite, independent comparison, no pending defects and demonstrated stability. Use the extended checks as an editable trial. | Recurrence or continued comparable growth after repair remains a reason for rejection. Require scoped counters with checked units. |
| D16 | The default SSD policy warns from 50% used through 99%, including 80%, and rejects at 100%. The rejection threshold is editable. | A 90% rejection can be selected in a reviewed profile. SSD serviceability and an observed physical failure are distinct findings. |
| D17 | After a successful long step the remaining payload may stay. Full Read, zero Write, Verify and Extended SMART are the immediate modes. Timed runs and repeated passes remain planned. | A verified pattern may remain. Keep independent layout, destination and preservation obligations. SMART can be a separately requested diagnostic or a principal workload under an explicitly eligible profile. It supplies no host coverage. |

## Proposed engineering decisions after the restart review

These are implementation targets for the next work branch. [Evidence R1–R7](REVIEW.md) explains the change in order. The [engine](ENGINE.md#integration-decisions-after-the-restart-review) defines the tests and invariants. No new workshop permission follows.

| ID | Direction | Reason |
| --- | --- | --- |
| D18 | Keep the offline core and replace its proof and closure logic in tested increments. Require a current final observation after all material work. | A pending comparison can finish after an earlier health check. A generic key is insufficient proof. |
| D19 | Use one validated event sequence for live reduction and evidence replay. Append resolutions and preserve the uncertainty they resolve. | An unrecorded resolution currently permits an unsupported decision or blocks a subsequent recorded intent. |
| D20 | Before approval, return or reopen, test feasibility against current layout, required claims, attachment, permitted methods and remaining costs. Keep mandatory transfers outside editable aliases. | A technically permitted operation can leave the approved objective impossible. Policy edits cannot silently authorise extra work. |
| D21 | Rate-limit unchanged uncertainty even after a proved absence. Stagger routine observation independently of actor controls. | Immediate repeat dispatch and concurrent periodic bursts need different corrections. |
| D22 | Resolve claims, methods and effect limits once per approved revision. Share the [procedure catalogue](ENGINE.md#one-procedure-for-every-route) across normal work, fallback, control and review. | The alternate label can be treated as both absent and uncertain. A provider cannot grade its own result or independently choose the next operation. |
| D23 | Control the [cost of each decision](ENGINE.md#cost-of-one-decision) with direct span lookup, incremental coverage and one eligibility scan. Check cumulative feasibility before using up the remaining allowance. | The recorded fallback, sample deficit and repeated scans have [paired examples](REVIEW.md#additional-paired-checks). Preserve independent checks and identical scope while removing duplicate decisions. |

### Operator study · 21 December 2026

- **D24 · Workshop direction.** Separate observation, technical capability, policy and qualification. Preserve safe discovery even on unknown or unusual media. Extend the [single resolver](PROCEDURE.md#one-policy-resolver) for typed order, OEM and device facts. The syntax and example HP choices are proposals. No new DACstore handling for RC14.
- **D25 · Adopted 22 December.** Use [scrolling text](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/source/disktest/README.md#scrolling-console-and-automatic-diagnostics), normal by default, and a separately selectable plain activity file. The four settings are None, Concise, Normal and Verbose. Reserve Debug for automatic private JSON Lines diagnostics starting before discovery. Use no artificial log size or compression duration limit. Prefer checksummed Zstandard level 3, use gzip level 6 if unavailable and retain the source until [publication checks](WORKSHOP.md#automatic-diagnostics-and-compression) pass. Recover interrupted streams without importing work or approval.
- **D26 · Deferred 22 December.** Keep the [full-screen study](WORKSHOP.md#shared-text-optional-live-view) for later. RC14 uses scrolling output and one transient progress row. No alternate screen, daemon or mouse dependency. Reuse the same typed events, snapshot and control requests in any future renderer.

### Overnight operation and controls · 22 December 2026

- **D27 · Adopted default.** Keep [grade and completion](PROCEDURE.md#what-runs-until-morning) independent. Auto-finish only on a clean, fully satisfied order. Continue through failures and recoverable gaps within the existing authority. Preserve explicit exclusions and operator End.
- **D28 · Interaction target.** Use [one scrolling workflow](WORKSHOP.md#keyboard-and-approval-contract). Keep neutral No as the Start default. Make routine order text optional where policy permits. Validate shortcuts and preview freshness before replacing the current typed approval.
- **D29 · Delivery sequence.** Replace one interaction at a time under [paired acceptance checks](ACCEPTANCE.md#continuation-and-operator-input). Keep the measurement, estimate and evidence separate. Defer a full-screen monitor and speculative early ETA until justified.

## Station recovery after RC19

**30 December 2026 AEDT · W14-01/03/05/06/07/08 · A04–A31.** Use the latest workshop direction where earlier preferences conflict. Historical receipts describe the code that was tested. Preserve them. Update the live contract and opposing controls together.

| Earlier requirement or behaviour | Current decision | Check that keeps it true |
| --- | --- | --- |
| The 19 December order ranked SAS before SATA. The first RC19 field description suggested SATA first. On 30 December the technician clarified that attachment to the SAS card is the priority. | Rank the physical SAS controller first regardless of disk protocol. Other native controllers follow, then NVMe and the remaining paths, USB last. The number is a temporary one-based shortcut, never the device identity. | Reverse enumeration across two HBAs, native SATA, USB bridges and more than eight rows. Confirm controller groups, genuine protocol labels, ambiguous numbers, aliases and stale input. |
| The OS disk was always to be excluded. RC17 made blocked names visible during failed scans to confirm detection. | Keep passive names in private diagnostics. Do not print any unclassified name as a picker row. Exclude OS storage, aliases and children entirely from the selector. A current refusal is useful without a selectable path. | Compare initial, failed, refreshed, hidden, typed, arrow and stale snapshot paths. A displayed label in a passive inventory is separate from the order picker. |
| Earlier exclusions should explain uses and mount points. A failed graph cannot tell which path is the OS disk. | On an incomplete scan give counts, stage, reason and recovery action. With complete evidence give grouped exclusion reasons. Individually identify non-system uses only after proving separation from the OS graph. | No number, focus or shortcut for protected storage. A specific non-system mount can be described in an explicitly requested read-only view once provenance is available. |
| RC16–RC19 used incremental panel redraw to cut flicker. Closing the picker also erased its final panel in two modes. | Only a live draft may be repainted. Keep the last useful panel, errors, settled evidence and final status on exit. Keep approval neutral. | Test normal Exit, Escape, cancellation, Ctrl+C, closed terminal and resize. Capture what remains visible after returning to the shell. |
| On 22–29 December scrolling output, a shared formatter and separate verbosity were requested. | Keep independent levels over the same observations. Preserve literal order and brand input, useful contrasts, progress, milestones, reasons and printability. The deferred visual work must not change backend behaviour. | Replay identical events through each supported display and file pairing. Compare terminal cells and file bytes separately from the invariant procedure and outcome. |
| Earlier iterations suggested FAST, HOLD and automatic shortcuts on missing tests. | Keep D02, D07, D18 and D27. Require positive proof for PASS, attributable evidence for FAIL and explicit scope for an intake stop. Keep condition, actual order completion and operator cancellation distinct. | A skipped action, missing health item, lost route or machine error cannot create coverage or condemn a drive. Preserve the still-applicable final observation and independent review. |
| A portable launch used to require a permanent installation to reach a physical order. | Keep unmodified downloaded entries runnable. Share the same supervised station owner across temporary and installed use. Document real network, permission and temporary-directory limits. | Start from the actual downloads in clean directories. Compare the first physical handoff and final order, including a machine with a modified prior version. |
| Earlier reviews prioritised broad visual parity and structural cleanup. | Make station admission and one verifiable order the next critical path. Keep the existing procedure and repair the first observed boundary before a structural rewrite. | Apply the [station cases](ACCEPTANCE.md#station-recovery-cases) to the integrated entry. Freeze those checks before presentation work. |

## Setup and portable use

**W14-06/07/08 · A24–A31 · Proposed after RC19.** The [installation contract](ENGINE.md#installation-and-activation) applies to the next implementation. The [existing guide](../../INSTALLATION.md) describes the shipped commands until the change lands.

### What a technician should be able to do

Download one official archive. Run setup from the new download even if every installed command is missing. Alternatively, point the installed command at the download. Both routes show the same product, source, destination, active build, setup build, preserved changes and intended rollback target. Confirmation covers precisely that plan. No manual checksum download, cleanup, repair or second invocation is part of a normal update. A copied release command can carry its own verification information.

For the reported journey the record says RC15, while the file declares RC16. The first divergence after package validation is the old installer requiring every previously owned byte to match. The new installer should report both identities, preserve the entire old directory where it is, stage the requested version and switch only verified shared entries. Never recategorise that directory as a verified RC16 install. Never import its Python to identify it. If the common launcher itself has been edited, leave it untouched and offer a separate destination or a reviewed reconciliation. This distinction also applies to older inactive copies.

### Keep, replace or remove

| Area | Decision and reason |
| --- | --- |
| Archive parsing and the transaction journal | Keep bounded reads, strict paths, manifests, explicit pins, file ownership, prefix locking, before-images for shared changes and conflict-aware recovery. They provide the foundations of the replacement. |
| Installation policy | Replace the single all-files health result with observations for each version, the shared entry points and the exact proposed destinations. Keep precise errors for permission denial, unknown ownership, active use and incomplete observations. |
| Command routing | Make `disktest` the primary interface. Route maintenance before opening launcher configuration, inventory, settings or application modules. Keep `disktest-manage` as a compatibility entry to the same dispatcher and retain `install.py` as the source entry. Retire repeated command lists and duplicate parsing. |
| Setup updates | Ship setup with each release. Pin a compatible setup with every activation and permit an explicit setup-only update from a full release. A separate application downgrade must not accidentally reinstall an obsolete manager. |
| Portable delivery | Label the self-contained Python ZIP application (`.pyz`) **Run or install**. Keep the single-root `-python.zip` for extraction, older readers and developers. Both contain everything needed for installation on a supported host. Retain wheel and source tar for Python packaging. Keep existing names and the seven-asset release contract. |
| Unnecessary work | Remove the new portable format's dependency on downloading the full ZIP, the second full ZIP download for local verification, manual checksum entry from the ordinary path, modification-time rollback selection, blanket cleanup refusals and repeated copies of untouched historical files. Retire the old copy-and-edit installation recipes once replacements pass. |
| Device operations | Keep the order engine, supervisor, device safeguards, operator identity, evidence locations and final approval rules. Setup never opens a device or grants authority for a test. Privilege is requested only for the chosen system action or a separately requested hardware session. |

### Why one download can work

A compact layout assembled from RC19's portable contents plus its installer, launcher, custody module and two integrity records reconstructed the same installed version tree in a temporary user prefix. This was a layout experiment. The proposed archive still needs its own dispatcher, authenticated release identity, guest trials and qualification. Preserve the full ZIP's single product root because previous managers reject a second root. Give the executable archive priority in the release text. A new first install from the full ZIP can use the release's one-command bootstrap, or the ordinary extracted setup entry.

### Adaptive LSBLK

Give Adaptive LSBLK a small standalone setup entry in its next independently approved archive. Keep the default `lsblk-auto` invocation, native argument passing and `--version` behaviour intact. Expose maintenance through the archive's own `setup` entry or `lsblk-auto --auto-setup`. The shared setup engine can offer the same action when explicitly selected. Use the same installer primitives, packaged with that product, with its own command, state, versions and uninstall path. Requiring an installed DiskTest just to manage the renderer would undermine independence.

Support a direct portable run, a movable folder, a per-user command, a system command and a chosen prefix. Offer an optional, separate Bash or Zsh integration with explicit consent. Preserve aliases, functions, configuration and native `lsblk`. Do not enrol hardware or require DiskTest workshop privileges. Keep runtime 2.0 and its original 2.0.0 ZIP, all 30 members and the existing import path intact. Qualify 2.1 separately under the [companion contract](../../../CONTRIBUTING.md#adaptive-lsblk-release-contract).

## Remaining decisions and scope

The first change in a normal journey is the editable Long step in the preview. On a normal HPE HDD, default Write can complete after the settled zero, separate sample proof and required closing observations. An explicit Verify requires the pattern comparison. A bare zero followed by an ordinary read cannot satisfy it. D10 does not permit skipping functional samples or independently ordered proof. Change the same order to EMC and there must be no test dispatch. See A01, A07, A09, A10, A16–A22 and A24.

| ID | Owner and status | Interim engineering rule |
| --- | --- | --- |
| Q1 | **Closed for the ordinary order.** D10. | Selecting Read changes the principal workload only. Preview other effects independently. Expose preservation as a separate constraint. Never silently broaden the plan. |
| Q2 | Workshop lead. Recovery allowed in principle. Extended stability trial adopted with editable durations. Native calibration and the write allowance remain open. | Test isolated recovered remap versus continued comparable growth, relapse, path-only error and counter reset. Preserve the first evidence. A successful rewrite alone cannot acquit the target. |
| Q3 | **Default selected.** D16. | Inclusive 50% warning and 100% rejection. Try 90% only with a reviewed revision. Retain contradictory or absent wear evidence. |
| Q4 | **Current routing settled.** Storage specialist supplies future families. | Preserve entered spelling. Only explicit aliases and independently supported positive restrictions may route to a specialist. Unknown proprietary evidence remains protected. Require model, part, specification, known-positive and negative examples before enabling a new handler. The site acronym remains unidentified. |
| Q5 | Current generic destination approach remains in use. Define exceptional destinations when their evidence is available. | Confirm profile conformity only where a documented destination allows it. Transfer when actual array initialisation is required and unavailable. |
| Q6 | **Observation policy settled.** Any stronger custody mechanism needs review. | A stale answer triggers fresh observation, never automatic blame or automatic rebinding. Continue under current approval only on proved continuity. After real custody loss, observe, settle, reconcile and require a fresh destructive approval. |
| Q7 | Site owner. Mandatory native bodies, private retention interval and capacity remain open. | Keep decision evidence. Record counts for coalesced optional data. Measure the actual eight and twelve job envelope before fixing a retention budget. |
| Q8 | **No second-test dependency.** Operator lead can still specify handoff details. | Keep diagnosis and the first record complete in one run. Protect evidence from optional discard. A second opinion remains available. |

## What the open workshop settings mean

- **Extra writing (Q2).** A planned full write is separate from the small write used to prove that a drive can store and return data. If a problem appears, additional writes to the affected area need their own allowance. Record the approved limit in bytes for each drive class, which writes it includes and the observation period after recovery. The tiny counts in the rehearsal exist to exercise both sides of the limit.
- **Drives and connections.** Record which drive model, firmware and controller or adapter have actually been checked together. Name the health readings that must be present, what their units mean and which readings would rule out a pass. A connection that permits a read might not expose the required health information, support protected transfers or permit discard.
- **Private record (Q7).** Record the storage location outside the drive under test, who can read the record, which diagnostic responses have to be kept, available space and retention time. Optional operator logging can be off while the session still needs evidence to resolve a failed or interrupted write. The rehearsal retains private diagnostics by default. The disposable medium and unrequested journal expire at exit.

These decisions can be supplied separately. They do not authorise a physical operation or deployment.

## How to proceed without guessing

Run the following paired cases through the same assessor before changing a threshold. A missing required observation keeps its claim open. A company restriction takes precedence over technical capability. Each question can change independently. Record the chosen outcome with the rule version and a counterexample. None of these examples authorises a real device.

| Change only this input | Proposed comparison | Decision affected |
| --- | --- | --- |
| Long step explicitly requests Verify | A settled zero satisfies Write. Verify needs a persisted known pattern and independent comparison over its full scope. | Q1 |
| A retry clears the read symptom but a new confirmed grown defect appears | Preserve both observations. Continue safe work. Require a named media rule to resolve or reject the drive. A clean path-only control must be able to recover. | Q2 |
| An SSD reports a raw vendor value without units instead of a calibrated remaining-life metric | Keep the raw value. Seek another supported source. Never infer remaining life or allow unlimited repairs. | Q3 |
| A normal HPE part and the same part on a 3PAR order | Only the latter transfers by the order rule. A contrary device-side restriction still wins on either order. | Q4 |
| Approved part profile versus demand for witnessed array initialisation | Report precisely the compatibility evidence obtained. Arrange the latter test on the target system. | Q5 |
| Same serial reappears after a physical disconnect | Observe automatically. A fresh binding alone confers no permission to continue an earlier write. | Q6 |
| Optional debug storage fills versus required evidence storage fills | Count omitted optional detail. If required intent cannot be secured, withhold new effects, preserve custody and remain responsive. | Q7 |
| A failed drive awaits a second technician | Preserve the first evidence and omit any optional operation that would destroy a diagnostic opportunity. | Q8 |

## How a rule changes

Each site rule needs an ID, revision, scope, authority, source or rationale, unresolved caveats, effective date, review trigger, examples, contrary cases and a replacement ID when retired. Mark examples as synthetic. Keep private business records outside Git. A public reference can identify a document or test without exposing the part owner's data. Distinguish a negative observation, missing observation, contradicted observation and unsupported method.

1. Write a one-drive example and its nearest counterexample. List the affected permission, required proof or preference. Record what would falsify the change.
2. Compare old and proposed policy offline on the same recorded cases. Show additions and removals of effects, transfer decisions, required evidence and grades. Widening authority, accepting weaker evidence or clearing a material finding needs explicit approval. Unknown keys, missing providers and contradictory rules must be detected before live execution.
3. Keep the classified input, matched rule IDs and resolved plan digest in the session. A new default does not rewrite existing approvals, attempts or historical decisions. Replan deliberately before applying a change to an open session.
4. Update the case table, decision and operator explanation together. Revert to the previous versioned data if the evidence fails. Keep new hardware effects disabled until independently exercised. An unknown optional measurement may narrow a claim, never silently broaden permission.

## Technical sources and limits

**24 December · Engineering constraint for A04/A09.** Compare [Seagate 100293068J tables 335–338 and 412–413](https://www.seagate.com/files/staticfiles/support/docs/manual/Interface%20manuals/100293068j.pdf#page=440). A port log reports a logical rate. The separate mode page reports a physical rate. They can differ with multiplexing. The [narrow direct profile](PROCEDURE.md#current-direct-sas-development-route) requires matching active rates and accepts only a confirmed disabled secondary when resolving the transient discrepancy. This restriction leaves unsupported and persistent cases visible for investigation.

Sources checked on 19 December 2026. These establish platform semantics. The workshop defines its acceptance thresholds.

| Evidence | Consequence for this design |
| --- | --- |
| [NetApp E-Series reserved capacity](https://kb.netapp.com/on-prem/E-Series/Management-Apps-KBs/What_is_the_usable_capacity_of_drives_in_E_Series_storage_systems) and [ONTAP disk ownership](https://docs.netapp.com/us-en/ontap/disks-aggregates/disk-partition-ownership-overview-concept.html) | E-Series documents different DACstore extents including 500 MiB and 5.5 GiB under different configurations. ONTAP explains its own disk and partition ownership. Neither establishes a universal end offset, a neutral byte pattern or the ability of arbitrary Linux tools to clear ownership. |
| [Dell VNX2 vault drives](https://www.dell.com/support/kbdoc/en-ca/000029126/vnx-how-to-replace-or-proactively-replace-a-failed-or-failing-vault-drive-on-a-vnx2-array-dell-emc-correctable) | Dell identifies four vault positions and private system space that can coexist with customer LUNs. This is a concrete reason to preserve array context. It does not identify BPD, imply all VNX disks have that layout or authorise offset-based testing. |
| [Microsoft FAT BPB](https://learn.microsoft.com/en-us/openspecs/windows_protocols/ms-fscc/2dbdd557-ec02-4cfc-87f0-721d3cfb7628) | FAT has a BIOS Parameter Block. Its presence alone is no evidence of proprietary array membership. No authoritative match between the workshop acronym and a specific array structure was established. |
| [Linux 6.12 SCSI disk driver, sd_read_capacity](https://github.com/torvalds/linux/blob/v6.12/drivers/scsi/sd.c#L2704-L2732), [Linux block integrity](https://www.kernel.org/doc/html/v5.10/block/data-integrity.html) and [sg3-utils protection fields](https://manpages.debian.org/trixie/sg3-utils/sg_format.8.en.html) | This driver version accepts a specific set of lengths. A multiple of 512 is insufficient. Distinguish data length, integrity metadata, advertised capability, active protection and access path. READ CAPACITY(16) with PROT_EN 1 and P_TYPE 0 denotes Type 1. Preserve raw fields and decoded type. A 520-byte logical block cannot simply be assumed to be 512 bytes plus standard PI. |
| [Seagate SCSI Commands Reference, sense table and section 5.2.14](https://www.seagate.com/files/staticfiles/support/docs/manual/Interface%20manuals/100293068k.pdf), [T10 additional sense codes](https://www.t10.org/lists/asc-num.htm) and [smartctl exit status](https://manpages.debian.org/trixie/smartmontools/smartctl.8.en.html) | An unrecovered read can be a real medium error. Interpret the sense key with ASC/ASCQ and attribution. The documented non-medium page aggregates other events without identifying their individual causes. A generic host EIO proves neither a cable nor a disk failure. Process valid fields and individual status bits even on non-zero utility exits. |
| [NVMe health log](https://learn.microsoft.com/en-us/windows/win32/api/nvme/ns-nvme-nvme_health_info_log) | Percentage Used is an estimate, can exceed 100 and is not alone a universal failure indicator. Separate available spare, critical warnings, errors, data written, temperature and scope. Do not compare uncalibrated ATA vendor attributes as a common percentage. HDD hours are context, not equivalent SSD endurance. |
| [systemd device locking](https://systemd.io/BLOCK_DEVICE_LOCKING/), [settle semantics](https://www.freedesktop.org/software/systemd/man/252/systemd-udev-settle.service.html) and [lsblk](https://man7.org/linux/man-pages/man8/lsblk.8.html) | The cooperative lock concerns the whole device. A writable close can cause new observations. A global settle waits on unrelated events. Neither demonstrates a saturated queue on this bench. Specify columns, negotiate features and keep an independent kernel view. |
| [wipefs](https://man7.org/linux/man-pages/man8/wipefs.8.html), [Linux write semantics](https://man7.org/linux/man-pages/man2/write.2.html) and [GNU ddrescue mapfile options](https://manpages.debian.org/trixie/gddrescue/ddrescue.1.en.html) | Signature removal can request a partition-table reread. Direct I/O errors can leave partial effects. Map-based recovery is a useful precedent for revisiting holes. It does not give DiskTest durable write or grade semantics. |
| [blkdiscard](https://man7.org/linux/man-pages/man8/blkdiscard.8.html), [queue attributes](https://docs.kernel.org/5.3/block/queue-sysfs.html) and [NIST SP 800-88 Rev. 2](https://csrc.nist.gov/pubs/sp/800/88/r2/final) | Discard invalidates data. Ordinary discard, writing logical zeroes, proving readable content and validated sanitisation are separate services. Do not promise a performance gain or a sanitisation certificate. |
| [CPython lifecycle](https://devguide.python.org/versions/), [Python SQLite](https://docs.python.org/3/library/sqlite3.html) and [SQLite atomic commit](https://sqlite.org/atomiccommit.html) | Old grammar compatibility does not confer upstream support. Verify the installed optional module, local filesystem and durability assumptions before depending on them. |

## What remains outside this reset

Low-level conversion, changing protection, clearing proprietary ownership, RAID or controller resets, firmware changes, security resets, inferred OEM restoration, cross-process replay of destructive work and unverified non-Linux effects remain deferred. A later approval can add a tested provider and policies without changing the session model.
