# Linux workshop procedure — DiskTest 0.8.5

This is the human-readable procedure implemented by the supplied runtime. It is one procedure with operation-specific applicability. Exact commands are generated from the measured device and available backends; select **commands** in the review screen to inspect them. A manual substitution must satisfy the same identity, range, effect and evidence requirements.

## Configuration that must remain intact

The received configuration is the baseline to preserve, unless a separate authorized specialist process establishes otherwise. Received state is not proof of original factory state. Disktest does not low-level format, change logical block length, enable/disable PI, replace encryption keys, unlock, set passwords, reset security, sanitize or change namespaces.

An approved payload test does change user-addressable data. Temporary GPT/ext4 creation also destroys existing logical metadata. Preservation of PI **configuration** does not mean that protection tags associated with rewritten data remain byte-for-byte identical. Disktest neither certifies every tag end to end nor claims knowledge of encryption keys. An existing recognized encrypted container is preserved by prohibiting destructive stages.

## Sequential procedure

**1. Select the exact target.** Enter the device reference. The program normalizes an established reference, claims its local ownership scope and collects identity and topology. It never chooses a similar disk or supplies a missing NVMe namespace by guesswork.

**2. Check the physical label against the identity card.** Verify model, serial/WWN, capacity, OEM label, protocol/transport, medium, logical/physical block sizes and visible protection/security observations. Confirm the card only when it matches. A typed replacement is an expectation to verify, not permission to overwrite measured facts.

**3. Establish permitted work.** Check mounts, swap, holders, mapped devices, openers, array/pool membership and relevant aliases. Loaded unrelated modules are not ownership proof. A temporary unrelated opener can receive a bounded recheck; it is never forcibly killed. Shared/fabric ownership remains an explicit limitation until it can be established safely.

**4. Collect supported health and capability evidence.** Use the verified smartctl route and the protocol's native inquiry/identity/capacity commands. Recognized optional query incompatibilities can use a narrower equivalent observation. Missing mandatory evidence remains missing; a command error is not automatically a disk defect. If Linux does not expose an ordinary usable block endpoint, retain useful supported native diagnostics and explain the restriction.

**5. Choose optional evidence logging.** Default is no file. If enabled, accept or replace the safe proposed filename; default file detail is the highest level. The destination must not be backed by the target or violate the log safety checks. Display and log verbosity are independent. A log-open failure is resolved before testing; a later evidence failure is explicit and stops affected progression.

**6. Review the generated procedure and work order.** Read the target, erasure notice, available stages, missing required work, protection-preservation line, test coverage and intended-system limitations. Confirm the physical part/carrier and QO before approving any host testing. Answer No if any work-order check remains unresolved. If an eligible exception is needed, the compact continuation review in step 8 states how the proposed procedure will change. Extra required tests must be represented before Start. A partial permitted test is useful but does not satisfy omitted requirements.

**7. Adjust only what the job needs.** Temperature safeguards default to off: temperatures are recorded, without temperature-triggered waiting or interruption. To enable them, use **settings → 10**, choosing `auto` or a Celsius limit. Cooling time applies only to an enabled guard. An active final firmware temperature warning still needs a clear final report before qualification.  Use **edit** for step selection and local parameters, **settings** for global defaults, **commands** for the exact plan, or **investigate** for bounded fresh observations. Every material change regenerates the plan. Omitting a required step leaves a final gap. An unavailable dependent step does not automatically prevent independent authorized work.

**8. Review an eligible exception only when needed.** An independent safe read already permitted by the plan needs no override. If supported diagnostic recovery leaves an eligible missing-health gap, the program offers review of `H-DIAGNOSTIC-EVIDENCE`: it can authorize the listed host workload while retaining that gap and the final HOLD. `H-INACTIVE-LAYOUT` separately covers eligible inactive, non-encrypted member metadata. For either case, read the condition, why it matters, the changed operations and consequences. Choose **Yes** once to approve and start that exact scoped procedure. **No or Enter stops**; no second risk question, typed reference/serial or later Start is required. Identity conflicts, active use, unknown ownership/current activity, unresolved required security observations, unreliable or contradictory evidence, encryption preservation, OEM prohibitions and unknown outstanding writes cannot be waived. The program records an operator attestation; it cannot certify external company authority.

**9. Deliberately start.** For an ordinary procedure, choose Yes at Start; No or Enter stops. For a scoped continuation, the Yes decision in step 8 is already the Start approval and is not repeated. In argument mode, exact identity expectations, plan approval, job confirmation and explicit destructive permission are separate inputs. A broad `--yes` never bypasses a gate. The approved digest binds target, geometry, requirements, permitted effects, settings, policy, command backends and exception records.

**10. Record initial health and run the applicable fresh short self-test.** A pre-existing firmware test is not credited to this run; wait or stop as indicated. Firmware test progress and host-work progress are different. Default extended self-tests are off unless selected or required. Completion must be tied to fresh results; starting a self-test is not completion evidence.

**11a. Ordinary HDD or SSD metadata stage.** When permitted, create the exact bounded temporary GPT/scratch layout, verify the child's parent and range, run the allowed front sample test, create ext4 with discard disabled, run the read-only filesystem check, and remove temporary recognized signatures. Never mount the scratch filesystem or repair it automatically. Required cleanup remains part of the approved operation dependency chain.

**11b. HP/HPE metadata stage.** Retain the permitted GPT/ext4 checks with discard disabled. Do not run front/tail payload samples, full zero writes or discard. This is still destructive to logical metadata and needs approval; it does not preserve ordinary files.

**11c. Restricted or encrypted layout.** Omit prohibited metadata/payload stages and retain available reads and diagnostics. Do not wipe a signature merely to make a preflight check green. Required omitted evidence remains visible in the conclusion.

**12a. HDD full coverage.** Write zeros once through the exact exposed logical range, including the aligned tail. Count successful accepted bytes separately from confirmed persistence. Use only target-specific barriers. Do not follow with a default full read. A work order or explicit full-compare setting may require the additional read/verification and its extra time.

**12b. SSD full coverage.** Run applicable verified samples and one full logical read. Use the supported direct synchronous/asynchronous path; a capability rejection may select an equivalent bounded read alternative. No full-capacity zero-write assumption, arbitrary segmentation or unbounded queue depth is introduced.

**12c. Read fallback.** If full HDD writing is unavailable or not authorized, run a permitted complete read where possible. The read tests readability; it does not prove writeability or satisfy an outstanding full-write requirement. Unknown media need not be falsely classified to receive this safe scope.

**12d. Unsupported block format.** Gather supported inquiry, native capacity, protection and health information. Do not issue guessed ordinary reads/writes, convert 520/528 or other native formats, or assert coverage from a nonexistent Linux block path. A usable large logical block depends on the host/backend, not solely on its numeric value.

**13. Observe live conditions and recover within bounds.** Target replacement, relevant active consumers, changed security/protection observations, enabled temperature limits, media errors and transport failures are evaluated at the relevant boundaries. Recovery uses known alternatives and finite read-only investigation. A completed retry cannot erase genuine failure evidence. Unknown partial writes/deallocation, unquiesced workers and ambiguous firmware activity prohibit unsafe continuation.

**14. Use pauses and interruption controls when needed.** With optional pauses after stages enabled, press Enter after a completed stage to resume the already approved plan; do not type Yes again. The program rechecks current execution requirements before proceeding. Use Ctrl+C during active work for status. Read whether the host worker paused, the operation is waiting for a boundary, or firmware may still be running. Resume, skip or cancel as appropriate. Skipping waits for safe worker termination and leaves required evidence incomplete. A kernel task stuck in uninterruptible I/O cannot be promised an immediate userspace cancellation; the program retains ownership instead of starting conflicting work.

**15. Run only explicitly selected optional finish operations.** Discard is off by default, is not sanitization, and is never an HPE workaround. It requires exact supported bounds and existing approval. Local SCSI detach needs explicit hotplug/slot confirmation, successful applicable qualification, target-specific flush/stop and the verified endpoint. No automatic SSH or specialist-machine command is issued.

**16. Collect final native results, compare health and assess coverage.** Retain the before/after fields, native self-test result, exact unique bytes, accepted/persisted/compared distinctions, classified kernel events and unresolved findings. Historical counters are not silently zeroed or inferred to be new. A resolved optional issue remains in the record without automatically preventing a technically complete result.

**17. Follow the final disposition.** PASS is the required technical procedure result; company compatibility/release remains a separate decision. HOLD identifies the missing evidence or connection issue. FAIL DRIVE requires relevant confirmed device evidence. TRANSFER provides the supported next route. Save the terminal buffer when not logging. Do not interpret a completed zero write, signature cleanup or discard as proof of data sanitization or future reliability.

## Protocol-specific differences

| Aspect | ATA / SATA / PATA | SAS / SCSI / FC path | NVMe |
|---|---|---|---|
| Identity and health | smartctl through the verified route; ATA IDENTIFY/security observations where exposed | smartctl SCSI pages, inquiry/VPD, native READ CAPACITY and sense when applicable | smartctl plus NVMe Identify/controller and namespace evidence; self-test capability must match the audited controller |
| Required authority | Physical target and aliases; bridges must preserve trustworthy identity and commands | Physical and management endpoints; fabric/shared-path ownership cannot be inferred from `/dev/sdX` | Namespace target plus relevant shared controller scope; other namespace activity is not blanket permission |
| Persistence | Validated target-specific ATA barrier where available | Mapped `sg_sync` / validated SCSI barrier | Validated namespace/controller flush route |
| Full logical I/O | Measured usable block endpoint and exact aligned range | Same ordinary-block contract when available; native unusual-format payload reader is not enabled in 0.8 | Supported measured logical-block size and backend; queue choice is bounded |
| Device internal test | Fresh applicable ATA result, no credit from old entries | Fresh applicable SCSI result; background activity and REQUEST SENSE need careful interpretation | Capability-checked NVMe self-test with namespace/controller scope preserved |

See `COMMAND_PRESERVATION_AUDIT.md` for the actual command grammar and sources, and `DIAGNOSTICS_AND_LIMITS.md` for evidence interpretation. These differences do not create separate user-facing procedures.
