# DiskTest 0.9 work plan

## Next action

**31 December 2026 · Implementation in progress on `dev`.** [Approved starting tree](https://github.com/Julesc013/disktest/commit/775277289acd55e12d0ddec7057c9cb503d3c00e). Use `direct/` until cutover. [Failing witness](https://github.com/Julesc013/disktest/commit/158f693690be3276c76ea4f091ce7e35ac105d4d) and [first disposable journey](https://github.com/Julesc013/disktest/commit/a84f1a8c84f3dc178e0f9f2769043d51be908f2b). All nineteen attachment fixtures now enter the real command runner on bounded regular files. Protected counterparts do not prepare. Linux acquisition, health, control and guest testing remain open. The owner authorised the next prerelease subject to review. Existing physical and stable acceptance remain open.

**First complete guest.** [f8c0940e](https://github.com/Julesc013/disktest/commit/f8c0940e232f820312a56b5dc9e64ea67dd026ce) passed [the offline guest](https://github.com/Julesc013/disktest/actions/runs/52766632898/job/163320574622). Both source and PYZ reached inspection, active boot protection, declined Start, ext4 file comparison after remount, cleanup and final assessment. Verified a 512-sector 160 MiB zero order and a 4K-sector 160 MiB read order. Health unavailable in both cases. Preserve this witness at cutover. No hardware result follows from it.

[Source tree and functions](docs/ARCHITECTURE.md) · [Decisions](docs/0.9.0/rc14/DECISIONS.md#restart-decisions) · [Procedure](docs/0.9.0/rc14/PROCEDURE.md#restart-procedure) · [Control flow](docs/0.9.0/rc14/ENGINE.md#restart-control-flow) · [Operator experience](docs/0.9.0/rc14/WORKSHOP.md#restart-interface) · [Paired examples](docs/0.9.0/rc14/ACCEPTANCE.md#restart-examples) · [Product stages](docs/ROADMAP.md#development-sequence)

The [owner choices](docs/0.9.0/rc14/DECISIONS.md#owner-decisions-during-planning) control missing health, early assessment, separate layout steps, long Skip, site exceptions and concurrent file testing. [Final refinements](docs/0.9.0/rc14/ACCEPTANCE.md#additional-paired-checks-from-the-final-review) cover physical ordering, hidden devices, mounted approval, GPT, ext4 and the shared transcript.

Use only the clean `direct/` application tree on the work branch. Preserve RC13 and RC23 for evidence, all tags, public assets, private workshop records and unrelated work. No old controller imports, migrating preferences or running two engines. Do not delete an installation or initialise a disk to begin development. All times below are engineering estimates. There is no release date or implied device authorisation.

### Minimum working path

1. Prove one full order against an independent disposable medium before adding interface conveniences. Fix the first unexpected transition. Require an otherwise identical refusal case for the same boundary.
2. Establish exact byte accounting, settlement, missing-health disclosures and one retained human record. Preserve the same order when replacing an observation source or renderer. Test failures and control races before parallelism.
3. Complete the GPT and ext4 guest exercise and independent cleanup with actual child binding and syscall evidence. Build only the new package. Use a disconnected guest and test isolation with a deliberately stalled job.
4. Leave the last coherent commit, first unsatisfied case and command after each session. A completed engineering experiment can be useful without a release. The next candidate remains a separate decision.

## Physical station recovery

**Why the first test crosses the whole program.** RC21 filtered out rows before display. RC22 recovered visibility but still stopped selected drives. The RC23 field order passed selection and approval and stopped at the first execution baseline without confirmed long-pass bytes. Other attempts explicitly reported disappearing process descriptors. A synthetic reproduction showed that an unrelated missing descriptor could block progress. The exact cause of the approved order was lost. Do not infer that the descriptor explained every failure or that zero credited bytes proves zero effects.

- [ ] Keep a sanitised 0, 1, 8, 11 and 16+ device corpus. Vary attachment, address, available health, mount, protected ancestry, moving tasks and competing actors independently. Include the older virtual-mount and zero-reported-size observation failures, a healthy HDD, an SSD with no vendor spare page and a working target beside an unreadable one.
- [ ] Compare the old and new journeys at launch, identity, inspection, decision, Start, first actual transfer, last confirmed extent, closeout, fresh final health and delivery. Capture the first divergence and time spent there. A direct name must never depend on completing a menu scan.
- [ ] Give missing information a name, source, scope and consequence. Preserve the native failure and current action in diagnostics. No global “all hidden”, opaque “scan incomplete”, generic lost binding without the failed check or port-count question.

## Implementation and verification

**First 12 hours, proposed budget.** Each row produces a reviewable commit and a small adverse example. Finish the working journey before adding breadth. When a slice overruns, preserve the first failing case, record what demonstrably works and move optional work later. Never remove identity, settlement, consent or byte checks to meet the time estimate.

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

The next candidate number remains provisional. Compare the actual application and built archive at the same source revision. The [new acceptance examples](docs/0.9.0/rc14/ACCEPTANCE.md#restart-examples) have priority over inherited expected outputs. Retain a former routine only if it is easier to explain than a fresh version, fits its single owner and passes paired independent tests. Preserve the old case intent even when its expected action changes. No wholesale test import, mandatory line count, new release framework or long-lived dual path.

## Field evidence and stable 0.9

- [ ] After independent software review and explicit trial approval, reproduce from the exact downloadable package on a dedicated station with an identified disposable target. Confirm no unrelated device effects. Record first and last transferred bytes, flush, relevant comparisons, exact ranges, final health, final layout, job outcome and operator review. Preserve private native evidence separately.
- [ ] Repeat across representative real controllers, media and shared or restricted paths. Prove simultaneous jobs, a confirmed adverse case, an interrupted job and a technician who did not develop the program. Publish only the evidence scope actually achieved. No physical success is inferred from a transport label or simulated response.
- [ ] Reconcile [physical qualification](docs/PHYSICAL_QUALIFICATION.md), [support statements](docs/SUPPORT_MATRIX.md) and [stable acceptance](docs/0.9.0/STABLE-ACCEPTANCE.md) against the new product. Keep A32 open until actual operator, company and physical acceptance.

## Release governance and scope

Use the smallest relevant tests while developing. Keep commit messages specific to observed problems and effects. Capture positive and negative results at the exact input. Review automatic workflows before touching version files. Before a prerelease, use one exact reviewed build with [independent decisions](AGENTS.md#independent-review-for-every-non-stable-release), verify the delivered files and document omissions. Seek separate release authorisation. Stable retains full verification. This plan authorises no publication.

## Later work

### Operator experience after the station repair

- [ ] After direct journeys are proven, inventory recurring decisions, implement the [keyboard table](docs/0.9.0/rc14/WORKSHOP.md#later-table) and execute B15. Keep typed inspection and a permanent line-oriented fallback. Introduce independent optional field settings and progress styling only when needed. Basic colour, aligned headings and a shared command transcript are part of 0.9. The same commands, evidence and grades must survive a renderer swap.
- [ ] Add validated workshop settings, destination profiles, more health evidence, optional self-tests, explicit full Verify, configurable discard, timed and multiple passes, interruption recovery and optional new transfer methods only with a concrete acceptance example. Ordinary block transport support starts in 0.9. No new method may grant itself permission.
- [ ] Keep device metadata replay independent from media capture. Preserve protocol structure and stable pseudonyms. Exercise synthetic all-zero media alongside nonzero and failing controls. Keep specialist array formats, alternate platforms and cross-process continuation outside unsupported claims.

### Offline distribution and setup

- [ ] Keep local direct use independent of setup. Extend source and PYZ to extracted full ZIP, source archives and conventional wheel. Maintain a single canonical runtime identity for equivalent payloads. Permit local builds and modified source. No mandatory network, account, installer, separately supplied checksum or embedded publisher record.
- [ ] Revisit the [installation design](docs/0.9.0/rc14/ENGINE.md#installation-and-activation) and [setup examples](docs/0.9.0/rc14/ACCEPTANCE.md#setup-acceptance) only after the core works. User, system, movable and custom scopes. Optional online provenance, honest verification states, explicit setup policy overrides and scripts. Setup cannot grant device access. No legacy migration obligation.
- [ ] Separate maintenance from runtime. Stage locally, check the new copy, switch one activation record, retain a known-good rollback, preserve modifications and test failures at every boundary. Include independent setup update, repair, recovery, relocation, safe removal and true net cleanup accounting. Keep configuration and reports separate. Test offline, restricted temporary directories, concurrency, interrupted activation and actual generated packages.

## alsblk 2.3

The independent Adaptive LSBLK branch starts at [dev a2602c50](https://github.com/Julesc013/disktest/commit/a2602c50735a11074514f1d37e85ca91d3be3890). Leave DiskTest development and the 2.0.0 archive intact. [Release contract](CONTRIBUTING.md#alsblk-release-contract).

- [x] Reproduce 2.0 output in a six-row PTY with 18 synthetic disks. The redirect/snapshot control passes. Live writes into the primary buffer and fails the temporary-screen assertion.
- [x] Keep live frames entirely in an alternate screen. Clip bottom rows, react to resize without querying, restore terminal state and print just one complete fresh snapshot on Ctrl+C. Bound the last collection and identify any stale fallback.
- [x] Keep native arguments and plain layouts. Fix text cuts and width churn, add bold names, optional accents and short arrival highlights. Preserve original config and aliases.
- [x] Deliver the 2.1 Python file and two-member setup ZIP. No automatic shell aliases.

[Guide and migration](docs/alsblk/README.md) · [Release checks](docs/alsblk/README.md#reproduce-the-software-checks) · [Branch qualification](https://github.com/Julesc013/disktest/actions/workflows/alsblk.yml?query=branch%3Aalsblk)

The 2.1 live contract supersedes the earlier scrolling proposal. Use the alternate screen, clip the bottom and return a full terminal snapshot on Ctrl+C. The only publication route is a separately reviewed, qualified push with a validation record. Preserve the repository latest pointer.

| Train | Scope | Gate |
| --- | --- | --- |
| 2.1.x | Small, reproduced regressions only | Add a failing witness and adverse control. Rerun compatibility and delivery. Preserve previous assets. |
| 2.2.0 | One offline installation and recovery path for the standalone file, executable ZIP and extracted shell entry. | Preserve native arguments and presentation. Qualify both published assets independently and preserve DiskTest latest. |
| 2.3.0-rc.2 | [Reviewed candidate](https://github.com/Julesc013/disktest/tree/f7dfd556686f82ea7065d43be8d141d0047f1f26). Short options, upgrade without removal, exact repair of either selection and clearer backend errors. | Rebuild 2.1 and 2.2 against published digests. Exercise continuity, old spellings, alias use, adverse cases, recovery and presentation before independent review. |
| 2.3.0 | [Stable downloads](https://github.com/Julesc013/disktest/releases/tag/alsblk-v2.3.0) with the same actions and options through Python, ZIP and the extracted shell entry. | Verify 2.1, 2.2 and both candidate upgrades. Preserve earlier assets and the DiskTest latest pointer. |
| 2.3.x | Reproduced regressions, migration fixes and new native option conflicts. | Retain command compatibility. Require a failing witness and a passing control. No new defaults. |
| 2.4 | If clipping limits real work, add opt-in keyboard navigation for tall live inventories. | Keep default clipping and parent context. Exercise hotplug, resizing without queries, signal cleanup and one complete final snapshot. |
| 2.5 | Investigate transient backend errors and repeated work with large trees. | Require a reproducible field case and measured benefit. Keep data age visible, retries bounded and the final query deadline unchanged. |
| Later 2.x | Consider named display presets, accessibility and distribution packaging independently. | Preserve the 38 defaults, plain redirection, manual aliases and offline file. Require demonstrated demand and resolve licence scope before redistribution. |
| 3.0 and later | Reserve incompatible CLI retirement, storage redesign or a rewrite for a demonstrated need. | Audit actual old spellings first. Require a migration, downgrade and recovery story, measurable improvement and a preserved 2.x oracle. |

- [x] Freeze 2.1 routing and presentation. Add positive and adverse tests before implementation on `work/alsblk-2.2.0`.
- [x] Add explicit `--auto-setup` actions, preview and JSON output. Keep one active copy and one rollback behind a verified relative link. Protect edits and recover interrupted changes.
- [x] Build the same program into both downloads, retain shell compatibility and exercise isolated scopes. Defer a curated source download and packaging until [licence scope](https://github.com/Julesc013/disktest/issues/6) is decided.
- [x] Publish [Adaptive LSBLK 2.2.0](https://github.com/Julesc013/disktest/releases/tag/alsblk-v2.2.0) after [independent runtime and delivery reviews](docs/alsblk/validation-2.2.0.json). The [release workflow](https://github.com/Julesc013/disktest/actions/runs/52940979458) verified both public downloads and preserved DiskTest `v0.8.5` as latest.

### 2.3 maintenance review

Start from [the first candidate](https://github.com/Julesc013/disktest/commit/2101d8892e2f17dd6fb77d736c164c3e443169d0) on the existing work branch. Keep the public 2.2 files, 2.1 migration path and DiskTest companion intact. Review software only in disposable prefixes.

- [x] Reproduce missing rollback files and misleading setup diagnostics. Add explicit repair of the recorded selections from verified local bytes without choosing another release. Keep refusal of edited files, unknown providers, ambiguous scopes and pending transactions.
- [x] Use one setup action list for validation and help. Preserve exact native routing and old spellings. Give operators a clear preview, the correct recovery action and a way to distinguish a locally unchanged file from a search for updates.
- [x] Fix confirmed backend diagnostic loss with synthetic trials. Keep default presentation, inventory collection and native passthrough stable.
- [x] Make live explanations use the actual width and column budget. [Terminal cases](https://github.com/Julesc013/disktest/commit/28dfbdf7404a62a49558f3c88874ac44ff651462) cover a request wider than the screen and zero margin at and below the screen width. Flush each warning and completed explanation before the next poll, including on [Python 3.8 with redirected stderr](https://github.com/Julesc013/disktest/commit/89474f69a79e86026e36a664e2ab9dd3c2736a22).
- [x] Compare [DiskTest RC26](https://github.com/Julesc013/disktest/tree/84d76f3728125efba4ba36d6e048916af98c0fa4/source/disktest_setup) and [DiskTwin 0.4](https://github.com/Julesc013/disktest/blob/5c1118cc237ee9df574ce10907044b194c6a2253/source/disktwin/setup.py). Run the three independent installers in disposable homes. Keep the [standalone design](CONTRIBUTING.md#alsblk-release-contract). Check [repair and retry](https://github.com/Julesc013/disktest/commit/3b668582a68bd677c13d3d9b734b4cc8f018efae) and [backend continuity](https://github.com/Julesc013/disktest/commit/27abe4447349802c4d173e8745ad133e754abe19) before the new freeze.
- [x] Extend the shell bridge to expose the existing Python maintenance actions. Keep the short forms compatible and document which commands apply immediately.

### Beyond 2.3

- [ ] For 2.4, first reproduce a real need to inspect clipped rows. Prototype opt-in scrolling with arrows, Page Up, Page Down, Home and End. Keep the header fixed, preserve the selected device across reorder and resize, handle removals, restore terminal input on every exit and leave one full snapshot on Ctrl+C. No device operations. Test tree folding separately. A global sort could break parent context.
- [ ] For 2.5, measure device discovery, parsing and terminal paint separately on small and large fixtures. Bring isolated reproducible fixes forward. Keep retries for transient errors conditional on a reliable classification, an explicit age indicator, no overlapping queries and the existing final deadline. Never silently turn malformed data, loss of permission or a required field failure into a successful inventory.
- [ ] Consider separate setup source only if it measurably improves independent testing without breaking loose checkout copies. Reconsider a launcher, version pinning, independent setup updates or network acquisition only for a demonstrated need. Packages must retain their own uninstall authority.

### 2.3 implementation order

Start from [039edb9](https://github.com/Julesc013/disktest/commit/039edb9c27d77e93b011e1f1860b91287a60a36b) on `work/alsblk-2.3.0`. Qualify the final version on `alsblk` under the [publication rules](CONTRIBUTING.md#alsblk-release-contract). Later milestones depend on demonstrated needs.

- [x] Lock in the native boundary with passing and failing examples. Keep `--help`, `--version`, `--width` and `--tree` native in first position. Add exact `--setup`, `--about`, `--usage`, `--check`, `--plan`, `--probe`, `--self-test` and `--native`. Retain `--auto`, `--live` and every existing `--auto-*` route. Support unambiguous adaptive presentation options directly.
- [x] Reuse the offline installer for explicit `upgrade` from new media. Require an existing copy. Preserve 2.2 receipts, reject unknown or modified predecessors and handle the verified 2.1 link with explicit consent, rollback and interrupted recovery. Preserve 2.0 and manual installations.
- [x] Profile the old code. Remove redundant work and share dispatch and setup decisions. Retain byte-equivalent inventory output, configuration, colour, terminal and native behaviour. Compare small and large synthetic inputs with the pinned baseline.
- [x] Exercise both downloads, the shell shim, old and new arguments, user and isolated system scopes, paired failures and recovery. Keep qualification read-only. [Mixed-version trial and hosted checks](https://github.com/Julesc013/disktest/actions/runs/52989995661).
- [x] Reproduce the first review findings. Test hard stops before each payload rename, interrupted recovery after either system result and ASCII command output with non-ASCII paths. Recheck the revised bytes independently.
- [x] Prepare the approved stable version and exercise candidate-to-stable upgrades. Publish only with two independent approvals and deterministic builds bound to the exact qualifying run in the validation record.

- [ ] Compare common setup scenarios with DiskTwin 0.6 and DiskTest 0.9 using disposable prefixes. Keep product-specific files, receipts and rollback policies independent. Share test cases first. Revisit a shared implementation only if identical behaviour and a repeat maintenance burden justify it.
- [ ] Consider a package-manager recipe under the name `alsblk` after release. Install the executable directly, declare Python and util-linux dependencies and leave shell aliases to users.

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
