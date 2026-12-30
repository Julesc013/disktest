# DiskTest 0.9 work plan

## Next action

**31 December 2026 · RC25 in development on dev.** The owner requested another candidate when the software is ready. Retain the RC24 tag and all public downloads. Keep bench qualification distinct from a software release. No physical disk is authorised here.

1. W14-01/03, B01–06. Reproduce missing pending defects, verify errors and endurance from recorded SMART response shapes with invented data. Pair these with missing, invalid and conflicting values. Replay privately, publish only aggregate observations. Make typed inspection explain the first specific restriction and show what a technician can do next.
2. W14-04/05/06, B07–12. Reconfirm the target before effects. Test changes in observed use, loss of evidence and interruption. Show which steps ran, what remains on the medium and exactly how much of the long transfer was confirmed. Keep drive grade and order completion distinct in both records.
3. W14-07/08, B13–14. Exercise the CLI, source and portable build with disposable files and disconnected Linux guests, including eight simultaneous SAS jobs. Verify unchanged companion bytes, package parity and refusal paths. Freeze the source, obtain independent decisions, recheck the sealed release and verify the public downloads. Preserve B15 for after an actual station trial.

**Current evidence.** [Field-shaped comparisons](docs/WORK_0.9.0.md#31-december-2026--rc25-field-comparison), [controlled timings](docs/PERFORMANCE.md) and a [mixed Linux run](https://github.com/Julesc013/disktest/actions/runs/52812619432) are available. The first [review input was rejected](docs/0.9.0/QUALIFICATION-STATUS.md#rc25-software-review) after automated checks passed. The second review stopped `3e0f6d2d` despite another successful guest. See the [cleanup and evidence corrections](docs/0.9.0/rc5/receipts/rc25/rejected-3e0f6d2d.txt). A [third review](docs/0.9.0/QUALIFICATION-STATUS.md#rc25-software-review) added paired tests for replaced temporary mounts, foreign signatures and contradictory nested JSON. At `7dc3c54b` all 127 applicable engine tests passed locally. The only skip was B15. Require fresh independent decisions and a new offline guest before promotion.

### RC24 baseline

**31 December 2026 · RC24 published.** [Direct Linux candidate](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.24) at [11a9d4fa](https://github.com/Julesc013/disktest/commit/11a9d4fa8cb56a92d3f567bf3351ef6c3ed2b693) · [Independent decisions and public download checks](docs/0.9.0/QUALIFICATION-STATUS.md#rc24-public-downloads) · [Approved starting tree](https://github.com/Julesc013/disktest/commit/775277289acd55e12d0ddec7057c9cb503d3c00e).

**Post-release result.** [Eight overlapping orders](docs/0.9.0/QUALIFICATION-STATUS.md#eight-overlapping-sas-orders) completed on a single emulated SAS HBA using the same RC24 PYZ with a 25-device station inventory. The [independent checks](https://github.com/Julesc013/disktest/actions/runs/52779041768) also cover SATA, NVMe and a mounted USB data disk. All eight SAS orders disclosed unavailable health. Actual workshop telemetry and an actual HBA remain unverified.

**Outstanding physical qualification.** Start with [one authorised, disposable target](docs/PHYSICAL_QUALIFICATION.md) and the exact downloaded PYZ. Inspect it, compare identity and health independently, then decline the first preview. Observe a complete order only after those controls pass and the operator approves it. Preserve the first unexpected observation, selected device, command status, last confirmed byte and private session evidence. Treat a limited-coverage PASS and a fully completed order as distinct. Do not substitute simulated attachments for HBA acceptance. Defer B15 until the direct path has been exercised at the bench.

**Development.** Use `python3 -IB -m unittest discover -s tests/engine -t . -v`. The [failing witness](https://github.com/Julesc013/disktest/commit/158f693690be3276c76ea4f091ce7e35ac105d4d) and [first disposable journey](https://github.com/Julesc013/disktest/commit/a84f1a8c84f3dc178e0f9f2769043d51be908f2b) record the cutover. The published source, packages and review register are preserved at the release tag. Further work on `dev` has an open release register. Future publication requires a fresh review of its exact contents.

**First complete guest.** [f8c0940e](https://github.com/Julesc013/disktest/commit/f8c0940e232f820312a56b5dc9e64ea67dd026ce) passed [the offline guest](https://github.com/Julesc013/disktest/actions/runs/52766632898/job/163320574622). Both source and PYZ reached inspection, active boot protection, declined Start, ext4 file comparison after remount, cleanup and final assessment. Verified a 512-sector 160 MiB zero order and a 4K-sector 160 MiB read order. Health unavailable in both cases. Preserve this witness at cutover. No hardware result follows from it.

[Source tree and functions](docs/ARCHITECTURE.md) · [Decisions](docs/0.9.0/rc14/DECISIONS.md#restart-decisions) · [Procedure](docs/0.9.0/rc14/PROCEDURE.md#restart-procedure) · [Control flow](docs/0.9.0/rc14/ENGINE.md#restart-control-flow) · [Operator experience](docs/0.9.0/rc14/WORKSHOP.md#restart-interface) · [Paired examples](docs/0.9.0/rc14/ACCEPTANCE.md#restart-examples) · [Product stages](docs/ROADMAP.md#development-sequence)

The [owner choices](docs/0.9.0/rc14/DECISIONS.md#owner-decisions-during-planning) control missing health, early assessment, separate layout steps, long Skip, site exceptions and concurrent file testing. [Final refinements](docs/0.9.0/rc14/ACCEPTANCE.md#additional-paired-checks-from-the-final-review) cover physical ordering, hidden devices, mounted approval, GPT, ext4 and the shared transcript.

Use the replacement under `source/disktest/`. Preserve RC13 and RC23 for evidence, all tags, public assets, private workshop records and unrelated work. No old controller imports, migrating preferences or running two engines. Do not delete an installation or initialise a disk to begin development. All times below are engineering estimates. There is no release date or implied device authorisation.

### Minimum working path

1. Prove one full order against an independent disposable medium before adding interface conveniences. Fix the first unexpected transition. Require an otherwise identical refusal case for the same boundary.
2. Establish exact byte accounting, settlement, missing-health disclosures and one retained human record. Preserve the same order when replacing an observation source or renderer. Test failures and control races before parallelism.
3. Complete the GPT and ext4 guest exercise and independent cleanup with actual child binding and syscall evidence. Build only the new package. Use a disconnected guest and test isolation with a deliberately stalled job.
4. Leave the last coherent commit, first unsatisfied case and command after each session. A completed engineering experiment can be useful without a release. The next candidate remains a separate decision.

## Physical station recovery

**Why the first test crosses the whole program.** RC21 filtered out rows before display. RC22 recovered visibility but still stopped selected drives. The RC23 field order passed selection and approval and stopped at the first execution baseline without confirmed long-pass bytes. Other attempts explicitly reported disappearing process descriptors. A synthetic reproduction showed that an unrelated missing descriptor could block progress. The exact cause of the approved order was lost. Do not infer that the descriptor explained every failure or that zero credited bytes proves zero effects.

- [x] Recheck the published application with [stations with 0, 1, 8, 11, 16 and 24 block entries](tests/engine/test_population.py), a disappearing neighbour, a protected twin and [up to 16 overlapping file-backed orders](tests/engine/fixtures/parallel_probe.py). Keep the [simulated overnight retry](tests/engine/test_procedure.py) and [grading combinations](tests/engine/test_assessment.py) reproducible on `dev`.
- [x] [Workshop journey and health cases](tests/engine/test_workshop_journey.py). Expand the synthetic 0, 1, 8, 11 and 16+ corpus with sanitised physical cases. Vary attachment, address, available health, mount, protected ancestry, moving tasks and competing actors independently. Include the older virtual-mount and zero-reported-size observation failures, a healthy HDD, an SSD with no vendor spare page and a working target beside an unreadable one.
- [x] [Recorded and synthetic boundaries](docs/WORK_0.9.0.md#31-december-2026--rc25-field-comparison). Compare the old and new journeys at launch, identity, inspection, decision, Start, first actual transfer, last confirmed extent, closeout, fresh final health and delivery. Capture the first divergence and time spent there. A direct name must never depend on completing a menu scan.
- [x] Give missing information a name, source, scope and consequence. Preserve the native failure and current action in diagnostics. No global “all hidden”, opaque “scan incomplete”, generic lost binding without the failed check or port-count question.

## Implementation and verification

**Initial development budget, retained for comparison.** Each row produces a reviewable commit and a small adverse example. Finish the working journey before adding breadth. When a slice overruns, preserve the first failing case, record what demonstrably works and move optional work later. Never remove identity, settlement, consent or byte checks to meet the time estimate.

| Elapsed | Work and case | Evidence required before moving on |
| --- | --- | --- |
| 0–1 h | W14-01/03 · B01–B03 | Verify the checkout, guest build inputs and package origin, then capture the first divergence at normal entry. Commit the written oracle, failing case, opposite control and offline fixtures. |
| 1–2 h | W14-01/03 · B01–B05 | Read one name, resolve identity and live use, open diagnostics, inspect each transport and apply the pre-order decision. A protected typed disk yields inspection only. An unrelated bad disk cannot prevent this. |
| 2–3 h | W14-01/02/06 · B04–B06/B12 | Quality Order, brand, one combined policy and health decision, permitted exceptions, one command transcript for screen and optional file, editable preview, one default-No Start for named unmounts and erasure, and refusal. Verify that correction or hot replacement cancels old consent. |
| 3–5 h | W14-04/05 · B01/B07/B11 | Run the actual helper against guarded nonzero temporary files. Reach a real sample, persistence, independent comparison, full transfer, final health, assessment and retained output. Inject short success and failed flush. |
| 5–6.5 h | W14-04/05 · B09–B11 | Use PTYs and real child processes for Ctrl+C, Resume, ordinary Skip, both long Skips, End and delayed settlement. Check every health boundary, retry, uncertain range and result. |
| 6.5–8 h | W14-03/04 · B04/B08 | Exercise listed unmounts, creation of GPT and one partition, ext4 and independent removal of all three on isolated media. Trace helper descendants for global sync and discard. Prove a file round trip across a full unmount, scoped flush, partial creation, busy volume, no implicit discard and unmet return state. |
| 8–9.5 h | W14-02/06/07 · B05/B12/B14 | Confirm the guest loads the replacement. Compare source and PYZ offline in a clean Linux guest with synthetic devices, launch from an ordinary account and check actual privilege handoff, useful missing-tool errors and evidence delivery. |
| 9.5–11 h | W14-04/05/07 · B01–B14 | Repeat the complete journey with the integrated operations. Check ten jobs continuing during an eleventh stalled flush, changing aliases, host faults, adverse health, confirmed media failure, denied writes, interruption and final report. Measure delays, memory, native calls and application size. |
| 11–12 h | W14-08 · A29–A32 | Inspect the resulting diff, update the operator guide and qualification record, remove dead replacement paths and identify remaining blockers. Provide the exact next reproduction. A demo, a guest result and a release are distinct. |

**If the budget expires.** Deliver the smallest demonstrably working source snapshot, typed journey, exact observed limitations and the first failing regression on the work branch. If packaging or a guest was unavailable, say so. No automatic promotion to a candidate. Leave the last released application available.

### RC24 first proof and replacement decision

RC24 is the direct-order candidate. Compare the actual application and built archive at the same source revision. The [new acceptance examples](docs/0.9.0/rc14/ACCEPTANCE.md#restart-examples) have priority over inherited expected outputs. Retain a former routine only if it is easier to explain than a fresh version, fits its single owner and passes paired independent tests. Preserve the old case intent even when its expected action changes. No wholesale test import, mandatory line count, new release framework or long-lived dual path.

## Field evidence and stable 0.9

- [ ] After independent software review and explicit trial approval, reproduce from the exact downloadable package on a dedicated station with an identified disposable target. Confirm no unrelated device effects. Record first and last transferred bytes, flush, relevant comparisons, exact ranges, final health, final layout, job outcome and operator review. Preserve private native evidence separately.
- [ ] Repeat across representative real controllers, media and shared or restricted paths. Prove simultaneous jobs, a confirmed adverse case, an interrupted job and a technician who did not develop the program. Publish only the evidence scope actually achieved. No physical success is inferred from a transport label or simulated response.
- [ ] Reconcile [physical qualification](docs/PHYSICAL_QUALIFICATION.md), [support statements](docs/SUPPORT_MATRIX.md) and [stable acceptance](docs/0.9.0/STABLE-ACCEPTANCE.md) against the new product. Keep A32 open until actual operator, company and physical acceptance.

## Release governance and scope

Use the smallest relevant tests while developing. Keep commit messages specific to observed problems and effects. Capture positive and negative results at the exact input. Review automatic workflows before touching version files. Before a prerelease, use one exact reviewed build with [independent decisions](AGENTS.md#independent-review-for-every-non-stable-release), verify the delivered files and document omissions. The authorised RC24 prerelease is complete. Stable retains full verification and requires separate permission.

## Later work

### Operator experience after the station repair

- [ ] After direct journeys are proven, inventory recurring decisions, implement the [keyboard table](docs/0.9.0/rc14/WORKSHOP.md#later-table) and execute B15. Keep typed inspection and a permanent line-oriented fallback. Introduce independent optional field settings and progress styling only when needed. Basic colour, aligned headings and a shared command transcript are part of 0.9. The same commands, evidence and grades must survive a renderer swap.
- [ ] Add validated workshop settings, destination profiles, more health evidence, optional self-tests, explicit full Verify, configurable discard, timed and multiple passes, interruption recovery and optional new transfer methods only with a concrete acceptance example. Ordinary block transport support starts in 0.9. No new method may grant itself permission.
- [ ] Keep device metadata replay independent from media capture. Preserve protocol structure and stable pseudonyms. Exercise synthetic all-zero media alongside nonzero and failing controls. Keep specialist array formats, alternate platforms and cross-process continuation outside unsupported claims.

### Offline distribution and setup

- [ ] Keep local direct use independent of setup. Extend source and PYZ to extracted full ZIP, source archives and conventional wheel. Maintain a single canonical runtime identity for equivalent payloads. Permit local builds and modified source. No mandatory network, account, installer, separately supplied checksum or embedded publisher record.
- [ ] Revisit the [installation design](docs/0.9.0/rc14/ENGINE.md#installation-and-activation) and [setup examples](docs/0.9.0/rc14/ACCEPTANCE.md#setup-acceptance) only after the core works. User, system, movable and custom scopes. Optional online provenance, honest verification states, explicit setup policy overrides and scripts. Setup cannot grant device access. No legacy migration obligation.
- [ ] Separate maintenance from runtime. Stage locally, check the new copy, switch one activation record, retain a known-good rollback, preserve modifications and test failures at every boundary. Include independent setup update, repair, recovery, relocation, safe removal and true net cleanup accounting. Keep configuration and reports separate. Test offline, restricted temporary directories, concurrency, interrupted activation and actual generated packages.

## Adaptive LSBLK 2.1

Keep runtime 2.0 and the 2.0.0 distribution intact. [Independent release contract](CONTRIBUTING.md#adaptive-lsblk-release-contract). No dependency for testing a drive.

- [ ] Standalone offline setup and maintenance, native argument passthrough, aliases, settings, live mode and fallback. Reproduce the reported live interaction before changing it. Protect the existing archive. Qualify and publish independently only after separate approval.

## Open repository issues

- [ ] [#4](https://github.com/Julesc013/disktest/issues/4) · Compare the call path, number of decisions, source size, duplicate work, observation counts and measured cost against the old controller.
- [ ] [#12](https://github.com/Julesc013/disktest/issues/12) · Recover the historical attachments where available, sanitise and reconcile their claims with current rules. Original attachments remain unverified. Never copy an earlier verdict into the test oracle.
- [ ] [#6](https://github.com/Julesc013/disktest/issues/6) · Maintainer decision on licence terms and scope remains open.

## Completed work

[RC23 release](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.23) · [Source](https://github.com/Julesc013/disktest/commit/5df66f09d365156a9ed477f4ae1c5781af185b35) · [Previous queue with full history](https://github.com/Julesc013/disktest/blob/48564c2103b91da2d04dcef8edd47bfe0601afe4/TODO.md) · [Changelog](CHANGELOG.md) · [Engineering record](docs/WORK_0.9.0.md) · [Qualification](docs/0.9.0/QUALIFICATION-STATUS.md). Prior checkmarks apply to their original inputs only.

### Critical path to an RC14 trial

[Historical implementation and evidence](https://github.com/Julesc013/disktest/blob/48564c2103b91da2d04dcef8edd47bfe0601afe4/TODO.md#critical-path-to-an-rc14-trial).

### RC16 operator experience

See the [current interface contract](docs/0.9.0/rc14/WORKSHOP.md#restart-interface).

### DiskTest 0.9 RC22 setup plan

See [offline distribution and setup](#offline-distribution-and-setup).

### DiskTest 0.9 RC23 setup plan

[Archived setup work](https://github.com/Julesc013/disktest/blob/48564c2103b91da2d04dcef8edd47bfe0601afe4/TODO.md#disktest-09-rc23-setup-plan).

### RC12 execution and acceptance

[Historical checks](https://github.com/Julesc013/disktest/blob/48564c2103b91da2d04dcef8edd47bfe0601afe4/TODO.md#rc12-execution-and-acceptance).
