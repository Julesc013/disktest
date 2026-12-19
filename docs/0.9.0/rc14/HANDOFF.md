# RC14 implementation handoff · 20 December 2026 AEDT

**Continue the live control protocol and the proof adapters in the offline session.** The launchable program is still the failed RC13 reference. Do not operate it on real drives. There is no release decision here. The work is on dev in Julesc013/disktest. Fetch current refs and compare outstanding work before editing. The [root queue](../../../TODO.md) owns completion status. Keep the [checkpoint](../../WORK_0.9.0.md) current and use [recoverable increments](../rc10/CHECKPOINTS.md).

## Read in this order

1. [Adopted decisions D01–D17](DECISIONS.md), [Long step and resulting state](PROCEDURE.md#long-step-and-end-state) and [health rules and trials](ADJUDICATION.md).
2. [Current tested model](https://github.com/Julesc013/disktest/blob/dev/rc14/README.md), [single-owner engine](ENGINE.md) and [control examples](cases/check_controls.py).
3. [Workshop controls](WORKSHOP.md), [forty failure families](FAULTS.md), [contention experiment](BENCH.md) and [A01–A32](ACCEPTANCE.md).

Do not resume W13 or wrap its controller. Keep model code under rc14 until one integrated cutover. Preserve the independent Adaptive LSBLK product, old records, old releases and locks protecting shared targets. Use simulated identities and disposable ordinary files only. Review old algorithms as isolated candidates after writing the independent tests. Keep real orders, raw logs and local identifiers outside the repository.

## Baseline and restart

The [original input](https://github.com/Julesc013/disktest/commit/9d863b93e8a9eadd1c76d23215085ffcbf5a4397) passed 46 model methods and still starved the recoverable higher hole in every persistent-low trial. The [updated source](https://github.com/Julesc013/disktest/commit/c37106051737ce361e3b08b0190ca5e49b8194f3) passed 77 methods locally on CPython 3.12.16 and 3.13.5. It passed the matched two-gap checks and the delayed-sibling model checks. The early confirmed-growth rejection, trial spare minimum, wear bands, budgets, stability seconds, toy patterns, assumed bindings and health route labels are fictional inputs or scaffolding. Do not copy them into production.

Run from a trusted checkout as a regular user. The last command creates private short-lived ordinary files, starts up to sixteen workers and accepts no target.

```sh
python3 -IB -m unittest discover -s rc14/checks -t . -v
python3 -IB docs/0.9.0/rc14/cases/check_ranges.py
python3 -IB docs/0.9.0/rc14/cases/check_journeys.py
python3 -IB docs/0.9.0/rc14/cases/check_controls.py
python3 -IB docs/0.9.0/rc14/cases/check_workers.py
```

Only the first command is the current model test suite. The next three check independent expectations. The last is a host reference with its own worker and comparator. None establishes drive support. The previous [hosted failure](https://github.com/Julesc013/disktest/actions/runs/50471099584) concerns the legacy rate display. Inspect the latest exact SHA separately. Do not drop the narrow-terminal assertion or assume all future failures are its fault.

## First implementation block · initial design checkpoint

1. On a normal work branch from the verified dev tip, commit a failing test in rc14/checks/test_controls.py. Use the stimulus field of each of the 12 hand-authored traces. Independent fake actors must record actual permissions, launches, possible intervals, barriers, settlement, review status and unexpected extra actions. Keep the checker external. Exercise all 68 rows and a matched refusal for every effect. No implementation change in the first commit.
2. Give Session a typed control input carrying the displayed revision, active ticket and command. Use a single event reducer. Separate request, actual actor state, proof and decision. Finish binds the current unit, End prevents new elective work, Skip suppresses a method, Resume cannot duplicate a worker and Exit cannot invent settlement. Drain completions and reject stale actions. Test both orders for each control/receipt race. Do not infer a pause from sending a signal.
3. Replace the current single absence flag with a result describing absent, complete, partial or unknown effects and independently settled or active ownership. Preserve exact evidence and all disputed scopes. Handle lost receipts and late sync errors. The returned-target path currently stops at requesting fresh approval. Drive it through a new reviewed revision, proved original identity, effect reconciliation and the first safe action. Never automatically replay a possible write.
4. Build one closure function for natural completion, interrupted work, confirmed failure and review. Attempt independent final health on every safe close, even if an unrelated claim is missing. If the last effect has not settled or target identity is uncertain, keep a labelled attempt or explicit reason it cannot run. Do not treat preliminary health as final. Exercise healthy manual end, confirmed failure, delayed disagreement, linked reopen and a second process with no inherited approval or coverage.
5. Add the smallest successful example and counterexample for adjacent outstanding objectives. The current model can still wait at a labelled HDD Read, an unavailable scratch method or a disputed field. Require the planner to preview the actual authorised change needed for a blank layout, find an approved equivalent, or refuse at intake. Once admitted, a blocked label cannot hide an independent safe objective. Keep testing useful observations under a finite write allowance.
6. Extract a pure claim evaluator from the existing session as incident rules grow. Do not introduce two decision owners. Replace the provisional growth rule only after paired recovery, late-relapse, counter-reset, permanent-rejection and path-only fixtures exist. Attribute each cause to a stable source, retain contrary evidence and support rule-specific disproof. The model currently retains conflicts but cannot automatically adjudicate every one.

Exit this block only after the existing suite, control traces, delayed and paired-fault runs, unknown-effect controls and stale-approval counterexamples have been exercised. Record failures by first divergent event, not just test totals. Publish no candidate from this block.

## Remaining build sequence

| Unit | Implementation target | Required exit evidence |
| --- | --- | --- |
| W14-01 | Freeze order claims, mandatory minimum evidence, profile scope and rule precedence. Obtain Q2/Q3 answers separately from mechanical progress. | Explicit proofs for Auto, Read, Write, Verify, preservation, transfer and each supported destination. Missing authority cannot broaden a plan. |
| W14-02 | Finish the block above, response classification, fair service, recovery, replayable proof and common end. | Every eligible item progresses or has a justified wake condition. No grade from a missing witness. No dependence on a second run. |
| W14-03 | Linux inventory and topology, opened identity, stable lease order, use and storage guards, descriptor and process-group supervision. | Substitution at every dispatch, holder races, aliases, orphaned descendants and crash windows tested against independent observed effects. |
| W14-04 | Decode SAS/HPE counter and activity independently first. Then ATA/SAT, SCSI over verified transports, NVMe namespaces, bridge limitations and actual workload providers. | Positive, unsupported, malformed, stale, adverse and mixed observations for every method. Review baseline, short, prepare, front, filesystem, teardown, zero, compare, tail, read, long, discard, post and optional remove independently. No newly enabled detach by default. |
| W14-05 | Durable per-session intent, settlement and indexed replay, bounded diagnostics, fragmentation spill and measured contention. Start append first and compare equivalent SQLite. | Confirm short writes, suffix loss, disk-full recovery, optional output loss and actual multi-process 1/8/12/16 workloads. Distinguish virtual from elapsed time. |
| W14-06 | Drive picker, order, screen and independent recording, review and controls, preferences, one renderer and export. | All 25 mode pairs, keyboard and piped input, resize and 56–58 columns, settings races, no overwritten output and comprehensible morning report. |
| W14-07 | Replace the old source in one integration, align launcher, version owner, provider data, test suite, installer, build, CI and offline guides. | One installable runtime. Trace 623 historical sources via 34 families and 32 RC13 cases to retain, correct or retire decisions. Execute A01–A31 in applicable software scopes. |
| W14-08 | Freeze, challenge, seal, verify, publish, inspect downloads and separately authorise field evaluation. | Source-bound reviews, public receipts, A32 and G11 against the named deployment envelope. No stable credit from synthetic or ordinary-file tests. |

## Release work that must not be discovered at the last minute

- The present [lane policy](../../../tools/validation_lanes.py) rejects an unknown RC14 predecessor. Pin the actual prior release and runtime digest. Use RC13 for historic installation or rollback comparisons only where applicable. Retain the real deployed predecessor as an additional route and keep narrow performance comparisons separate from failed qualification. Test that a missing or wrong binding still fails.
- Audit [package discovery](../../../tools/source_metadata.py), [managed lifecycle assembly](../../../tools/assemble_validation.py), [Verify](https://github.com/Julesc013/disktest/blob/dev/.github/workflows/ci.yml), fingerprints and source manifests. Revisit the old layout allowlists, RC13-specific ordinary-owner test, installer scope and version trigger. Prevent accidental exclusion of the replacement and any old/new double install. Do not import old permissions or require old APIs.
- Independently rebuild the installable ZIP, portable pyz, wheel and source tar.zst. Verify all four from clean paths. Check Bash, dash, Zsh and fish, actual interpreter matrix, Linux user spaces, booted target environments as separately claimed, administrator and user lifecycles, actual invoked PATH winner, uninstall, rollback and byte-identical companion delivery.
- The [readiness checker](../../../tools/release_readiness.py) and [register](../rc5/RELEASE-READINESS.json) require version-specific evidence. G1 events, G2 configuration, G3 identity, G4 execution, G5 interface, G6 packaging, G7 environments, G8 integration and G9 terminal evidence and docs need independent review on the frozen source. For a prerelease record an independent bot or subagent ID, exact source and underlying hashes. Resolve adverse findings and recheck. A successful CI run is insufficient.
- Seal only the register after tracking the reviews and fingerprint. Confirm the final remote input, preflight, full Verify and absence of a conflicting release. A push to [the release branch pattern](https://github.com/Julesc013/disktest/blob/dev/.github/workflows/candidate.yml) can publish automatically. Use a normal work branch for rehearsals. Create release/disktest-0.9.0-rc.14 only after the actual publication decision. No manual tag, force update, stable merge or replacement of published assets.
- G10 verifies the tag, source, prerelease flag, unchanged latest stable, four freshly downloaded payloads, delivery manifest, validation report and checksums. Preserve the receipt on dev. Material findings after publication require a new immutable candidate.
- G11 requires separately authorised delivered-bits trials on expendable media, named controller and part coverage, actual 12-hour and 63-hour evidence, operator and company acceptance, public contract and design review, a 1.0 rehearsal and distinct stable-source verification. See [stable acceptance](../STABLE-ACCEPTANCE.md). Keep all failures and exclusions. A release date depends on these observations.

## Current checkpoint and next integration

[The work log](../../WORK_0.9.0.md) supersedes the historical first implementation instructions above. Start with the existing session tests. Integrate the scoped remap assessor with native-attributed provider facts and compare those against the legacy aggregate-growth fixture. Then extend the isolated append journal to durably settle all material observations and recover a failed sink in the same session with independent evidence. Add control replay of actual driver launch, ownership, storage and finalisation outcomes against the 68 external rows. The normal typed-control and disposable-file tests already run against Session.

The latest D15–D17 decisions allow a stable one-remap trial, select configurable wear boundaries and preserve successful final payload. Document any special destination layout requirements, allowed repair bytes and private record retention as they become available. Maintain the existing EMC, Sun and 3PAR exclusion.
