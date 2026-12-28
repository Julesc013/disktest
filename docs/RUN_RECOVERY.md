# Interruption and run recovery — 0.9.0 candidate

**Historical reference for earlier releases.** For DiskTest 0.9 RC14, see [guided controls](../source/disktest/README.md#guided-controls) and [interrupted operations](../source/disktest/README.md#recover-an-interrupted-direct-sas-write-or-self-test).

**While a job is open**, [review outstanding work or change the surface action](SURFACE.md#continue-an-open-job). Check which effects, ranges and final observations will run before choosing Go. Back leaves the approved job unchanged. Done commits and closes the result. A new test starts separate setup without prior authority or coverage.

The RC10 job-history route records supervised intent, actor settlement and exact accepted/invalidation evidence in a private persistent off-target file independent of optional activity logging. Restart remains deliberately settings-only. [The broader incident recovery specification](0.9.0/rc10/RECOVERY-AND-VERDICTS.md) and the current qualification receipts remain the authority on the completeness of individual remediation routes.

### Sharing a controller

When the Linux device path identifies a common adapter, participating jobs take turns issuing incident probes on that adapter. Live transfers on other adapters continue independently. The waiting job keeps observing its own target and must pass its own custody and dispatch checks after admission. A queue position grants no device authority. An inherited worker ticket can remain occupied after the parent exits. Inspect the worker before attempting to take over the device. Never delete a live ticket to accelerate another job.

The adapter key comes from the nearest PCI ancestor or a local SCSI host in the system device path. An unavailable key leaves controller sharing unknown. This mechanism does not pace ordinary transfers, establish which device caused a fault or arbitrate other hosts and unrelated programs.

### Timing a recovery read

The ordinary workload timeout also applies to each independently approved recovery read and comparison. Automatic timing allows 600 seconds plus one second per MiB of the scheduled extent, capped at seven days. A selected workload timeout replaces that calculation. Any shorter remaining incident or total allowance still applies. Controller queue time and launch checks cannot renew a selected lifetime limit. The size calculation is a supervision bound. It does not predict completion time.

### When a read leaves a gap

A checkpoint is a part of the drive read in one request. If the request fails, the reported position is a clue. Only separately verified ranges earn credit. The unresolved byte count may therefore exceed the size of the suspected problem area.

In Auto, a limit of zero investigation rounds permits no diagnostic retry. DiskTest can still read later checkpoints in the approved plan once it verifies that the failed request has ended and the same drive and path remain safe. An earlier gap can remain open while another checkpoint is investigated. A successful retry cannot settle a separate finding. An unsettled worker, a mixed path failure or a changed drive blocks this continuation. The limit grants no authority to write, repeat a comparison or override a Stop or Ask decision.

### Recovering an operation

DiskTest distinguishes a paused owned worker, a recoverable native interruption within an approved invocation, and a new process restoring old settings. Each has a different evidence and authority boundary.

| Situation | Available action | What carries forward |
| --- | --- | --- |
| The same process still owns a paused operation | Review the status and choose Yes at **Resume this run** | The existing approved plan and that process's recorded progress, subject to current execution checks |
| A settled native surface command is interrupted for a recognized recoverable cause | Auto/Ask can repeat its bounded read, compare, zero-write or exact sample | Exact completed checkpoints in the same invocation; no credit for unproved in-flight bytes |
| An executed run was interrupted or stopped and has matching historical job state or a legacy recovery record | Reuse its settings, review the new plan and approve a fresh procedure | Validated selections and historical context only; every selected stage starts afresh |
| Only a historical text log exists; no valid job state or settings record exists | Review the old evidence manually and start a fresh audited invocation | No automatic settings restoration or completed-stage credit |
| The target, required observations or loaded policy no longer matches the record | Select and review settings afresh | The rejected record grants no permission or coverage |

Startup inventory preferences are invocation-only. The reviewed saved-run recovery field schema does not serialize or reapply them, and older recordings retain their original selection meanings.

**Review restored settings.** Current explicit guard and recovery selections take priority over historical suggestions. Check the [effective values and their origins](0.9.0/rc10/README.md#defaults-and-side-effects) before approval. Old records may lack selection origins.

## A read fails repeatedly

**HOLD · read cause unresolved (exit 6)** means the drive remains unqualified. Look for the original interval, the response to smaller reads and the unverified byte count. A fault that returns after success, a failed validation after subdivision or an error down to one logical block may require a different controller path. Keep the drive out of stock. Isolate the connection and repeat the disputed checks under fresh approval. DiskTest cannot identify failed media from a host read error alone.

A settled generic read error or credible short transfer can leave a suspected interval inside a larger unproved request. A byte count alone earns no coverage. DiskTest can recheck that interval using the same operation and prove the surrounding bytes independently. A comparison still needs current persisted data and the original expected pattern.

If the first two confirmations both fail, DiskTest checks whether a different read is useful and permitted. It can prove one outside range, revalidate the path and health, then test the suspect range in two aligned pieces. These probes earn no coverage. Recovery still requires three fresh whole-range confirmations, an independent outside control, a later exact challenge and matching health and command records. The sequence needs enough room for both outside checks and enough remaining allowance. It cannot authorize a write.

In Auto, if a smaller diagnostic read also fails, DiskTest can divide that request in two again. Each new pair needs its own failed parent. Each child is strictly smaller and aligned. This follows one nested failure down to the logical block size. It never extends a write allowance or a selected round limit. Selecting ten rounds explicitly is binding even though the ordinary initial allowance is also ten. A route still has a 64-request guard.

If a separate outside range fails, DiskTest records its entire unproved extent and command separately. A settled generic fault can leave another independent read available after current target and kernel checks. A mixed transport failure prevents that continuation. Neither range gains proof from the other.

When no sibling earns coverage, DiskTest can still continue to an independently approved tail or fallback diagnostic. It first checks each original dispatch against the ordered receipt, invocation, exact arguments, terminal observation and current target. A lost, duplicated or unsettled dispatch cannot support continuation. A fully failed read remains incomplete even when the extended self-test succeeds.

With a persistent failure or a relapse, look for the unverified interval and the last successful independent work. A clean sibling cannot clear the gap. A selected recovery limit still applies. An isolated NVMe firmware temperature indication is advisory with guards off, including during this verification. Other health failures and explicit thermal protection still apply.

## Recover a settled surface interruption

### Brief ownership contention

During data stages DiskTest scans all visible target, child and mapped management endpoints and mount/swap/holder state. A verified read-only whole-disk opener may be transient. The program waits at an existing idle or settled boundary, or suspends its supported native data worker and confirms the owned tasks are stopped. It requires two successive full clear observations, separated by at least 250 ms, within 30 seconds for that wait and a 600-second cumulative target-ownership waiting budget without new accepted contiguous surface coverage. The budget covers the wait and its observations, subject to actual worker settlement. Only new accepted read/comparison coverage or newly persisted write coverage renews that cumulative allowance. Repeated or unproved bytes do not reset it. A disappearing descriptor with unknown access is only eligible for another observation at an already-settled idle boundary. A writable, management, persistent or unreadable consumer, changed identity/topology, active holder, mount, swap, thermal stop or unsafe evidence remains a stop. No process name, PID or read-only flag grants concurrent access. DiskTest never signals a foreign process.

A zero-status native transfer that already copied its exact range is retained through a successful ownership wait. The program continues to the remaining persistence barriers on the same approved target instead of rewriting that range. A narrowly recognized temporary `blockdev --flushbufs` rejection can repeat the same barrier under the configured Auto/Ask/Stop strategy and repeat allowance after renewed safety checks. A successful host barrier does not establish persistence by itself; every required device barrier must complete. A genuine failed/ambiguous barrier leaves persistence incomplete.

The whole-device advisory flock is held only through approved long read, zero and comparison stages, and released at their settled boundary. It helps cooperating operating-system services avoid partition rereads during those stages. It does not fence arbitrary privileged or remote processes and does not replace consumer observation, approval, geometry binding or persistence evidence.


For larger full-device workloads the reviewed plan divides the exposed logical range into roughly 16 GiB checkpoints, with aligned boundaries and at most 1,024 extents. A completed exact read or write with required persistence becomes accepted evidence. A recognized pure interruption can replay the interrupted extent from the last accepted checkpoint, including up to 1 GiB of prior accepted read/compare coverage or 64 MiB of prior persisted zero-write coverage. The entire unproved extent is repeated, so actual replay can exceed the overlap. A bounded CRC sample is repeated only in its original exact scope.

The replacement must use the same target, operation, reviewed effect and end boundary. DiskTest revalidates geometry, ownership, current use, health, permission and evidence destination first; the earlier worker must be settled. Overlap never inflates unique coverage. Recovery obeys Auto/Ask/Stop, retries and question-specific deadlines and exact repeat limits. It is not permitted after explicit Skip/Quit, an unresolved worker, mixed I/O/media evidence, changed identity, lost output or an unsafe gate. A write is never inferred to have completed from interrupted progress. Targeted I/O-fault investigation is separate; see [diagnostics and limits](DIAGNOSTICS_AND_LIMITS.md#what-recovery-is-allowed-to-do).

## Pause, return or quit deliberately

**While saving evidence**, a pause request can take a moment to appear. The writer finishes the current exchange before the interactive controls open. Keep the session connected. A service stop or hangup takes priority over pause. Without an interactive terminal, Ctrl+C requests a stop.

Ctrl+C opens or retains safe interruption controls in an interactive terminal. Repeated Ctrl+C keeps the controls open. Read the status: a host transfer can be paused as the same owned worker, a metadata operation may need to reach a boundary, and an autonomous firmware self-test may continue inside the drive.

The available choices appear once after that status and any relevant warning, above the short question or in its menu. Brackets show the initial default. In line mode, a blank Enter uses that default; keyboard arrows/Tab change focus, the brackets update, and Enter selects the focused choice. **No or Enter** below means leaving the initial No default selected.

**Resume this run** defaults to No. Yes resumes when its current execution requirements are satisfied. No or Enter opens **Quit this run?**. Yes there ends the run once the required worker state is established; No or Enter returns to Resume without restarting work. A skip action, where offered, ends that step at its supported boundary and leaves required uncompleted evidence missing.

At the work-order, Start or scoped-continuation question, No or Enter also opens the quit question without approving work. Declining to quit returns to the pending decision. Accepting a scoped continuation still needs only one Yes; there is no second approval after acceptance.

Optional **Pause after stages** is off by default. When enabled, a completed stage waits for Enter to resume the already approved plan after current checks. That acknowledgement does not require typing Yes. The screen names the completed stage, then shows these choices and the short prompt:

```text
Continue [Enter] | Back [b] | Quit [q]
Next action [Continue]:
```

Back redisplays the approved plan; completed work cannot be undone. Use q or Ctrl+C to open quit controls instead.

Terminal loss, EOF or termination without an interactive answer cannot become permission to continue. A kernel task blocked in uninterruptible I/O may outlive userspace signals. DiskTest retains containment and ownership while an owned worker could still affect the target; it cannot promise immediate cancellation, rollback or recovery after loss of power.

## Reuse settings from a previous run

RC10 retains the RC9 default of no optional operator activity file (RC7/RC8 defaulted to Verbose). Meaningful managed invocations retain a separate private Debug journal; executed qualification also establishes independent durable job history. With an active operator file, DiskTest writes a separate private `<activity-log-stem>.recovery.json` file beside the selected log (the default is directly under the verified operator home). Earlier `disktest-<run-id>.recovery.json` records remain supported. It records the observed stable identity, geometry, protection/security state, current policy digest, selected settings, last recorded stage and bounded progress context. It saves at run start, before a stage, after that stage's evidence is synchronized, and at finalization. The conclusion shows the recovery path when available.

The last recorded stage describes where the earlier process had reached. A record saved before a stage does not prove that stage finished; an old completed row does not prove that the drive's contents or health remain unchanged. No row from this record is imported into the new execution ledger.

For the ordinary interactive workflow:

1. Keep the prior job record in the configured independent history directory; for a legacy sidecar, select an activity log in the directory holding the previous sidecar.
2. Select the drive and check its physical identity.
3. Review **Previous run found**, including the matching drive, saved age and recorded stage.
4. Answer **Reuse these settings for a fresh run**. No or Enter keeps the current selections. Yes restores validated selections; neither answer starts a test.
5. Review the newly derived procedure and complete fresh work-order, exception and Start approvals before testing.

DiskTest checks for unfinished jobs independently of optional activity logging. An interactive run without `--yes` may also look for legacy recovery sidecars when operator logging is enabled. That search uses the active operator file directory or verified home (isolated state directory in simulation). The explicit `--recover PATH` route can review a matching record separately. Mandatory Debug defaults to the verified account’s state directory; direct root uses /var/log/disktest, not the default operator file location. It offers the newest eligible unfinished record updated within 24 hours. It does not search other directories or follow links.

To review a specific record, including one older than 24 hours, use an interactive terminal and replace both paths below with the actual selected target and record:

```sh
sudo /usr/local/bin/disktest \
  --device /dev/disk/by-id/REPLACE_WITH_DRIVE_ID \
  --recover /off-target/logs/disktest-REPLACE_WITH_RUN_ID.recovery.json
```

This flag selects a record for review; it does not start work automatically. The 24-hour suggestion window is a convenience, not an authorization or a claim that yesterday's contents are unchanged. Explicit older records must pass the same identity and settings checks.

## What a fresh run requires

Restoration requires matching observed model, serial/WWN, firmware, protocol, medium, namespace, capacity, logical/physical geometry and protection/security observations. A serial number, filename or timestamp alone is insufficient. A new device path or Linux instance number is checked through fresh discovery and ownership; it is not trusted merely because an old record names a drive.

The independently loaded current policy digest must match. Recovery cannot load an old policy path or weaken the current full-write, full-read or full-compare requirements. Restored settings and step selections pass the ordinary typed configuration validators. The selected current log path remains current. Explicit current invocation, interactive selections and deliberately configured preference values for recovery mode, ordinary retries and the five RC10 fault limits remain current, even if they equal release defaults. In the absence of such a current selection, validated historical values and the reviewed legacy migration apply. The effective local-write round maximum is the smaller of the selected total incident rounds and selected local-write rounds; it is not permission to perform a write.

A saved record does not establish whether its self-test value was originally a default or an explicit choice. Before the adoption question, recovery explains that reusing it makes a new current self-test request. Requested tests remain unmet obligations when unsupported, prohibited or disabled. Declining adoption keeps the current choice; adopting settings does not import an earlier origin, approval or test result.

The new run obtains fresh observations and command-backend selections. It clears old work-order approval, destructive permission, plan approval, exceptions and removal/hotplug permission. A physical-label check already completed against the fresh target in this invocation can remain; the recovery file cannot supply it.

**A recovered run starts the selected procedure from the beginning.** It does not skip a previously completed stage, resume a byte offset, count an incomplete write as complete or reuse an old PASS. Earlier writes may already have altered the drive. A new approved write can overwrite it again; no rollback is promised. Keep the original log as evidence of the earlier run.

## Bounded files and honest failure reporting

Recovery records contain known structured data, never executable commands. Reads are limited to 64 KiB per record and reject unknown or duplicate keys, invalid types, future timestamps, checksum mismatches, symlinks, hardlinks, non-private permissions and files that change during the read. The checksum detects corruption; it is not proof of company authority or of completed effects.

Automatic discovery examines at most 4,096 directory entries and considers at most 128 candidate records. A truncated search is reported; use `--recover PATH` to select a specific record. The directory must pass the off-target backing storage checks. File operations are supervised and bounded. Each saved snapshot is synchronized and published atomically beside the enabled log; the original text log is not overwritten.

If the auxiliary snapshot cannot be saved, DiskTest reports recovery unavailable without reclassifying that filesystem failure as a failed drive. An existing primary-log failure, lost worker containment or failed command supervision still blocks affected progression. After a crash, the latest complete record may predate the last operation; this cannot become completion credit.

With optional activity logging off, no legacy sidecar is created; executed qualification still has independent job history. Target-free inspection and settings-only review remain available. Inventory-only and plan-only runs do not open a qualification job.

The separate `--recovery auto/ask/stop` setting controls bounded diagnostic investigation after an operation fails. It is not the saved-run `--recover PATH` option. See [settings and policy](SETTINGS_AND_POLICY.md) and [diagnostics and limits](DIAGNOSTICS_AND_LIMITS.md) for those execution rules.

## Supported saved-settings versions

RC12 accepts validated schema 1 recovery records from 0.8.5 and reviewed 0.9.0 RC1 through RC12 producers. Only a compatible reader accepts the optional typed surface selection and SAMPLED or SHORTENED stage history. Current explicit workload controls replace the entire saved workload. The target, current use, policy and approved effects always require a fresh review.

The RC 1 to RC 2 migration uses the same strict settings schema. It preserves validated selections, input mode, Auto/Ask/Stop and retry limits. The review explicitly states that approval, coverage and used recovery allowance start fresh. It does not resume earlier work, import completion or grant authority; the target and current policy must still match before fresh procedure approval. This reviewed compatibility path does not implicitly admit another candidate.

The original 0.8.5 allowlist remains required. Its input mode starts at Auto. Previously zero retries disabled all optional recovery; RC7 migrates that selection to Stop. The numerical repeat limit is preserved, but distinct useful alternatives are no longer counted against it. Preferences schema 4 retains these choices and introduces independent path selections and fault limits; saved recovery-semantics revision 2 explicitly expresses the ordinary repeat policy. The RC10 settings extension records the fault limits in supported producer records. Legacy schema 1 also requires a new explicit logging choice where enablement is ambiguous. No prior authority, coverage or result is imported.

## Independent RC10 job history and profile-selected locations

**Inspecting native handles.** The job records the measured parent and child paths, kernel device numbers and descriptor lifetimes. A descriptor number can be reused after a partition is removed. Treat it as meaningful only within the recorded lifetime. An unmatched intent is evidence of a possible effect even after a worker exits. Verify the actual target, activity and current layout before reviewing further work. Never copy a recorded descriptor into a new command.

Before approved qualification begins, DiskTest establishes a new single-link private (0600) job record on a verified persistent filesystem independent of the target. The default is the verified account's state directory (direct root: `/var/lib/disktest/jobs`); `--recovery-state-dir DIR` or schema-4 `recovery_state_dir` selects another destination. A missing, volatile, unreadable, unsafe or newly failed mandatory state destination prevents further admitted work; it is not a drive fault. Simulation explicitly identifies synthetic backing and creates no physical-drive test result.

```sh
disktest job inspect /off-target/jobs/job-REPLACE_WITH_ACTUAL_ID.job.jsonl --json
disktest job inspect REPLACE_WITH_ACTUAL_32_HEX_ID --json
```

Without `--json`, a committed job displays its existing decision ID, result and reason. The same files can be inspected again without creating a new decision. For interrupted work, compare **Outstanding native intents** with **Effects without completion proof**. A worker can have exited while a payload still lacks the device persistence barrier or a firmware test still lacks its final observation. The first eight outstanding effects are displayed. Use `--json` for the complete `unreconciled_effects` list, command identities and possible parent ranges. Each range starts at the first byte and excludes the upper bound. Unknown placement can include the entire parent. Keep the drive isolated until the worker, layout, firmware and outstanding effects have been checked.

Inspection is target-free. It verifies sequence ordering, record hashes, owner, permissions and observed actor-intent/settlement relationships. A torn final line yields an incomplete valid prefix; a corrupt complete record is refused. Historical coverage is reconstructed only from recorded proof IDs with corroborating successful settled observations, explicit aligned endpoint scopes and recorded invalidations. Inspection reports per-stage/kind/target-epoch accepted interval unions, intervals not subsequently invalidated in the retained prefix and unverified complements against the exposed logical capacity. Complements do not assert that a sample stage required every byte, and even an uninvalidated historical interval does not establish present device contents. The output limits exact interval display to 4,096 intervals; if a group's detailed ranges exceed the remaining display budget, exact counts/bytes remain and its omitted interval lists are null. The original record retains all underlying data. Hash continuity detects corruption, not malicious rewriting by a trusted file owner.

An interactive invocation also offers a bounded check for recent matching incomplete jobs in the selected state directory even with activity logging off. Use `--recover ID` or `--recover PATH` to explicitly choose a job. Legacy `.recovery.json` remains readable through its old bounded route. Current identity, protection/security, geometry, policy and typed selections must match. No old authorization, accepted intervals, worker custody, bytes, write position or result is imported. Current stricter requirements are preserved. A proposed record is never permission to start operations, and declining it retains current selections.

The job-directory scan is capped at 4,096 entries, 16 candidates and 128 MiB total candidate contents; each history is capped at 100,000 records and 128 MiB. The reader reports truncated lookup or sample detail and never interprets a missing record as successful I/O. Job intent and settlement are synchronized near their custody boundaries; noncritical observation records may be batched without crediting unproved effects. Mandatory job-state closure must synchronize before an optional qualification report is exported. Report delivery follows in the invocation Debug and operator activity records; it does not append to the closed job history. An unsuccessful mandatory close leaves the run's delivery incomplete, not a claimed drive failure. This implementation does not claim reboot continuation.

### Earlier descriptor records

RC10 and RC11 histories can contain descriptor names without measured open and close records. Inspection checks the original decision, command arguments, reported device geometry and internally consistent scopes. The JSON field `legacy_descriptor_history` is true when these older scopes are encountered. The reader cannot prove the descriptor lifetime, access the original drive or grant present work credit. Preserve the original files. Current jobs require their own measured bindings.
