# DiskTest 0.9 RC14 restart review · 20 December 2026 AEDT

**Continue the restart. Replace the way the session accepts evidence and decides that work is complete before adding a real executor.** The most valuable result of the reset is that we can reproduce incorrect decisions in under a second with a fake drive. A second clean slate would lose working controls without fixing the reason these failures escaped. Nothing in this review qualifies a disk or authorises use of RC13.

[Implementation order](../../../TODO.md) · [Recovery commands](HANDOFF.md) · [Work log](../../WORK_0.9.0.md) · [Observation driver](cases/replay_review_20261220.py)

## What survived the interruption

| Frozen input | Measured scope | Result |
| --- | --- | --- |
| [Previous handoff](https://github.com/Julesc013/disktest/commit/f73f593e228a15f2354bec571768817b4ad77a30) | Starting point for the interrupted development pass | Earlier 77-method baseline. The old red formatter run belongs to this input. |
| [Reviewed dev](https://github.com/Julesc013/disktest/commit/f82e9306f871af2003f7770c8e6c7ff2aaf1a8f1) | 32 commits ahead, 43 changed files, +3,720 / −139 | 178/178 locally on each interpreter. [Verify](https://github.com/Julesc013/disktest/actions/runs/50506802457) succeeded with 23 jobs including nine Python and twelve Linux userspace jobs. [Preflight](https://github.com/Julesc013/disktest/actions/runs/50506802396) succeeded. These jobs still package the legacy product. |
| [Last locally green work input](https://github.com/Julesc013/disktest/commit/b94778a8d56f33120848b46a57093f68f0c19d46) | First eleven commits after reviewed dev | 194/194 locally on each interpreter. Includes in-session sink replacement, constrained SCSI READ address decoding, journal comparison, more control replays and expiring revised previews. |
| [Work tip](https://github.com/Julesc013/disktest/commit/442936fedc975f32ce10de9ce20d491cf387cff7) on `work/rc14/continue-evidence` | Twelve commits ahead of reviewed dev, 12 files, +951 / −11, zero behind at inspection | 196 methods on each interpreter. Two erroring methods generate six errors including five subtests. The only change since the previous row is [the scheduling test](https://github.com/Julesc013/disktest/blob/442936fedc975f32ce10de9ce20d491cf387cff7/rc14/checks/test_observation_schedule.py). `Session` has no `observation_slot` argument. No hosted push runs were returned for this tip. |

These are historical inputs before this planning series. Look up current refs before editing. The interrupted notes about active-failure events and a RemapReview ledger do not establish implemented code. Neither implementation is present on the inspected tips. The separate `assess_remap` function exists. The only changes under the old product source and tests since the previous handoff were the narrow formatter and its test. There is no greenfield launcher, production device path, RC14 release or physical qualification here.

## Postmortem

The team repeatedly committed an adverse example and a working path. That made recovery possible. The first mistake was stopping several tests at the first reassuring transition. One returned-drive test ends when another zero becomes selectable. Following it to review exposes a missing sample the session can no longer fund. Another checks that a failed store can be rebuilt through the same receipt. A different test resolves an uncertain effect in memory. The two mechanisms disagree when used together.

The same pattern appears in grading. Work selection consults current counters and pending actions. Closure consults string keys left by prior successes. The storage layer makes a third determination about unsettled effects. One owner class does not ensure a single answer when each path updates its own version. Between the handoff and dev, `session.py` grew from 462 to 858 lines. The work tip has 920 lines, 44 methods on Session and 45 fields assigned on `self` by its constructor. Size alone would be a weak reason to rewrite. The following contradictions are a stronger reason.

## Evidence that changes the build order

These cases ran against both reviewed heads. Each comparison uses fictional inputs. An incorrect model grade demonstrates a software defect or a missing contract. It says nothing about a particular physical disk. The method names in backticks refer to the [reviewed model](https://github.com/Julesc013/disktest/tree/f82e9306f871af2003f7770c8e6c7ff2aaf1a8f1/rc14).

### R1 · A19, A20, A22, A24 · Final health can precede the last successful comparison

An ordinary Verify obtains a comparison on ticket 7 and final health on ticket 9. Change just the first comparison to a settled busy result. While the comparison is backed off, the session checks layout and collects health on ticket 9. Ticket 10 then compares successfully. The next action is review with PASS. A paired sensor changes its media counter immediately after the successful comparison. The direct route observes it and the current synthetic rule returns FAIL. The delayed route never asks and returns PASS. This demonstrates an omitted observation regardless of how a future assessor classifies that counter.

In the [session](https://github.com/Julesc013/disktest/blob/f82e9306f871af2003f7770c8e6c7ff2aaf1a8f1/rc14/session.py) the ordered readback branch can enter `_closing(pending=True)`. The proof named `post` survives later readback. Across Verify and explicitly compared Write, four capacities of 1, 2, 8 and 32 blocks and two logical lengths of 512 and 4096, **48/48** cases with 1, 2 or 4 busy replies passed with an earlier post. **0/16** direct cases did. These are enumerated examples, not field frequencies.

**Required correction.** Permit interim observation. Require a fresh attributable acquisition started after the last material operation settled and after final layout confirmation. Track dependencies across barriers, retries, firmware completion, repair, reopening and return. A late delivery of an earlier sample remains earlier. Test extra work arriving during the post itself.

### R2 · A03, A04, A14, A16, A28 · A resolved effect has two histories

The control writes a sample and zero. Its synced journal contains two complete settlements. In the twin, the same zero really runs in the toy worker, its report is uncertain, then a separate witness confirms the complete effect. After persistence and closure the session reports PASS. Replaying the witnessed prefix still ends in `zero / unknown`. In a second twin the worker never ran and a positive absence witness clears the session. The next recorded intent raises `An earlier effect is open or unresolved` and the session waits.

[Session.resolve_effect](https://github.com/Julesc013/disktest/blob/f82e9306f871af2003f7770c8e6c7ff2aaf1a8f1/rc14/session.py#L539) changes memory. [The journal history](https://github.com/Julesc013/disktest/blob/f82e9306f871af2003f7770c8e6c7ff2aaf1a8f1/rc14/evidence.py#L86) has no transition out of an unknown settlement. Reproducing that exact prefix in a new file cannot resolve the contradiction. No evidence suggests an actual duplicate disk write in this experiment.

**Required correction.** Append a typed resolution against the original intent and uncertainty. Sync it before credit or renewed dispatch. Validate the next event against the same rules during replay and live reduction. Include loss of custody, exact partial prefix, proven untouched suffix, later contradiction, duplicate resolution, sync failure and replacement-store recovery. A new process may reconstruct an investigation. It inherits no operational authority.

### R3 · A21, A23, A29 · Too many retries and too little progress

In one offline run the worker returns an unknown zero result. A separate witness establishes that nothing ran. Repeat with the same conditions. `resolve_effect` allows another dispatch immediately. The driver stopped after **128 attempts at virtual second zero** with another zero eligible. This measures requests, with zero writes actually performed. Ordinary `busy` backoff does not cover this path. Missing evidence alone must never permit such a retry.

A separate path exercised 845 scheduled observations before 14 virtual hours, once per minute after the initial ramp, with one full read and one sample. Twelve identical schedules imply 10,140 observations at 845 coincident times. This is arithmetic on one trace. The new 12-session test currently errors before measuring the proposed phase change. Distinguish reducing shared bursts from reducing how much work each target receives.

**Required correction.** Preserve retry history across absence resolution, route changes and storage recovery of the same objective. Give each wait a cause, next evidence source and bounded wake. Stagger routine checks. New facts, active workers, urgent safety events and operator control have different timing requirements.

### R4 · A04, A11, A13, A21, A24 · An allowed next action can lead nowhere

| Change one condition | Observed result | Rule for the replacement |
| --- | --- | --- |
| Lose custody after the HDD sample. Prove the old zero absent, identify the original attachment anew and explicitly reapprove. | The old sample credit is gone and its one-block budget is spent. A new zero and flush run. The next seven decisions are waits. Sample, layout and post stay open. | Preserve charges. Before approval, compute whether every remaining mandatory effect can be afforded. Offer a separately reviewed change or safe handback. Continue independent closing observations. |
| Start HDD Read with a known label versus unknown layout later found labelled. | Known label is refused. Unknown is admitted, performs Read and a sample, then keeps verifying a label it has no method to remove. | Require a current received-layout observation before admitting a blank-dependent plan, or explicitly approve a compatible conditional path. A long Read alone implies no permission to alter layout. |
| Complete SSD Read plus the ordered extended test. Reopen with Verify and the same additional requirement. | Replanning clears the firmware proof. The lifetime attempt count prevents another test. After Verify and final checks the only missing claim is the extended test. Seven more waits make no progress. | Distinguish cumulative cost from evidence validity and per-revision eligibility. Carry proof only when explicitly equivalent. Otherwise request a reviewed new test, an authorised substitute or a precise blocker. Never start a second active self-test. |

The seven waits are bounded observations. The cause is visible in `_lose`, `approve_reopen`, `_work` and `_missing`. In these fixtures no internal transition replenishes an allowance, removes the label or clears an earlier attempt. A successful reapproval or executable next action is an inadequate test endpoint.

### R5 · A07, A09, A16–A19 · Admission and grade still rely on fixture shortcuts

- The standard trial transfers all three excluded order brands and admits the generic Dell control. A syntactically accepted empty `transfer` array admits EMC, SUN and 3PAR as well. This is a latent configuration hazard in an offline model. Enforce D05 and D11 as a floor independent of editable aliases. Preserve positive product restrictions and a separately verified future specialist path.
- A zero fault on [7,8) of 32 blocks is repaired in coverage order [0,32), [8,32), [7,8). The session reaches PASS at virtual second zero with no stability action. The first interval is the request, with only its prefix credited. A gap alone establishes neither a media fault nor its resolution. Require attribution or an explicit incident disposition before closure. A known benign no-submission case should avoid unnecessary repair.
- Conversely a generic media counter increase is a sticky synthetic rejection in `_health`. The [isolated assessor](https://github.com/Julesc013/disktest/blob/f82e9306f871af2003f7770c8e6c7ff2aaf1a8f1/rc14/assessment.py) accepts the complete single-remap trial and rejects recurrent medium failure and later growth. Inserting a post-reference pending count of one that subsequently disappears also returns recovered. Treat this change as an incident requiring explanation and renewed exposure where justified. An unexplained interval cannot be erased by the last reading. Do not turn it into automatic physical failure either.
- The [intake](https://github.com/Julesc013/disktest/blob/f82e9306f871af2003f7770c8e6c7ff2aaf1a8f1/rc14/intake.py) creates an unrecorded model session. The journal is opt-in. The fixture uses tiny, invented limits. Keep that seam for tests. A production effect needs binding and durable authority even with operator logging disabled.

### R6 · A22, A24, A28 · The control suite counts methods and permits known differences

The [driver](cases/replay_review_20261220.py) used the original stimuli and compared literal returned triples with the separate [68-row reference](cases/check_controls.py). The integrated tip drives 35 rows in five complete scenarios. The newer work drives 64 rows, eleven complete scenarios and only the initial row of `established-fail`. All 64 recorded effect labels match. **61/64** triples match literally. Four rows remain undriven. The separate checker rejecting 204 deliberate alterations validates the examples only.

| Stimulus | Expected | Observed | Required observation |
| --- | --- | --- | --- |
| Unsettled end, insufficient evidence | review-no-grade | still-reconciling-no-grade | Allow inspection while reconciliation continues. No safe exit claim until custody is settled. |
| Interrupted barrier | review-uncertain-persistence | reconcile-barrier | Display uncertainty while preserving the actual barrier obligation. |
| Original returns while actor is active | draining-1 | reconcile-with-actor-unsettled | Observe the original actor independently. No new authority from reappearance. |
| Attributed nonrecoverable fault while writing | show-fail, then the remaining external sequence | Only the launch prefix is matched | Accept a scoped observation during the active ticket. Keep ownership, credit and post separate from evidence of rejection. |

The test actors label responses themselves and omit identity, baseline, layout and post from the effect string. A matching label cannot prove that an actual terminal rendered the state, that a child stopped or that an observation was fresh. Compare a complete, independently captured action stream as well. Preserve the old responses as witnesses when adopting a more precise multi-part view.

### R7 · A28–A29 · Capacity and resource evidence have different limits

A private regular-file experiment described a **fictional** 14,000,000,000,000-byte zero with one intent and one complete settlement per 1 GiB dispatch. The current 1 MiB prototype held **1,562 of 13,039** pairs before reservation refused the next intent, leaving 1,047,464 bytes in the file. No target data was allocated. The exact result depends on record shape and chunking. The refusal protects the next dispatch. Plan segmentation, advance reservation, compaction and replay before choosing any production capacity. Rebuilding the same full prefix under the same cap will not buy space.

The independent file harness released 7, 11 and 15 siblings before the delayed worker at widths 8, 12 and 16 respectively, in both orders. Across all eight runs including width one it rechecked 77,594,624 bytes and rejected 222 injected corruptions. These workers are separate from the actual selector. The work-branch journal comparator ran 32 batches on tmpfs with Python 3.12.16. At width 12 the four-repeat medians were 155,532 final bytes and 155,532 logical written bytes for append versus 245,760 and 10,000,272 for SQLite. Median elapsed times were 26.66 and 26.17 ms respectively. Both recorded zero backing write bytes here. There is no measured disk throughput advantage or equivalent crash guarantee in this comparison.

## Additional paired checks

On 20 December 2026 AEDT these three probes agreed on [the integrated model](https://github.com/Julesc013/disktest/commit/54b2e41d5e6b5c7127e0eee4d7c4eed8352310c9) and [the unfinished model](https://github.com/Julesc013/disktest/commit/442936fedc975f32ce10de9ce20d491cf387cff7) under CPython 3.12.16 and 3.13.5. They extend R2, R4 and R7. Only fictional targets and a temporary regular file were used. Treat these as historical observations. Put the paired regression tests on the implementation branch before changing the behaviour.

### R2 · A02, A14, A15, A28 · A proved absence disables an alternate route

Give the SSD scratch and discard order from `test_scratch_closure` one `unavailable-no-effect` label reply. With recording disabled the alternate label runs and the model passes. With `new_journal` and a fresh session ID attached as in `test_recorded_dispatch`, the synced settlement says `unknown`. The live selector offers the alternate label, but recording its intent raises `An earlier effect is open or unresolved` before a second launch. Only one label reached the fake executor. With a genuinely unknown first result the controller correctly requests reconciliation. A normally completed first label with recording enabled reaches review.

Require one interpretation of the provider receipt before either storage or Session takes action. Proved non-submission may retire that route and admit an eligible alternative after durable settlement. An ambiguous result protects the original scope. Never manufacture absence from an error string. Test both paths across sink replacement and a lost sync acknowledgement. Assert effects, grades and replay at the last witnessed prefix.

### R4 · A09, A16, A21 · Local affordability hides an aggregate shortfall

Use the unmodified SSD fixture with four sample blocks available. Inject one-block read faults starting at block 4 in ascending order, then allow the suffix and individual retries to succeed. Stop after baseline and `2n + 1` reads for `n` faults. For two, three and four faults the pending sample writes cost three, four and five blocks including the ordinary sample. `Surface.budget_short()` returned false in all three cases. The first two cases reached PASS. At four faults the model spent four blocks, then still lacked a functional sample, end layout and final health after 35 more steps. No over-budget write was observed. The predicate tests whether any single item is too large. It cannot answer whether the entire plan is feasible.

Keep individual dispatch limits. Recompute remaining feasibility when the first extra obligation appears. Distinguish an unaffordable mandatory set from a forbidden individual action. Explain the deficit before consuming the last allowance, preserve spent cost, allow independent safe observations and require explicit authority for any increase. Include exact-fit, one-short, overlapping, repeated and reserved-but-unsettled cases.

### R7 · A16, A21, A23, A29 · One decision repeatedly scans blocked samples

With `n` two-block disputes and no remaining write allowance, the next action is `wear`. `Session._work` asks `Surface.sample_work(only=span)` about each dispute. Each request scans the entire sample map in four stages. A further four scans select follow-up work. The measured number of sample entries visited in one `choose(0)` was `4n² + 4n` for this fixture. This counts dictionary entries yielded by `items()`, independent of host speed. It excludes fixture setup, other operations and elapsed device time.

| Blocked spans | 1 | 8 | 16 | 32 | 64 | 128 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Sample entries visited | 8 | 288 | 1,088 | 4,224 | 16,640 | 66,048 |

Reproduce from either frozen checkout with `python3 -IB -` and the following standard input. The counting map preserves iteration order and no probe changes the selected action. Repeat with a single affordable challenge at the end of the rotation when testing the replacement.

```python
import json
import sys
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path.cwd()))
from rc14.checks.bench import Bench, Report, RULES, SSD

class Count(dict):
    visits = 0
    def items(self):
        for entry in super().items():
            self.visits += 1
            yield entry

for n in (1, 8, 16, 32, 64, 128):
    b = Bench(replace(SSD, blocks=2*n + 2))
    rules = json.loads(RULES)
    rules["profiles"]["ssd"]["write_limit_blocks"] = 1
    b.admit(policy=json.dumps(rules))
    holes = [Report(b.target, "fault", hole=(1+2*i, 3+2*i)) for i in range(n)]
    b.inject("read", *holes, "ok", *holes)
    b.expect("baseline " + "read " * (2*n + 1) + "write flush compare")
    surface = b.session.surface
    before = b.session.choose(0)
    surface.samples = Count(surface.samples)
    assert b.session.choose(0) == before
    print(n, before.method, surface.samples.visits)
```

The [implementation contract](ENGINE.md#cost-of-one-decision) specifies the scaling and equivalence checks. The historical measurements describe a design fault. A lower visit count alone cannot demonstrate correct service of a late eligible range.

## Reproduce without a drive

Use a trusted checkout containing this review and its history. Fetch both refs, verify the frozen commits exist and use fresh, detached worktrees. Never reset an existing checkout. Run the driver from each worktree root using the absolute script path from this review. These Linux checks use synthetic targets, ordinary temporary files and no device arguments. Run unprivileged. The work-tip suite is expected to return nonzero.

```sh
git fetch origin dev work/rc14/continue-evidence
audit="$PWD/docs/0.9.0/rc14/cases/replay_review_20261220.py"
scratch=$(mktemp -d)
git worktree add --detach "$scratch/integrated" f82e9306f871af2003f7770c8e6c7ff2aaf1a8f1
git worktree add --detach "$scratch/parent" b94778a8d56f33120848b46a57093f68f0c19d46
git worktree add --detach "$scratch/work" 442936fedc975f32ce10de9ce20d491cf387cff7
(cd "$scratch/integrated" && python3 -IB "$audit")
(cd "$scratch/work" && python3 -IB "$audit")
(cd "$scratch/integrated" && python3 -IB -m unittest discover -s rc14/checks -t . -v)
(cd "$scratch/parent" && python3 -IB -m unittest discover -s rc14/checks -t . -v)
(cd "$scratch/work" && python3 -IB -m unittest discover -s rc14/checks -t . -v)
```

Run `python3 -IB docs/0.9.0/rc14/cases/check_ranges.py` and the corresponding `check_journeys.py`, `check_controls.py` and `check_workers.py` in the integrated tree. Use `python3 -IB docs/0.9.0/rc14/cases/compare_journals.py` in the work tree. These yielded 20 range examples including six refusals, 12 designed journeys with 137 altered responses detected, 12 control traces, the file observations above and the journal comparison. Repeat the suite and review driver with the other interpreter. The driver observes outcomes. Convert defects to failing requirements on a work branch. Never make reproducing an old defect the new success condition.

| Suite input | CPython | Wall seconds | CPU seconds | Peak RSS KiB | Captured bytes |
| --- | --- | ---: | ---: | ---: | ---: |
| Integrated | 3.12.16 | 1.2240 | 1.2222 | 24,664 | 28,522 |
| Integrated | 3.13.5 | 1.3322 | 1.3314 | 24,116 | 28,522 |
| Work parent | 3.12.16 | 1.0772 | 1.0761 | 24,816 | 31,321 |
| Work parent | 3.13.5 | 1.0590 | 1.0586 | 24,392 | 31,321 |
| Work tip | 3.12.16 | 1.2828 | 1.2805 | 24,812 | 36,565 |
| Work tip | 3.13.5 | 1.4277 | 1.4245 | 24,520 | 36,800 |

One run each including startup, measured with monotonic time and Linux wait4. Captured output was redirected to private files. Host load and path lengths vary. These figures do not rank implementations. For the driver alone, integrated runs took 0.2354 and 0.2608 s with 18,432 and 19,292 KiB peak RSS, work runs 0.3452 and 0.2996 s with 24,480 and 22,384 KiB. Exact JSON stdout matched between interpreters for each input.

| SHA-256 | Object |
| --- | --- |
| `8acd1bfc9619f80764af5efde74e91d84232c5161577d897ea2bfe7febb5a02b` | Historical observation driver |
| `a48dc6a010f2e230c2521413f2788b2b8d10da073616c56557a5db47390f6358` | Integrated stdout, 8,426 bytes |
| `f209cd6c842dd7faf10421f9fac650cb1e4cd9500b7d52a2374a476e040b5d58` | Work stdout, 9,087 bytes |

## External constraints checked 20 December 2026

- Linux [write(2)](https://man7.org/linux/man-pages/man2/write.2.html) permits short completion and delayed errors. Failed direct I/O may leave the attempted region inconsistent. A reported address by itself cannot certify an untouched suffix.
- [fsync(2)](https://man7.org/linux/man-pages/man2/fsync.2.html) distinguishes file sync from parent-directory persistence. The kernel [cache control description](https://docs.kernel.org/block/writeback_cache_control.html) distinguishes reported completion, flush and forced persistence. This supports separate claims and crash tests. It confers no physical controller guarantee.
- Linux [mountinfo](https://man7.org/linux/man-pages/man5/proc_pid_mountinfo.5.html) describes the selected process's mount namespace. One snapshot cannot establish universal exclusive use.
- The [libnvme health structure](https://manpages.debian.org/experimental/libnvme-dev/nvme_smart_log-libnvme3.2.en.html) defines percentage used as an estimate that may exceed 100. Reaching 100 can reject an order under D16 without proving a present hardware failure. Never transpose NVMe semantics to undocumented ATA or SAS fields.

The review covered the new model, its relevant tests, the changed branch history, design contracts and release entry points. It did not reproduce the entire legacy qualification locally, audit every provider or establish power-loss, device, performance, overnight or operator acceptance. CI success on the earlier dev source cannot qualify a later build.

### R4 return control correction

The [old last row of replaced](https://github.com/Julesc013/disktest/blob/97a2a3e6a21aadb1720fb61ecf3690858e6e4406/docs/0.9.0/rc14/cases/check_controls.py) expected `renewed-approval / running-new-ticket / zero-0:32`. On the old budget this left no viable sample after positive custody loss. Retain the same unfunded input as a refusal. The new positive example explicitly authorises two sample blocks cumulatively. One has already been charged. The next effect must be `write-0:1`, then persistence and comparison before the zero. The end-to-end control checks the actual balance, repeated sample, zero, verified final state and fresh health. No old sample credit or additional authority is implicit.
