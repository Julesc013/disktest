# Choosing and finishing the surface test

**Historical reference for earlier releases.** For DiskTest 0.9 RC14, see [workload choices and sample writes](../source/disktest/README.md#dedicated-workshop-entry).

**A normal qualification can erase data even if you select Read, SMART Long or Skip.** Review the target, temporary layout, sample writes, cleanup and final state before approving it. Use the preservation controls for a drive whose contents must remain unchanged.

## Try it safely

Run the demonstration from the checkout or extracted installer folder.

```sh
python3 -I -S run.py --simulate hpe-hdd --interactive --no-log
```

Choose the fictional drive and review its proposed steps. **Auto** keeps the full-drive default. Open **Options** and the coverage group, then choose **Extended surface** to change it. The final review shows what the request will actually do.

| Action | What runs | Evidence |
| --- | --- | --- |
| Auto | A full read on ordinary HP/HPE HDDs and SSDs. Other eligible HDDs ordinarily receive one persisted zero write. | The selected host action |
| Read | Read the selected addresses using the approved backend. | Read coverage. Original contents are not compared. |
| Zero write | Destructive zero fill followed by device persistence checks. | Persisted write coverage. No readback claim. |
| Write + verify | One full destructive zero write followed by comparison against the persisted pattern. Repeats apply to the comparisons. | Exact comparison coverage for the current data |
| SMART Long | A supported device-managed extended self-test in place of the host traversal. | A fresh firmware result. No host byte coverage. |
| Skip | Omit the extended surface work. | The other steps still have to earn their own results. |

SMART Long is optional when selected as the extended surface alternative. DiskTest shows known unavailability. If a fresh check establishes lack of support before dispatch, the remaining permitted work continues. An explicit `--self-test long` or `--self-test both` is a separate mandatory requirement. An unsuccessful test, uncertain launch or active firmware cannot be treated as unavailable. Firmware may continue while a menu is open. Check its actual state before any further workload.

## Coverage and time

One cycle traverses the selected addresses once. **Full** includes the last logical sector. **Key** samples the two ends and the logical quarter positions. **Distributed** spreads up to 64 windows across the address space and rotates the interior positions between cycles. Sampling cannot certify untested space. The drive may be larger than 10 TB. These are logical addresses and reveal no physical platter or flash placement.

A distributed read can use the measured read phase of a verified sample to aim for 45 minutes. Window size is bounded by 16 GiB and the drive geometry. With no useful rate measurement, DiskTest uses the configured sample limit. This adjustment cannot enlarge writes. A fast SSD can finish earlier. A complete drive pass can take many hours. DiskTest adds no idle delay to reach a preferred cycle duration.

The default is one full cycle. Set a cycle count, active seconds, or both. With both limits the first one reached stops further checkpoints. In the interactive editor, set a positive duration before choosing zero cycles for time alone. The CLI treats a duration without a count as time alone. Settling work, completing barriers, verification and collecting final health can extend elapsed time. A combined write and comparison plan prepares its pattern once before the verification budget begins.

| Example using a fictional target | Effect |
| --- | --- |
| `python3 -I -S run.py --simulate hpe-hdd --surface-action smart-long --plan-only --no-log` | Preview an extended firmware alternative |
| `python3 -I -S run.py --simulate sata-ssd --surface-action read --surface-area distributed --surface-seconds 3600 --plan-only --no-log` | Preview distributed reading for one active hour |
| `python3 -I -S run.py --simulate sata-hdd --surface-action write-compare --surface-cycles 3 --plan-only --no-log` | Preview one zero write and three verification cycles |

The CLI also accepts `--surface-action compare` where the plan already includes zero preparation. It cannot compare arbitrary pre-existing contents. An order requiring a full action, a restricted device or an existing explicit step override takes precedence. Inspect each unavailable action before proceeding.

## While a test runs

The live row shows cycle, overall progress, rate and estimated remaining time when known. Timed work shows time used. A worker byte report can arrive before verification. Only accepted evidence advances confirmed coverage. Unicode bars adapt to the terminal. Narrow and plain terminals use a smaller display.

Press **Ctrl+C** to inspect the current activity, verified bytes, elapsed time, completed cycles, issues and worker ownership. **Finish surface now** settles the current checkpoint. On a plan that explicitly includes a conditional final sample, this can still write and verify that sample even if no zero-write command started. **Finish after cycle** completes the numbered traversal unless a time limit or restriction intervenes. The other authorised checks continue. **Quit** ends the job and requires confirmation. Neither finishing choice cancels an autonomous firmware test.

The first proved traversal earns its coverage while additional cycles are pending. A later unresolved error still blocks acceptance. A partial write can qualify for FAST only after the reviewed sample, exact persistence evidence, cleanup and fresh final health succeed. The report identifies a partial overwrite. There is no sanitisation claim.

## Keep the final decision

| Outcome | Process exit | Interpretation |
| --- | --- | --- |
| PASS | 0 | The approved requirements passed. Inspect the reported type of coverage. |
| PASS · FAST | 5 | The shorter procedure passed. A legacy zero-only consumer will not silently accept it. |
| HOLD | 6 | Keep the drive aside and review the missing or adverse evidence. |
| CANCELLED or INCOMPLETE | 130 | The operator left setup or stopped a session. Inspect any pending effects before further work. |
| DIAGNOSTICS COMPLETE | 4 | The requested observations were collected. Read the limitations. The drive remains unqualified. |
| BLOCKED | 3 | Check the named restriction, tool, health advisory or acceptance requirement. A blocked check cannot qualify the drive or establish a drive failure by itself. |
| FAIL, STOP or DISKTEST ERROR | Other nonzero | Read the exact recorded disposition and next action. |

Set `--surface-minimum full` to disallow FAST for this attempt. Explicit order, policy, preservation and safety restrictions still apply. A successful firmware test supplies no full host coverage. No drive may be accepted on the live preview alone.

A reported transfer can still be awaiting verification or persistence. When a counter falls or briefly disappears, the live row can show the highest reported value for this command as **peak reported**. The bar stays on verified progress. A new command starts with its own observations. During a pause the dashboard distinguishes an exited helper from a worker that is still running or suspended.

### Continue an open job

**Retry outstanding work** keeps the selected drive, order, settings, evidence and logging destinations. It is available for eligible live sessions with a clean omission or settled gap. Inspect the missing ranges, effects and fresh final health step. **Go** authorises only that difference. **Back** returns without running it. The default is never Go. A changed drive instance stops continuation even when its name and serial still match.

- If the approved procedure still requires a SMART Short or Long test that was switched off, Retry can offer the missing test on a supported drive. When a host read is also missing, the preview lists the pending checks in execution order. Review firmware activity separately from host coverage. A failed or uncertain self-test cannot be cleared by changing the plan.
- After Skip or a shortened read, finish the host read or use **Change** to select an eligible SMART Long. A successful firmware test still leaves full host coverage outstanding.
- After a safely shortened write, check which intervals still require zeroing. An intervening sample can make earlier contents stale. **Change** can leave the partial overwrite in place and read the drive instead. This does not erase remaining contents. A FULL-only order still requires the remaining write intervals. It can offer Retry without a FAST tail sample when none was planned.
- Continuation disables optional local corrective writes. A blocked stage, uncertain write, open incident, unsupported method or change in authority can prevent the offer. Do not assume all failed operations are retryable in this development build.

**Done** commits and closes the assessment. **Finish and save report** exports the committed assessment. Only **New test** returns to drive selection. A prior history or recovered settings cannot authorise a resumed write. The published RC11 repeated setup on Retry and failed its workshop evaluation.

## What gets logged

Concise retains the procedure timeline. Normal groups routine cycles at half-hour or longer intervals and shows at most ten cycle summaries per surface operation, including the final remainder. Verbose also groups shorter cycles into approximately ten-minute updates. Issues, control choices and recoveries do not wait for a routine summary. Debug retains exact observations and cycle receipts. An automatic long-test poll normally occurs once per minute. The intervening live countdown creates no per-second evidence records.

Large structured native stdout chunks can use `zlib+base64` in `command.output` records. Decode the indicated encoding before checking the original byte count, offsets and stream SHA-256. Individual raw chunks are bounded at 65,536 bytes. Older `base64` remains readable. Use [job inspection](RUN_RECOVERY.md) for recorded progress. Actual file size depends on telemetry and incident activity.
