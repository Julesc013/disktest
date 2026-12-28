# Fault investigation and test catalogue

20 December 2026 AEDT · W14-02 to W14-08 · [Engine](ENGINE.md) · [Bench](BENCH.md) · [Assessment](ADJUDICATION.md) · [Acceptance](ACCEPTANCE.md)

These are adversarial fixtures and review obligations, not diagnoses of the workshop hardware. A scripted actor can model an unsafe event without inducing it on a physical controller. No raw workshop order or identifier belongs in the public fixture. Each row needs a normal twin and a second disturbance at the first event where the two traces should differ. An observed delay is not itself an attribution.

The [RC14 field and recovery table](../../WORK_0.9.0.md#28-december-2026-aedt--healthy-drive-recovery-and-release-rehearsal) links the concrete application cases. For F40, [replay guest evidence from the reviewed checkout](https://github.com/Julesc013/disktest/blob/7c550a64d65786640e07ffd3efa7111d16fa5d95/tools/guest/test_receipt.py), [reject stale terminal and source bindings](../../../tools/test_qualification.py), and verify the seven supplied files on dev before any publication decision. Verify actual downloads separately after publication.

## How to cover combinations without endless repetition

Keep a finite inventory of eligible methods and effects. Cross each of the fourteen inherited responsibilities with the five interruption boundaries below, record inapplicability explicitly and add the indicated fault dimensions. Maintain hand-authored expected decisions separate from observed candidate output. Reduce a failure by removing events until the first divergent choice is identified. Save the minimized case and the nearest passing and refusal controls.

| Boundary | What must hold when an event intervenes |
| --- | --- |
| After preview and before intent | A changed target, ownership, profile, capability or cost invalidates the affected action. No launch. |
| After durable intent and before confirmed launch | Absence of acknowledgement is insufficient evidence of no effect. Attribute or preserve uncertainty. |
| In flight, including an operator request | Progress is advisory. Keep the worker's identity and all possible effects. No conflicting command. |
| After native completion and before durable settlement | Reconcile actual medium, barrier, ownership and log evidence separately. Never fabricate a receipt. |
| After credit and before review or exit | A late defect, stale final report or changed bytes invalidates the affected evidence and decision. No stale PASS. |

Test single failures first. Enumerate both orders of each applicable pair at a material transition. Exhaustively cross identity or use change × worker state × effect certainty, and health field validity × target attribution × report order. Include a single lost worker with simultaneous log failure and Ctrl+C, a controller disturbance plus stale alias plus same name replacement, and a verified repair plus later relapse plus exhausted budget. Vary independent schedules using a deterministic seed and event permutations. Record the actual explored states, unreached branches, maximum event count and untested combinations. An unbounded real deployment has no finite exhaustive proof.

**Metamorphic checks.** Adding redundant telemetry, resizing, changing display and optional recording, permuting independent drive events or inserting a harmless wait must preserve the final facts and authorised dispatch set. Removing a required witness, changing one target identity, dropping a barrier, making an optional function mandatory or invalidating a checksum must affect the relevant decision. Repeat a completion, reverse two adjacent receipts and change an extent by one block. Require the checker itself to reject each corrupt trace.

## Identity, environment and eligibility

| ID | Disturbance to inject | Required response and control |
| --- | --- | --- |
| F01 | Device renumbering, reused node, stale by-id entry or delayed sysfs | Invalidate stale picker indexes. Compare opened handle, instance and independently scoped identifiers. Same path with changed contents receives no authority. |
| F02 | Duplicate or blank serial, SAT truncation, HBA identity substitution | Seek independent native identifiers. Distinguish a verified alias from ambiguous drives. Never resolve by model and size alone. |
| F03 | Multipath, partition alias, RAID export, virtual or mapped volume | Resolve every parent and participant. Refuse unsupported full-member claims. An alias cannot obtain a second writer. |
| F04 | Mount, swap, automount, active holder, hidden mount namespace or root/log backing | Recheck current use at dispatch, including explicit paths. No auto-unmount. An unmounted historical partition table alone does not prove current use. |
| F05 | 512e alignment, 4Kn, nonstandard sector, mismatched capacity, PI, kernel 512-byte units | Require unit-tagged arithmetic with checked conversion and end bounds. Reject an unsupported route or widened repair touching a forbidden neighbour. |
| F06 | Zoned sequential-write constraint, unusual write pointer, translated or hidden capacity | Do not attempt a random repair, reset a zone or change reported capacity. Admit only demonstrated capabilities. Distinguish host-managed constraints from ordinary slow media. |
| F07 | Controller-scoped NVMe log on a namespace, namespace reallocation or path failover | Record controller and namespace separately. Invalidate identity and scope assumptions. An aggregate symptom alone cannot select a failing namespace. |
| F08 | Reservation, read-only export, locked/encrypted medium, OEM private area or ambiguous order brand | Read permitted inventory only. Require supported ownership and intended-system route. No guessed wipe, security change or ownership removal. |

## Health, protocol and transfer

| ID | Disturbance to inject | Required response and control |
| --- | --- | --- |
| F09 | Missing command, changed option or utility, stale capability cache | Negotiate a scoped alternative. Invalidate negative cache only when the relevant version, path or capability changes. |
| F10 | Mixed smartctl exit bits with valid and missing fields | Decode command status separately. Preserve supported adverse fields and missing reasons. Never map the process code wholesale to a grade. |
| F11 | Truncated data, hostile length, duplicate JSON keys, locale, numeric string, invalid unit, boolean integer | Bound input and validate each typed field. A partial response can still contain material information. Retry via another representation. |
| F12 | SCSI non-medium delta plus inconclusive progress, zero progress with SKSV, stale self-test entry | Request applicable independent activity evidence. Compare active, idle and unknown twins. A non-medium count cannot supply a location or a cause. |
| F13 | Firmware operation active before Start, start command times out, abort, stale completion, foreign actor | Correlate start, activity, identity and result. Reissue only after absence and authority are established. Never stop an unrelated firmware task. |
| F14 | Logs reset, counters wrap, same-hour update, delayed drive statistics or subtracted mismatched sources | Compare like with like. Preserve raw observations. Use declared counter widths and reset evidence. Never impute zero. |
| F15 | Apparent zero life, ambiguous direction, spare below threshold or contradictory vendor reports | Use the approved family decoder. Distinguish wear policy from media failure. Keep optional evidence-destroying operations suppressed during disputes. |
| F16 | Elevated temperature, absent or implausible sensor, device throttling | Report source and uncertainty. No temperature-only rejection. Respect independent native protection and measure actual progress through throttling. |
| F17 | Short I/O, interrupted system call, progress before error or direct-I/O partial mutation | Credit only exact settled prefix. Preserve potential change intervals and retry only after reconciliation. An exit code or cumulative bytes alone is insufficient. |
| F18 | Persistent first hole beside recoverable gaps, adjacent errors or variable-width failures | Keep an ordered retry unit per disputed scope. Continue unaffected ranges. Split challenges with narrower results and preserve unresolved original proof. |
| F19 | Overlap, out-of-order completion, duplicate receipt, missing final block or address above 32 bits | Use range union per claim and pass. Reject out-of-bounds results. Count progress independently. Compare with a small set oracle. |
| F20 | Silent lost write, block swap, stale generation, constant-data collision or cache hit | Compare the right logical address and generation independently. Verify cannot be satisfied by read success. A zero-only order carries no whole-content verification claim. |
| F21 | Successful write followed by failed sync, late error, volatile bridge or controller cache | Withhold persistence credit. Reconcile affected intervals. Report the actual barrier, not speculative power-loss survival. |
| F22 | Single remap, neighbouring damage, delayed relapse or error growth on another range | Preserve attributable incidents. Use bounded challenges, stability exposure and independent controls. A clean last report alone never exonerates. |
| F23 | Discard unsupported, partially applied or in conflict with a content requirement | Never infer zeroes. Withhold duplicate discard. Preserve required pre-discard proof and recheck end state. |
| F24 | Large fragmentation, sparse allocation, end-of-device tail and repair budget exhaustion | Bound hot ranges. Spill exact exceptions or widen only uncertainty. Keep observation alive. Do not refill write allowance on retry. |

## Layout, contention, evidence and operator controls

| ID | Disturbance to inject | Required response and control |
| --- | --- | --- |
| F25 | Partial GPT, inconsistent backup, orphaned child or stale signature | Distinguish on-medium structures, pending persistence and kernel child identity. Repair only the authorised outstanding component after settling the writer. |
| F26 | Filesystem creation times out after success, check command missing or stale child reuse | Inspect actual mapping and format. Retry only the missing validation. Preserve a separately ordered filesystem requirement. |
| F27 | Signature removal triggers reread, helper hangs, kernel already correct | Compare both views before additional notification. Wait only for the affected dependency. Never blindly repeat label changes. |
| F28 | Lost or reordered device events, queue churn, late userspace observer | Use direct bounded resampling, per-target generation and relevant event filters. Compare device-management lag with actual kernel divergence. |
| F29 | Controller-wide stalls, reset storms, correlated transport errors or unrelated I/O pressure | Measure onset per path, task and controller. Preserve the cause as unresolved until discriminated. Unrelated targets continue. |
| F30 | Lock held during the event it prevents, dead owner, stale PID or duplicated file descriptor | Separate the lifetime target lease from a short notification lock. Verify process and file lifetime. Release the short lock before waiting on observers. No deleting an active lock file. |
| F31 | Worker leader exits, descendants survive, uninterruptible I/O or lingering firmware | Drain and reap where possible. Preserve remaining ownership. No unsafe duplicate actor after a signal or application restart. |
| F32 | Full pipe, continuous noisy output, lagging reader or closed terminal | Drain bounded chunks fairly. Coalesce display-only updates. Optional output loss cannot cancel or determine the result. |
| F33 | Wall-clock jump, suspend, daylight changes, timer coalescing or a missed wakeup | Recheck freshness against an explicit monotonic domain. Invalidate stale prompts. Sleep is not evidence of clean I/O. |
| F34 | Disk or inode exhaustion, quota, log backend moved onto target, slow sync or storage lost | Protect intent and last settlement. Stop new effects if mandatory evidence cannot be retained. Continue eligible observation, recover space safely and never spill onto the target. |
| F35 | Crash before launch, during effect, before receipt, on rename or after a partial record | Reconstruct provable history only. Reject missing middle or altered content. A complete suffix deletion needs an independent tail witness. New invocations have no inherited authority. |
| F36 | Duplicate buffered Enter, Ctrl+C at each boundary, operator changes Finish selection or reopens a grade | One active control revision. No effect from stale keys. Confirm actual actor state and invalidate stale closing evidence after reopening. |
| F37 | Unsupported characters, narrow terminal, resize, redirected output or collision in the operator filename | Preserve safe file identity, original order and session ID. Check all 25 mode pairs. No truncated names retarget selection or overwrite a prior file. |
| F38 | Conflicting session preferences, unexpected PATH winner, half upgrade or legacy process | Preserve current choices, identify actual executable, test coexistence exclusion and rollback. Never import a historical approval or rely on a historical result. |
| F39 | Passing last report with prior adverse signal, exhausted method set or late proof | Keep original incident, run the independent available work and reassess on changed evidence. No late STOP, implicit automatic quit or unsupported grade. |
| F40 | Interrupted publication, stale branch, changed bytes, missing check, falsified or incomplete receipt | Reconcile refs and actual payloads. Require fresh verification of changed inputs. Preserve old releases. No deletion, replacement or manual promotion of a failed candidate. |

## Evidence for the design

Sources checked 20 December 2026 AEDT. These describe semantics, fault mechanisms and useful controls. No source establishes that a particular workshop device had a given fault.

- F01–F04 and F07. [Kernel disk sequence](https://www.freedesktop.org/software/systemd/man/255/sd_device_get_diskseq.html), [Linux NVMe multipath](https://docs.kernel.org/admin-guide/nvme-multipath.html), [mountinfo](https://man7.org/linux/man-pages/man5/proc_pid_mountinfo.5.html) and [lsblk](https://man7.org/linux/man-pages/man8/lsblk.8.html). Distinguish medium instance, namespace, path and mount visibility. Request explicit columns and do not infer complete visibility from one list.
- F05–F06. [Kernel block integrity](https://docs.kernel.org/block/data-integrity.html) and [sequential write zones](https://docs.kernel.org/filesystems/zonefs.html). Validate the actual data path and legal order of effects. A sector length alone cannot establish these.
- F08–F16. [SCSI non-medium page 06h](https://www.seagate.com/files/staticfiles/support/docs/manual/Interface%20manuals/100293068j.pdf#page=346), [T10 ASC/ASCQ list](https://www.t10.org/lists/asc-num.htm), [smartctl](https://manpages.debian.org/trixie/smartmontools/smartctl.8.en.html) and [wear evidence](ADJUDICATION.md). A page can count events without identifying their cause.
- F17–F24. [Linux write semantics](https://man7.org/linux/man-pages/man2/write.2.html), [fsync](https://man7.org/linux/man-pages/man2/fsync.2.html), [fio verification](https://fio.readthedocs.io/en/latest/fio_doc.html), [ddrescue mapfiles](https://manpages.debian.org/trixie/gddrescue/ddrescue.1.en.html), [blkdiscard](https://man7.org/linux/man-pages/man8/blkdiscard.8.html) and [NIST SP 800-88 rev. 2](https://csrc.nist.gov/pubs/sp/800/88/r2/final). Use offset-aware comparisons and partial-progress maps without claiming erasure or physical persistence beyond the evidence.
- F20–F22. [dm-dust](https://www.kernel.org/doc/html/latest/admin-guide/device-mapper/dm-dust.html) describes a remap-like response, while [dm-flakey](https://docs.kernel.org/admin-guide/device-mapper/dm-flakey.html) describes silent drops and corruptions. Use the semantics to design fakes now. Optional later kernel experiments require an isolated authorised disposable environment. No physical fault induction.
- F25–F30. [wipefs reread](https://man7.org/linux/man-pages/man8/wipefs.8.html), [udevadm](https://man7.org/linux/man-pages/man8/udevadm.8.html), [systemd locking](https://systemd.io/BLOCK_DEVICE_LOCKING/), [block statistics](https://docs.kernel.org/block/stat.html), [pressure stall information](https://docs.kernel.org/accounting/psi.html) and [cgroup I/O controls](https://docs.kernel.org/admin-guide/cgroup-v2.html). Use measured pressure as contextual evidence. Do not change global host tuning to hide an application wait.
- F31–F35. [pidfd_open](https://man7.org/linux/man-pages/man2/pidfd_open.2.html), [pipe semantics](https://man7.org/linux/man-pages/man7/pipe.7.html), [Python selectors](https://docs.python.org/3/library/selectors.html), [clocks](https://man7.org/linux/man-pages/man2/clock_gettime.2.html) and [SQLite synchronous](https://www.sqlite.org/pragma.html#pragma_synchronous). A process handle is useful for that process. It does not prove all dependent actors are done. Record the exact durability contract of the selected backend.
- F36–F40. [Workshop interaction](WORKSHOP.md), [archived field divergences](../rc13/FIELD-REVIEW.md), [reproduction](../rc13/receipts/archive-f57a36cc/reproduction.txt) and [current acceptance cases](ACCEPTANCE.md). Check results against actual dispatched work and independent observations, not text alone.
