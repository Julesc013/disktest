# DiskTest 0.9 work plan

## DiskTwin 0.5.0 · independent branch

- [x] DT5-1 · Re-derive geometry and SMART evidence, reject invalid active formats and separate controller and namespace scope.
- [x] DT5-2 · Recognise qualified SAT and CSI replies, capture baseline SMART JSON and account for malformed, missing and excluded pages.
- [x] DT5-3 · Isolate blocked selections and preserve verified siblings and recoverable staging when output fails.
- [x] DT5-4 · Check the installed command and recover missing locks or distinct application and provider payloads.
- [x] DT5-5 · Keep a permanent transcript and an optional one-line terminal footer with real counts and elapsed time.
- [x] DT5-6 · Bind the independent reviews, guest measurements, source rebuilds and publication receipt to one frozen source on the separate release branch. Preserve earlier assets and the main project’s Latest selection.

[DiskTwin 0.5.0](https://github.com/Julesc013/disktest/releases/tag/disktwin-v0.5.0) was published on 1 January 2027 AEDT from [23aeccf6](https://github.com/Julesc013/disktest/commit/23aeccf638835664de2c3b4644caa558b59295d7). The [qualification run](https://github.com/Julesc013/disktest/actions/runs/53123679855) and [branch repeat](https://github.com/Julesc013/disktest/actions/runs/53124102445) each passed on Python 3.10–3.14. Six Debian guests each verified 20 virtual targets. The [release workflow](https://github.com/Julesc013/disktest/actions/runs/53124508078) compared all five public downloads, rebuilt the three distributions and repeated 56 passing tests. DiskTest v0.8.5 remained Latest. See the [validation record](releases/disktwin/0.5.0/VALIDATION.json) for timings, adverse cases, independent review findings and hardware limits.

For 0.6, measure 1, 4, 8 and 16 drives on approved physical controllers and expand qualified adapter coverage from demonstrated gaps. Keep offline deployment and staged recovery in scope. Reconsider duration weighting only with representative data.

## DiskTwin 0.4.0 · independent branch

- [x] DT4-1 · Reproduce missing helper discovery, picker clutter, incomplete summaries and silent calls with anonymous controls. Keep device spacing, serialised routes and best-effort capture.
- [x] DT4-2 · Reconcile observations and journals, check moved indexes offline and distinguish inventory, native data and overall health.
- [x] DT4-3 · Build the same portable program, guided setup and universal source. Test independent offline maintenance and recovery without device access.
- [x] DT4-4 · Exercise the three distribution formats, simulated multi-target workloads and adverse cases. Bind publication to a separate reviewed source revision.

Release checks belong to the exact source revision and the separate publication workflow. Keep earlier releases and the repository Latest selection intact.

Scope is the standalone DiskTwin branch. The DiskTest queue below is unchanged.

## Next action

**30 December 2026 · Planning complete for the first engineering experiment. No replacement has been built or qualified.** From the [current handoff](docs/0.9.0/rc14/HANDOFF.md#restart-checkout), open one isolated work branch and commit the first failing B01 journey with B02 and B03 adverse controls. Exercise the real entry point against disposable test media. Start with every transport. The first deliverable is a verified ordinary order from a typed device name to a readable assessment.

[Source tree and functions](docs/ARCHITECTURE.md) · [Decisions](docs/0.9.0/rc14/DECISIONS.md#restart-decisions) · [Procedure](docs/0.9.0/rc14/PROCEDURE.md#restart-procedure) · [Control flow](docs/0.9.0/rc14/ENGINE.md#restart-control-flow) · [Operator experience](docs/0.9.0/rc14/WORKSHOP.md#restart-interface) · [Paired examples](docs/0.9.0/rc14/ACCEPTANCE.md#restart-examples) · [Product stages](docs/ROADMAP.md#development-sequence)

The [owner choices](docs/0.9.0/rc14/DECISIONS.md#owner-decisions-during-planning) control missing health, early assessment, separate layout steps, long Skip, site exceptions and concurrent file testing.

Use a clean application tree on the work branch. Preserve RC13 and RC23 for evidence, all tags, public assets, private workshop records and unrelated work. No old controller imports, migrating preferences or running two engines. Do not delete an installation or initialise a disk to begin development. All times below are engineering estimates. There is no release date or implied device authorisation.

## Physical station recovery

**Why the first test crosses the whole program.** RC21 filtered out rows before display. RC22 recovered visibility but still stopped selected drives. The RC23 field order passed selection and approval and stopped at the first execution baseline without confirmed long-pass bytes. Other attempts explicitly reported disappearing process descriptors. A synthetic reproduction showed that an unrelated missing descriptor could block progress. The exact cause of the approved order was lost. Do not infer that the descriptor explained every failure or that zero credited bytes proves zero effects.

- [ ] Keep a sanitised 0, 1, 8, 11 and 16+ device corpus. Vary attachment, address, available health, mount, protected ancestry, moving tasks and competing actors independently. Include the older virtual-mount and zero-reported-size observation failures, a healthy HDD, an SSD with no vendor spare page and a working target beside an unreadable one.
- [ ] Compare the old and new journeys at launch, identity, inspection, decision, Start, first actual transfer, last confirmed extent, closeout, fresh final health and delivery. Capture the first divergence and time spent there. A direct name must never depend on completing a menu scan.
- [ ] Give missing information a name, source, scope and consequence. Preserve the native failure and current action in diagnostics. No global “all hidden”, opaque “scan incomplete”, generic lost binding without the failed check or port-count question.

## Implementation and verification

**First 12 hours, proposed budget.** Each row produces a reviewable commit and a small adverse example. Finish the working journey before adding breadth. When a slice overruns, preserve the first failing case, record what demonstrably works and move optional work later. Never remove identity, settlement, consent or byte checks to meet the time estimate.

| Elapsed | Work and case | Evidence required before moving on |
| --- | --- | --- |
| 0–1 h | W14-01/03 · B01–B03 | Freeze the input, inspect workflows and capture the first divergence at normal entry. Commit the written oracle, failing case, opposite control and offline fixtures. |
| 1–2 h | W14-01/03 · B01–B05 | Read one name, resolve identity and live use, open diagnostics, inspect each transport and apply the pre-order decision. A protected typed disk yields inspection only. An unrelated bad disk cannot prevent this. |
| 2–3 h | W14-01/02/06 · B04–B06/B12 | Quality Order, brand, one combined policy and health decision, permitted exceptions, optional transcript, editable preview, Start and refusal. Verify that correction or hot replacement cancels old consent. |
| 3–5 h | W14-04/05 · B01/B07/B11 | Run the actual helper against guarded nonzero temporary files. Reach a real sample, persistence, independent comparison, full transfer, final health, assessment and retained output. Inject short success and failed flush. |
| 5–6.5 h | W14-04/05 · B09–B11 | Use PTYs and real child processes for Ctrl+C, Resume, ordinary Skip, both long Skips, End and delayed settlement. Check every health boundary, retry, uncertain range and result. |
| 6.5–8 h | W14-03/04 · B04/B08 | Exercise listed unmounts and separately skippable partition creation, filesystem exercise and independent cleanup on isolated media. Prove a file round trip across a full unmount, scoped flush, partial creation, busy volume, no implicit discard and unmet return state. |
| 8–9.5 h | W14-02/06/07 · B05/B12/B14 | Compare source and PYZ offline in a clean Linux guest with synthetic devices, launch from an ordinary account and check actual privilege handoff, useful missing-tool errors and evidence delivery. |
| 9.5–11 h | W14-04/05/07 · B01–B14 | Repeat the complete journey with the integrated operations. Check ten jobs continuing during an eleventh stalled flush, changing aliases, host faults, adverse health, confirmed media failure, denied writes, interruption and final report. Measure delays, memory, native calls and application size. |
| 11–12 h | W14-08 · A29–A32 | Inspect the resulting diff, update the operator guide and qualification record, remove dead replacement paths and identify remaining blockers. Provide the exact next reproduction. A demo, a guest result and a release are distinct. |

**If the budget expires.** Deliver the smallest demonstrably working source snapshot, typed journey, exact observed limitations and the first failing regression on the work branch. If packaging or a guest was unavailable, say so. No automatic promotion to a candidate. Leave the last released application available.

### RC24 first proof and replacement decision

The next candidate number remains provisional. Compare the actual application and built archive at the same source revision. The [new acceptance examples](docs/0.9.0/rc14/ACCEPTANCE.md#restart-examples) have priority over inherited expected outputs. Retain a former routine only if it is easier to explain than a fresh version, fits its single owner and passes paired independent tests. Preserve the old case intent even when its expected action changes. No wholesale test import, mandatory line count, new release framework or long-lived dual path.

## Field evidence and stable 0.9

- [ ] After independent software review and explicit trial approval, reproduce from the exact downloadable package on a dedicated station with an identified disposable target. Confirm no unrelated device effects. Record first and last transferred bytes, flush, relevant comparisons, exact ranges, final health, final layout, job outcome and operator review. Preserve private native evidence separately.
- [ ] Repeat across representative real controllers, media and shared or restricted paths. Prove simultaneous jobs, a confirmed adverse case, an interrupted job and a technician who did not develop the program. Publish only the evidence scope actually achieved. No physical success is inferred from a transport label or simulated response.
- [ ] Reconcile [physical qualification](docs/PHYSICAL_QUALIFICATION.md), [support statements](docs/SUPPORT_MATRIX.md) and [stable acceptance](docs/0.9.0/STABLE-ACCEPTANCE.md) against the new product. Keep A32 open until actual operator, company and physical acceptance.

## Release governance and scope

Use the smallest relevant tests while developing. Keep commit messages specific to observed problems and effects. Capture positive and negative results at the exact input. Review automatic workflows before touching version files. Before a prerelease, use one exact reviewed build with [independent decisions](AGENTS.md#independent-review-for-every-non-stable-release), verify the delivered files and document omissions. Seek separate release authorisation. Stable retains full verification. This plan authorises no publication.

## Later work

### Operator experience after the station repair

- [ ] After direct journeys are proven, inventory recurring decisions, implement the [keyboard table](docs/0.9.0/rc14/WORKSHOP.md#later-table) and execute B15. Keep typed inspection and a permanent line-oriented fallback. Introduce shared palette, optional verbosity filters and carefully tested progress styling separately. The same commands, evidence and grades must survive a renderer swap.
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
