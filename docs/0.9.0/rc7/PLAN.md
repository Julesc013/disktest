# RC7 — adaptive continuation and decisive results

Owner direction, 9 December 2026 (AEDT). Release RC7 after the software and delivery gates pass. Use the candidate for field evaluation, including eight independent targets on the workshop bench. RC6 remains published at its original source and assets. Stable requires its separate physical/operator/company/design acceptance.

Owner update, 10 December 2026 (AEDT). RC7 was not published; incorporate the entire unpublished [RC8 transcript design](../rc8/PLAN.md) into RC7 and use a single release identity. Default operator files to Verbose now, maintain a separate private Debug journal and name the operator file by work order and disk identity.

## Requirements

| ID | Behavior | Acceptance |
| --- | --- | --- |
| R7-01 | Positive logical data block lengths divisible by 512 are eligible for qualified ordinary backends, independently of specialist classification, PI, identity and current-use restrictions. | Cover 512, 1024, 1536, 2048, 3072, 4096 and large logical blocks, overflow/invalid capacity, backend rejection, scratch and tail alignment. No format conversion. |
| R7-02 | Off-mode temperature is observation only. Enabled thermal intervention retains current limits, cooldown and fault handling. Firmware media/security faults remain independently assessed. | Hot HDD/SSD off and enabled cases, mixed critical flags and final evidence. |
| R7-03 | Resume a settled, recoverable native read or deterministic zero-write within the same approved run using verified checkpoints and aligned overlap (read 1 GiB, write 64 MiB). | Completed exact range evidence survives overlap; no in-flight credit, duplicate coverage or write outside scope. Test timeout, child termination, exhausted budget, skip, quit, changed target, mixed fault, unresolved worker and failed barriers. |
| R7-04 | Prioritize bounded logical-range diagnosis of native errors and new addressable health evidence. Retest only within the affected permitted range, preserve original causes and distinguish uncertain location from exact LBA. | Read and deterministic zero-write faults, one-time versus recurring read faults, counters without addresses, neighboring or wrong-target events, budget and persistence. Decisive FAIL stays FAIL; ambiguous path/media evidence stays actionable HOLD. |
| R7-05 | Public results use PASS, FAIL, HOLD and STOP. STOP covers protected/incompatible routes and may retain complete permitted local-read evidence; HOLD explains which remaining evidence prevents PASS or FAIL. | Preserve exit 4 for specialist handoff and exit 2 for unsafe stops, exit 3 for unresolved requirements, 130 for explicitly interrupted operations. Every summary has Result, Why and Next. |
| R7-06 | Eight-process operation remains independent, with bounded recovery and separate journals and target owners. | Simulated concurrent invocations and disposable-file/native custody checks. Hardware concurrency remains field evidence. |
| R7-07 | Preserve existing candidate qualification, captured UI and four-format delivery; reduce duplication in current guides, provide clear overnight testing instructions and record exactly what remains external. | Exact committed source suite, CLI, screen/route galleries, native disposable tests, profile budgets, package and publication verification. No claim of physical qualification. |
| R7-08 | Concise includes live progress; Normal includes relevant native results and material failed effects; Verbose is human-readable; Debug preserves all original events. | Exercise every display/file combination, actual terminal cells and raw-event replay; no duplicated provenance labels or result cards. |
| R7-09 | Default human files to Verbose in the verified home, named ORDER_BRAND_MODEL_SERIAL.log.txt; retain a mandatory private Debug journal even with the optional file off. | Verify explicit preferences, supplied and entered order references, collision/owner/backing guards, independent close/failure handling, target epochs and settings-only recovery. |
| R7-10 | Default to append history; optionally retain settled screen-buffer states without rewriting any previously written bytes. | Compare live PTY redraw, append and display-mode file retention with independent complete Debug replay. |

## Implementation boundaries

Use the existing plan, command builders, question-scoped recovery controller, terminal observations and evidence ledger. Checkpoint whole payload ranges rather than interpreting in-flight progress as completed I/O. Bound checkpoint count and record exact accepted intervals. Diagnostic repeats yield no qualification credit by themselves; only a fully validated allowed workload and required persistence/health evidence can close the original requirement. Revalidate the pinned target, actual worker settlement, reviewed scope and evidence destination before each retry. An explicit skip/quit is respected. Across a process restart RC7 continues to restore settings into a fresh authorized session unless a separate durable cross-process authority/evidence protocol is established; saved preferences grant no write or prior coverage authority.

Keep the normal product README version-neutral, use exact versioned downloads and commands in the release guide, and keep detailed implementation and history under docs. Use natural visual wrapping for public Markdown, and omit repeated release titles from GitHub release bodies.

## Release sequence

1. Add focused geometry, recovery, error-location and result regressions; implement the changes at the existing code owners.
2. Run the inherited full suite and focused integration, CLI and eight-process checks. Diagnose regressions and regenerate source-bound terminal captures.
3. Review the clean authored candidate and exact CI qualification. Record gate-specific evidence, fingerprint the tracked inputs, seal the readiness register, publish from the exact candidate branch and independently verify the public assets.
