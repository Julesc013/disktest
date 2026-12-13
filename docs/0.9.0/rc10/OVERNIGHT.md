# DiskTest RC10 · What ends an unattended job?

**Engineering review and proposed requirements · 13 December 2026 AEDT.** This is a planning record for the unpublished candidate. The [reviewed implementation](https://github.com/Julesc013/disktest/tree/4bffa91be1f3d604ea84f6f6e0abb76a90a07ef1) still has the limits below. The experiments use the existing simulated executor or its accounting class. No real drive was accessed. Keep the [earlier scheduling audit](CONTINUATION-AUDIT.md) for its original observations.

**Recommendation.** Remove lifetime attempt counts as the default reason for abandoning a recoverable read or a safe continuation. Make ordinary coverage the responsibility of the whole job. Keep deadlines on individual workers, rate limits on repeated questions and explicit limits on effects. When one attempt ends, DiskTest must decide what to do next for the same job. It owes the operator a completed procedure, a substantiated drive failure, or a specific account of why it could not do its job. Count the last case as an unsuccessful job even when refusing to guess was correct.

## 1. What a round actually buys today

A round is a unit of accounting inside one particular fault handler. It can pay for **one attempt to check one interval**, including a healthy interval beside a suspect one. It can also pay for a conditional corrective write. It does not mean a whole-drive pass, a complete investigation, a minute, or a promised number of retries.

| Control in the reviewed source | Default | Permitted values | Actual boundary |
| --- | ---: | --- | --- |
| `--retries` | 2 | 0–5 | Extra attempts on certain settled interruptions and eligible temporary barrier refusals. Also constrains identical diagnostic repeats. Distinct alternatives, polling and the fault-observation loop have different controls. |
| `--fault-rounds` | 10 | 0–10 | Shared across local rechecks, attempts to prove surrounding ranges and conditional correction for an incident. The initial failing command precedes this budget. |
| `--fault-write-rounds` | 3 | 0–10 | Also capped by fault rounds. The actual reviewed correction authorizes at most **one** attempt per eligible incident. Three is misleading as a description of what the application will do. |
| `--fault-incident-seconds` | 900 s | 0–1,800 s | Expiry from the time the incident opens. Overlapping regions in the same target epoch retain the earliest deadline and pool previous spending. |
| `--fault-total-seconds` | 7,200 s | 0–14,400 s | Cumulative elapsed time inside the fault investigation context, including guards. Ordinary scanning outside that context does not consume it. This is not the maximum run time. |
| `--fault-regions` | 32 | 0–64 | Counts regions opened across the run. A later merge does not return an opening. Crossing this limit denies even an old region another budgeted attempt. |
| Internal subrequests | 64 | Fixed | Separate accounting for native requests. A corrective write, its barriers and comparison can consume several requests. The observation route also guards 64 attempts. |

Zero is restrictive. Setting all the numbers to zero does **not** mean unlimited. The current Auto, Ask and Stop policies still apply. A zero setting for a particular route does not disable every independent observation. These flags are a description of the existing CLI, not a proposed weekend command.

**Source map.** [Configuration](https://github.com/Julesc013/disktest/blob/4bffa91be1f3d604ea84f6f6e0abb76a90a07ef1/disktest_core/models.py#L129-L152) · [settings and help](../../../disktest_core/settings.py#L90-L104) · [accounting](../../../disktest_core/incidents.py#L9-L99) · [route types](../../../disktest_core/dispatch.py#L12-L25) · [admission](../../../disktest_core/recovery_control.py#L96-L132) · [repeat dispatch](../../../disktest_core/recovery_control.py#L195-L253) · [conditional scope](../../../disktest_core/plan_model.py#L365-L395) · [one-shot enforcement](../../../disktest_core/local_remedy.py#L253-L341).

### Why ten rounds can stop after two failed rechecks

The [read handler](https://github.com/Julesc013/disktest/blob/4bffa91be1f3d604ea84f6f6e0abb76a90a07ef1/disktest_core/execution_flow.py#L1373-L1439) wants two consecutive good local checks before verifying the rest. It breaks after two failed local checks **in total**. An intervening success clears neither failure. A distinct final check occurs after the remaining parts of the failed request. Failure there returns immediately. A conditional correction has separate eligibility. Otherwise the [disjoint-read path](../../../disktest_core/execution_flow.py#L1293-L1328) may test the sides without scheduling the missing centre again.

For the HPE fixture with a localizable error, F means the next read touching the suspect address fails. S means it succeeds. Other reads do not consume a letter. Unspecified subsequent hits succeed. The normal read failed before round one.

| Input | What the handler spends | Current result at defaults |
| --- | --- | --- |
| F | Two local successes, two surrounding reads, one later success | Five rounds, PASS |
| FF | One failed local check, two local successes, two surrounding reads, one later success | Six rounds, PASS |
| FFF | Two failed local checks, two surrounding reads | Four rounds, HOLD with 4 MiB missing. The fourth hit is never requested. |
| FSSF | Two local successes, two surrounding reads, failed later check | Five rounds, HOLD. The surrounding successes have no accepted read-stage coverage on this path. |
| FSSSF | Same observations as F | Five rounds, PASS. The later scripted error is unobserved. This tests the limits of sampling. |

There are more independent exits. [Optional syntax fallback](../../../disktest_core/execution_flow.py#L722-L757) considers at most two iterations. [Terminal diagnostic reads](../../../disktest_core/execution_flow.py#L2548-L2603) normally request two attempts for a single selected window, subject to admission. A successful observation there does not send the procedure back to the missing step. [Assessment](../../../disktest_core/evidence_ledger.py#L893-L935) can map a flag or unmet fact to HOLD without checking for available work. Increasing the integer in one loop cannot repair any of these other exits.

### Which clock is running?

| Clock | Present behaviour | Consequence for the redesign |
| --- | --- | --- |
| Ordinary transfer | [Automatic deadline](../../../disktest_core/execution_flow.py#L640-L650) uses transfer size at 1 MiB/s plus 600 s, bounded to 600 s through seven days unless overridden. The [checkpoint builder](../../../disktest_core/command_builders.py#L37-L45) ordinarily uses 16 GiB chunks and caps the number at 1,024. | A normal multi-hour scan can continue past the fault budget. Report progress on the actual child and the job separately. |
| Incident read | [Additional read](../../../disktest_core/execution_flow.py#L1265-L1274) gets at most 600 s, reduced to the remaining allowance. The round is charged before dispatch. | A large healthy remainder inherits the suspect interval's short clock. For example, 16 GiB at 20 MiB/s takes 819.2 s before overhead. Size or schedule healthy rework independently. |
| Transfer watchdog | [Native supervisor](../../../disktest_core/command_runner.py#L954-L969) uses a 300 s default with a reporting-interval floor when progress reporting applies. Quiet commands have separate deadlines. | Check the worker, controller and last meaningful byte movement. Settlement and fresh admission precede any replacement. |
| Reader contention | [Reader wait](../../../disktest_core/storage_state.py#L496-L531) defaults to 30 s per event, 600 s cumulative between qualifying advances and two clear observations. | Keep the exclusion rule. A temporary reader can be re-evaluated later. Never override a live writer. |
| Heat and firmware | The optional temperature threshold defaults off. [Cooling](../../../disktest_core/execution_flow.py#L456-L505) has 900 s by default when applicable. [Automatic self-test wait](../../../disktest_core/disk_health.py#L1055-L1075) uses four hours without an estimate and otherwise considers the estimate up to seven days. | Separate a user threshold, a device warning and a mandatory safety rule. Renew observation of the original firmware activity without starting a competing test. |

### New counterexamples

Python 3.12.16, reviewed source above. The following controls isolate separate mechanisms. They do not model a physical failure or validate a revised implementation.

1. **A control that changes something.** With `retries` set to 0, 1, 2 and 5, both `read-resume` and `write-resume` were interrupted at zero and passed after exactly one replacement in the other three runs. At zero the write retained 16 GiB of persisted coverage. That supports keeping checkpoint recovery for proven interruptions.
2. **A control that changes effort without finishing the job.** For `write-local-fault` the same values produced one, two, two and two diagnostic dd reads. All four ended in HOLD CONNECTION. All four `flush-error` runs also held. Neither a read nor a retry setting supplies a missing write or a failed persistence acknowledgement.
3. **Lost return opportunity.** With an injected monotonic clock, charge one read and spend one second inside the investigation. Leave it, advance to 899 s and one second remains. At 900 s the incident is unavailable even though only one second counted toward the two-hour total. With maximum settings it expires at 1,800 s. A revisit after an hour is already too late at either setting.
4. **One extra region affects all regions.** With the clock fixed, open adjacent, non-overlapping 4 KiB ranges in the same epoch. At 32 regions the first and last are available. On opening number 33 both are unavailable. The maximum reproduces at 64 and 65. This is a test of the actual budget class. The current procedure may stop earlier. A future work queue must survive this boundary without losing the first gap.

The previous plan proposed retaining the old ceilings for an initial comparison. Retain them only to reproduce this baseline and to honour explicitly restricted jobs. They are unsuitable as the default completion policy for unattended work.
