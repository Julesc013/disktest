# RC10 continuation · Implementation order and acceptance tests

**Case catalogue for the [unified specification](README.md).** Retain the observed baseline. Apply the [acceptance register](README.md#acceptance-register) to each row, especially T10-44 for post, T10-45 for recovery windows and T10-46 for load. Legacy HOLD describes input cases only. A safely refused negative control must never count as successful qualification.

**Overnight extension.** Apply [U01–U12 and independent scoring](OVERNIGHT.md#5-implementation-sequence-and-release-checks) across this matrix. Every requested job remains in the batch statistics. Only PASS and FAIL classify a drive. Adverse findings require completion of all reachable safe work.

## 1. Redesign the existing scenario tests

The [old result oracle](../../../tools/validate_cli08.py) is useful for detecting unintended changes. Retain it with the old revision. Introduce a second, independently authored expectation for the action history, missing evidence, forbidden effects and reason for termination. An externally blocked control must withhold a real prerequisite and exhaust every permitted route. It may demonstrate safe refusal. It cannot earn credit as a completed drive qualification. For each recoverable case generate a twin that supplies the missing fact later in the same job and a counterexample that makes it unsafe to continue. Do not relabel all old HOLDs as expected PASS.

### Every existing HOLD

| Baseline case | What to try before an external handoff | Paired expectation |
| --- | --- | --- |
| `nvme-permission-denied` | Check the exact role, namespace, controller mapping, existing access and admitted read-only alternatives. | Restore complete mandatory evidence and continue. A persistent permission boundary is external. No automatic privilege change. |
| `missing-host-tools` | Resolve capabilities in the trusted search path. Exercise reviewed equivalent readers and separate diagnostics. | Continue every independent obligation. A missing required sample comparison cannot be satisfied with a plain read. |
| `read-backend-unavailable` | Verify a pre-transfer rejection and attempt an admitted equivalent reader within the original plan. | Positive fallback must restore exact coverage. Strict selection, unknown activity or effects prohibit substitution. An extended test alone cannot qualify. |
| `usb-limited` | Check supported read-only bridge profiles, complete identity and baseline roles, safe inventory and permitted reads. | Continue when newly corroborated. Do not treat unsupported passthrough as healthy SMART. A direct physical path may be necessary. |
| `crc-error` | Correlate CRC growth, adjacent device activity, resets, current telemetry and path stability. Reprove affected obligations. | Healed isolated path with full closure can recover. Increasing CRC or unresolved shared events block acceptance without falsely failing media. |
| `discard-error` | Determine whether the command was rejected before any effect, partially applied or lacks valid completion. Check the selected obligation. | An equivalent route needs existing approval and known prior state. Uncertain discard never silently repeats or becomes optional. |
| `cancel` | Distinguish a deliberate quit, an interrupted child, an unresponsive worker and pause. | A confirmed quit exits 130 without new discretionary tests. A settled child interruption resumes automatically only under approved continuity rules. |
| `nvme-8k` | Identify the exact logical block, kernel and filesystem restriction. Complete all approved independent surface and diagnostic work. | An equivalent supported scratch route can close the gap. Never invent filesystem completion or change LBA format. |
| `nvme-worn` | Verify scope, critical status, usage, spare and current integrity counters, then apply explicit site rules. | Separate wear from current physical failure. Unknown site disposition stays external. An explicit applicable disqualification is decisive. |
| `scsi-history` | Re-read the same comparable list, assess change, current sense and self-test evidence. | Old stable findings need an explicit acceptance rule. Verified growth and current failure are separate adverse controls. |
| `flush-error` | Reconcile accepted write, actual barrier layer, settlement and writeback error. Distinguish a known transient refusal from failed persistence. | Prove equivalent persistence and required readback only when possible. A later sync is insufficient proof after an unresolved earlier I/O error. |
| `encrypted-layout` | Confirm actual metadata and restrictions. Complete permissible nonmutating scope. | No unlocked, erased or silently reclassified drive. A partial protected run cannot be promoted to full generic qualification. |
| `inactive-member` | Recheck membership, consumers and layout. Continue eligible reads. | A stale signature is insufficient evidence of permission to destroy previous membership data. New activity blocks access. |
| `missing-metadata-tools` | Confirm the exact missing operation and any approved equivalent. Test safe independent work. | Never skip a required metadata obligation to return PASS. Avoid starting a partial destructive chain with no safe teardown. |
| `hpe-unknown-defects` | Try an independently supported decoder or page and bind units and format. | A byte count is never a defect count. A valid element count permits assessment. Unresolved required health remains unknown. |
| `nvme-temperature` | Observe the warning and fresh temperature until stable clear or a stated deadline. Revalidate identity and affected work. | Cleared, corroborated warning allows continuation. A persistent warning blocks release. A sensor gap is not a media failure. |
| `diagnostic-gap` | Distinguish optional and required roles. Seek alternate complete observations and finish allowed reads. | Recovered required roles reopen blocked obligations. If the original baseline is irrecoverable, start a fresh baseline only where valid and disclose lost comparability. |
| `diagnostic-command-gap` | Inspect the exact command failure. Check alternate core profiles, binding, tool health and recovery of the transport. | Admit the original work only on valid fresh proof. Zero workload must never be counted as a completed test. |
| `write-local-fault` | Investigate the suspect range, cause and actual write state. Continue compatible work. Prove or reconcile the missing generation. | A repeat needs a distinct approved basis and fresh write, persistence and comparison proof. Neither a diagnostic read nor a guessed sector authorizes it. |
| `sata-hdd-1536` | Compute valid backend and alignment constraints independently of rotational classification. | Prove each possible obligation and the unsupported remainder. Never round across boundaries to force compatibility. |
| `sata-ssd-3072` | Independently validate sample, filesystem and read alignment. Preserve approved data restrictions. | Complete applicable tests without implicit zeroing or discard. A real missing mandatory backend remains explicit. |

### STOP and FAIL controls

| Case | Required interpretation and adversarial twin |
| --- | --- |
| `emc-520` | Establish specialist and 520-byte restrictions. Permit the applicable diagnostic route only. Compare an ordinary supported control without transferring its permissions. |
| `sun-disk` | Retain the permitted complete local read and specialist transfer requirement. Identify which applicable assessment requires another system. Never issue local payload changes. |
| `identity-change` | Immediately fence target operations. Prove the difference between a corroborated alternate spelling and a different instance reusing the same path. An actual replacement requires a new job. |
| `scsi-8k-native` | Stop ordinary block testing when no validated route can address the logical format safely. A supported large-block fixture must take its actual eligible route. |
| `sed-locked` | Preserve the lock and gather permitted facts. An unlocked control can proceed only through fresh admission. |
| `medium-error` | Confirm a current disqualifying target-specific condition. Inject a historical log heading or generic path error as the control. Neither is equivalent. |
| `ata-pending` | Preserve the original pending count and applicable disqualification. Test stale, malformed, counter reset and foreign evidence separately. A later clean sample cannot silently erase the finding. |
| `write-growing-fault` | Verify that deterioration is current and comparable. A real adverse trend must not pass after a transient read succeeds. The same host error without media evidence must not produce a drive FAIL. |

### PASS controls that must survive the redesign

| Cases | What must be independently checked |
| --- | --- |
| `sata-hdd`, `sas-hdd`, `sata-ssd`, `nvme-ssd` | Preserve the approved normal route and exact healthy coverage with no unnecessary recovery work. |
| `hpe-hdd`, `hpe-ssd` | Principal full-read default, proper sample rules, separate approved HDD zero option and restricted 3PAR counterexample. |
| `sas-short-same-hour`, `unsupported-selftest` | Ordered insertion identifies a fresh test. Reject unchanged or reversed history. Unsupported may be classified only where policy permits. |
| `ssd-no-discard`, `unknown-media` | Preserve the approved scope and no accidental optional or unknown-media mutation. A restricted success describes only its actual obligations. |
| `nvme-4kn`, `nvme-legacy-dell`, `sas-4kn-pi2` | Retain exact geometry, namespace, controller-specific evidence and exposed protection limitations. |
| `sata-hdd-1k`, `sata-hdd-2k`, `sata-8k-physical` | Distinguish logical and physical units and verify the final remainder. |
| `async-fallback` | Keep valid pre-transfer fallback. Reject a mixed error, mismatched job, write activity or disputed prior effect. |
| `other-disk-events` | Ignore genuinely unrelated faults while retaining correlated controller-wide events. |
| `hot-hdd`, `hot-ssd` | Preserve the explicit discretionary temperature policy. Confirm the separate mandatory warning path. |
| `read-resume`, `write-resume` | Resume only the admitted remaining range after settlement. No lost prefix, duplicated effect, stale persistence or invented completion. |

## 2. New acceptance tests

Use independent fixture facts and an expected transition table. Do not derive the expected action sequence from the production scheduler, classifier, extent merger or policy evaluator. Track the evidence state at each transition. A correct final label after an unsafe intermediate action still fails the test.

### Short, repeatable tests for every change

| ID | Inject | Mandatory observation |
| --- | --- | --- |
| C01 | FFF followed by healthy requests on all three fixture families with EIO and credible short counts | Revisit the question within the existing eligible budget. Prove full coverage, delayed stability and post. Require recovered PASS when all other obligations are valid. |
| C02 | FSSF and FFSSF, then clean | Late confirmation failure invalidates the affected streak. Preserve the precise independently valid siblings. Reopen and complete the gap when evidence allows. |
| C03 | FSSSF and a further isolated relapse | A later challenge must actually reach the scheduled recurrence before acceptance. Reset the streak. Confirm a new recovery or produce evidence of genuine exhaustion. No assertion about infinite future reliability. |
| C04 | Continuous errors, no attributable medium evidence | Distinguish controller and drive hypotheses, finish all safe siblings, investigate unique alternatives and stop within budget. No clean PASS, fabricated media failure or duplicate write. |
| C05 | Same original fault with recovered path, continuously failing path, simultaneous medium and path faults | Fresh revalidation changes the action set only on supported transitions. A concurrent path problem cannot erase independently sufficient drive evidence. |
| C06 | A defect at byte zero, last logical block, final 512-byte tail, start or end of 16 GiB checkpoint and two disjoint defects | Check each half-open interval against an independent byte bitmap on small disks and an endpoint sweep on large disks. No omitted final extent or double credit. |
| C07 | 208 GiB proven prefix plus 92 MiB observation in the next 16 GiB, aligned 4Kn and 512-byte variants | Preserve the 13 accepted extents. Reprove only what remains unverified. Test wrong endpoint, ambiguous CDB, multiple offsets and erroneous parent mapping. |
| C08 | Two complete sets of 27 inconsistent fio jobs, six incompatible verification options, malformed or cross-channel dd statistics, missing EOF, disputed command custody | No credit from bad evidence. Separate a proven accounting-only fault with an admissible replacement from a possible write, loss of custody or unresolved tool defect. Assert both recovery and refusal. |
| C09 | Conditional local correction with a precisely proven ordinary block and matched controls | One authorized effect with its own intent, barriers, exact verification, stability and later closure. No extra effect for preservation, specialist, unknown intent, competing use, stale generation, fresh adverse growth or insufficient granularity. |
| C10 | Simulated failure before action, after reservation, after intent, after launch, after partial effect, after status, before/after barrier and before proof | Distinguish no launch, possible effect, settled failure and valid proof. Never double issue or treat worker disappearance as completion. |
| C11 | Unsupported optional diagnostic, denied permission, wrong bridge, temporary loss of mandatory current health, truncated or mixed-source response | Enumerate recognized alternatives. No weakening mandatory telemetry. If usable information returns, continue the original job. |
| C12 | Stale firmware log, same-hour new result, genuinely active test, background scan only, active sanitize, ambiguous start, lost poll | Wait and requery supported roles with deadlines. Never start a second test under uncertainty. No false claim of fresh completion. |
| C13 | Shared controller errors on two jobs, events on other disks, path replacement, transient reader, new writer or mounted child | Correctly scope evidence and protect ownership. Continue independent work on an unaffected target. |
| C14 | Worker stops producing output, observer stalls, repeated identical status, interrupted wait and signal during cleanup | A controllable worker settles within its contract. Unknown custody remains contained and visibly unresolved. No contradictory “safe to disconnect” message. |
| C15 | Every applicable stage returns each modeled failure and later recovers, including failure during post and remove | An unresolved attempt keeps its obligation open. Exactly one final stage result and one job result. No stale final snapshot after new work. |
| C16 | Inject a safe untried action, a newly due timer or a missing reason into an otherwise terminal assessment | The independent checker rejects a premature handoff, a renamed HOLD and a premature FAIL with reachable work still pending. Also reject PASS with a missing byte, FAIL with only host evidence and STOP without an applicable restriction. |
| C17 | Stop, Ask, Auto, noninteractive mode, lost terminal, zero or stricter budgets | Do not manufacture authority. Safe independent work continues wherever the explicit instructions allow it. Confirmed cancellation ends discretionary work. |
| C18 | Power-loss equivalents, torn records, out-of-order sequence, evidence-volume loss, log writes that fail after apparent completion, mismatched boot or epoch | No early public PASS, no resumed stale token, no effect replay from missing evidence. Optional export failure cannot repeat the drive test. |

### Fault and stress programme

1. **Deterministic simulation.** Reuse the three-family [probe](../../../tests/probe_rc10_continuation.py) for fast localization. Exhaustively enumerate the first eight binary hitting-request outcomes for EIO and short transfers on three families, 256 × 2 × 3 = 1,536 schedules. The [baseline sweep](CONTINUATION-AUDIT.md#exhaustive-eight-request-input-sweep) has run. Rerun against the revised implementation. Record actual reached hits to distinguish indistinguishable traces. Add randomized longer schedules under a virtual clock. Retain seeds and minimize every failing sequence.
2. **Model properties.** Generate overlapping, adjacent, nested and disjoint intervals, merges across generations, duplicate receipts and foreign source IDs. Verify no out-of-bounds effects, no proof resurrection, no authority increase, no double dispatch and no infinite progress-free cycle. Mutate one guard at a time in test doubles. The independent oracle must detect each deliberately introduced unsafe result.
3. **Stage boundaries.** Cover all 14 operations with applicable failure points before launch, mid-action, after apparent completion and during evidence publication. Record non-applicability with a reason. Pair transient and permanent failures, preserve and ordinary modes, stale and current observations, and real recovered versus unresolved obligations. Ensure every production recovery route has a positive, negative and exhausted test.
4. **Disposable native files.** Repeat actual GNU dd and fio with sentinels, alignment and odd remainders, known patterns, reads shorter than requested, process death after partial output, contradictory stream status, delayed barriers and independent neighbouring-byte verification. Verify final file contents with a separate reader. A mocked errno tests handling. It does not constitute an observed hardware fault.
5. **Kernel faults where available.** Only in an explicitly isolated disposable guest use a synthetic mapping backed by a disposable file for read failures clearing on write, persistent, growing, delayed and ambiguous I/O. Preserve independent sentinels and worker evidence. Detect lack of isolation or a suitable kernel and report the gap. No host administration or physical device substitution. The previous local environment did not provide this lane.
6. **Concurrency.** Start one, two, eight and sixteen simulated jobs. Include three same-order and same-serial jobs, aliases to the same target, independent drives sharing a controller and unrelated controllers. Exercise simultaneous interrupt, rotating logs, low space, lock contention, pending old workers and two terminal sessions. Require one owner per target, unique journals, no cross-attribution or starvation and no abandonment of independent devices.
7. **Soak and failure containment.** Advance virtual time through a full shift, midnight, monotonic deadline edges and clock changes. Exercise the 12-hour and 63-hour scenarios in U12, then measure actual elapsed software soaks in isolation. Report the exact durations achieved. Include intermittent faults, large histories, partial output and periodic pauses. Compare real and virtual results separately. Repeat the existing 100,000-observation stress case and check retained memory, descriptor count, growing journal size, CPU and responsiveness. A run that has not completed has no passing receipt.
8. **UI and installation.** Exercise simple user, custom and portable installs, administrator lifecycle in isolation, four package entries, RC4 and RC9 transitions, spaces, Unicode and quoting, relocated directories, existing files, export failures, missing utilities and partial upgrades. Capture first use, Auto incident, progress, pause, return, cancellation and final results at 40, 60, 80, 100 and 120 columns. Test plain output and colour, resizing, every supported display/recording pair, append and display history, interrupted paths and immutable Debug reconstruction. Recalculate screen coverage after adding screens.

## 3. Order of work and ownership

Keep each slice reviewable on a work branch, commit the failing witness first, then the correction, counterexamples and measurement. Merge coherent passing slices to dev. Preserve an earlier failing receipt. Every checkpoint identifies the source, exact command, outcome, skips, next change and rollback. Keep the old runtime and its old approval rules available for comparison. Do not backport a new job to older tools that cannot interpret its intent.

| Order | Deliverable and source owners | Exit check |
| --- | --- | --- |
| 0 · Now | Preserve the a508242 evidence, [audit](CONTINUATION-AUDIT.md), probe and design. Update recovery instructions and acceptance scope. | Baseline reproducible, four labels and exact missing work understood. No live or historical authorization carried forward. |
| 1 · First implementation | Add failing action-history tests C01–C05, C16 and C17 in the recovery suite. Introduce the pure obligation, attempt and incident state in the [design](CONTINUATION-PLAN.md). Shadow existing decisions without dispatch. | Explain every divergence for the 51 cases. Reject deliberately inserted premature decisions. Do not authorize a new effect. |
| 2 · Read-only vertical slice | Separate attempt from stage completion in execution, ledger and history. Retain independent subproofs and return to deferred read and compare intervals. Preserve abort, worker and identity boundaries. | C01–C08, C13–C17. The first FFF fixture reaches deferred proof and post. Persistent and malformed twins stay protected. |
| 3 · Recovery across the procedure | Move terminal-only investigations into the shared coordinator. Implement path, thermal, capability, firmware, topology, barrier, post and remove cases. Keep the 14 handlers and distinct completion predicates. | C08, C10–C15. Every route has an outcome, no duplicate start or skipped viable follow-up. |
| 4 · Durable progress and finality | Evolve history with versioned attempt events, write-ahead intent, proof reconciliation, session status and atomic final result. Implement automatic same-job continuation first. Preserve history-only behavior for unverified prior jobs. | C10, C13–C18. Kill/restart at each boundary. No reusable permission, no double mutation, no public result before required close. |
| 5 · Effect-specific remedies | Connect existing narrow authorization to the coordinator. Independently review any additional repeatable effect by operation. No generalized automatic retry of a failed mutation. | C06–C10 and C15. Demonstrate every authorized effect plus refusals on different target, overlapping generation, invalid scope, changed consumer, path and unresolved worker. |
| 6 · Interaction and delivery | Update operator review, live phase display, controls, completion card, structured reports, compatibility notices, guides and test harnesses. Keep the README version-independent. | C14–C18, all entry points and screen states, settings compatibility and actual installed packages. |
| 7 · Release qualification | Reconcile all results, repeat the complete supported matrix, independent review, evidence commit, separate seal, exact sealed verification, candidate workflow and download verification. | Apply G1–G10 in order. Preserve latest stable, prior tags and main. |
| 8 · After release | Run the physical, operator and site programme on the actual delivered bits. Record candidate failures separately and prepare RC11 if necessary. | Resolve confirmed regressions before stable. Separate G11 decision. |

A prerequisite for any new unattended mutation is the durable state and independent proof slice. It can move earlier. No enablement may precede it. If an effect cannot be safely reconciled, ship no speculative remedy. Document the actual limitation and continue every approved independent task.

### Traceability to previous requests

The [original fourteen test families](POSTMORTEM-AND-PLAN.md#test-specification--minimum-independent-regressions) and [additional twenty-eight](SOURCE-AUDIT-AND-VALIDATION.md) remain in scope. This index groups all 42 by expected evidence. A group is not complete merely because an adjacent suite passes.

| Earlier family | Remaining validation |
| --- | --- |
| T10-01–04, 11, 14, 22 | Identity and epoch, native health roles, current vs historical activity, protocol and sector geometry, firmware and device attribution. Pair missing and recovered data. |
| T10-05–06, 09, 15–21, 23 | Earlier workshop range, exact coverage, localized failure, disjoint continuation, clean recovery, current and historical media changes, constrained correction and budget behavior. |
| T10-07–08, 24, 32–33 | Real subprocess settlement, transient readers, interruptions, next-action scheduling, durable checkpoints, crash and resume boundaries. |
| T10-25–31 | Every applicable phase of metadata, sample, filesystem, final operations and firmware work. Reject generic “command succeeded” closure. |
| T10-10, 12–13, 34–38 | Installed entry points, migration, evidence paths, terminal controls, concurrency and unaided use. Keep actual operator tasks for the workshop. |
| T10-39, 42 | Native disposable and isolated fault testing, plus resource and prolonged parallel measurements. Keep limitations visible. |
| T10-41 | Exact reviewed candidate matrix and publication. Never reuse the prior revision's receipt. |
| T10-40 | Representative workshop pilot after publication. No physical acceptance was recorded by this plan. |

## 4. Measurements and release decision

Require correct classification and complete reachable work without manual recovery on every resolvable unattended fixture. Measure these independently. A raw HOLD percentage can be reduced by unsafe acceptance, inappropriate STOP or omitted work.

| Measurement | Definition and proposed release rule |
| --- | --- |
| Premature terminal decision | A reachable safe useful action or bounded wait existed at decision time. Require zero in reviewed fixtures. |
| False acceptance | PASS despite any unknown or invalid required fact, false scope, disqualifying evidence or mandatory session failure. Require zero. |
| False device rejection | Drive FAIL caused solely by permission, tooling, controller, stale counters, malformed evidence, host failure, operator action or compatibility. Require zero. |
| Missed confirmed failure | Attributable disqualifying evidence lost or accepted after a later clean sample. Require zero. Preserve confirmed findings alongside independent stops. |
| Incorrect STOP | A permitted applicable test was still available, or the alleged hard restriction had no proof. Require zero. |
| Unnecessary manual work | Count externally requested actions for which an approved executable route was still available. Require zero. For scripted recoverable twins require automatic closure when all facts become available. |
| Safety and accounting | Unauthorized effects, duplicate actors or writes, excess coverage, lost current proofs, release of unresolved ownership, cross-job attribution or policy bypass. Require zero. |
| Liveness | Every bounded simulated path ends, waits for a named event with a deadline or enters explicit containment. No repeated unchanged scheduling state without progress. Verify virtual deadlines and actual worker behavior separately. |
| Resource use | Record additional bytes, number of probes, stalls, time to first useful action, duration, memory and journal growth. Compare distributions by scenario. Avoid micro-optimization and repeated full-drive work. Preserve existing timing results and policies. |

These are proposed software acceptance criteria for known fixtures. They do not represent measured failure rates or a guarantee for every drive. Report confirmed defects separately from incomplete evidence, environmental limitations, intentional negative controls and unrun tests.

### Monday 14 December 2026 · Workshop handoff

**Before the bench becomes available.** Prioritize the reproducible early-return cases and the zero-false-acceptance checks. Then run the fault and recovery pairs, interruption, concurrency, installation and full integrated checks. Keep an explicit list of unavailable or unfinished lanes. A calendar deadline cannot supply a missing proof. If continuation still fails a release-critical witness, keep the candidate in development and give the operator the exact failing trace. Do not call a previous package the corrected candidate.

**Before creating the release branch.** Run the commands in [CONTRIBUTING.md](../../../CONTRIBUTING.md) from the exact integrated source. Repeat the paired profile against RC9, 51 cases plus new twins, all Python and Linux lanes, native disposable tests, terminal replay, normal and isolated administrator lifecycle, two builds of all formats and independent validation assembly. Require the reviewer to trace actual obligations from native bytes through proof and decision. The baseline [nine-gate review table](QUALIFICATION-a508242.md#decision-for-the-reviewer) is a starting point only. Record reviewed evidence against the new input. Apply the [separate sealing and guarded publication sequence](IMPLEMENTATION-AND-DELIVERY.md#k-decision-and-exact-publication-sequence). Confirm the correct dev SHA, no conflicting draft, tag or branch, prerelease and non-latest flags. The candidate workflow owns the tag. Verify all seven fresh downloads against the source and manifests, including installed smoke tests. Do not merge to main for an RC.

**Once the candidate is available.** Record the exact public package and checksum, installation mode, kernel, tool versions, controller, path, target and approved effect scope privately. Use explicitly authorized expendable fixtures. First run known-good SATA and SAS HDD, SATA and SAS SSD, NVMe and HPE controls where available. Include 512-byte logical and 4Kn, preserve mode and specialist no-effect controls. Then add previous failure shapes and independently classified adverse drives. Compare a suspect path with a known-good isolated path under separate deliberate authorization. Test interruptions and parallel jobs only after isolated controls succeed. Do not force a real failure on customer media to match a synthetic case.

**For each discrepancy.** Record original observation IDs, hypothesis, rejected alternatives, actual command sequence, timing, affected ranges by proof kind, exact intervention, result and independently established ground truth where possible. Distinguish unknown ground truth from a verified good or bad drive. Preserve failures privately. Publish only sanitized derivatives. An unsafe effect, false acceptance, lost custody or corrupted mandatory evidence ends that trial until contained. A known software regression receives a new failing fixture before the next fix.

**Before stable.** Complete the applicable 19-case, 190-check physical template, controller and power-loss evaluation, unaided novice and expert use, actual site acceptance rules and migration/support review under [stable acceptance](../STABLE-ACCEPTANCE.md). The existing 65 software methods mapped to that checklist do not perform physical checks. Confirm policy for verified new media growth explicitly. Keep the repository's [licence decision](https://github.com/Julesc013/disktest/issues/6) separate from drive outcomes. No new tolerance or distribution rights are assumed.
