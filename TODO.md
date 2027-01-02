# DiskTest work plan

## Next action

**[RC28](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.28) · 3 January 2027 AEDT.** Published for supervised evaluation. [Verified downloads and limitations](docs/0.9.0/QUALIFICATION-STATUS.md#rc28-public-downloads). [0.8.5](https://github.com/Julesc013/disktest/releases/tag/v0.8.5) remains the stable DiskTest release.

**Start here.** [Review the three private HDD Zero records](docs/PHYSICAL_QUALIFICATION.md#review-existing-zero-orders-before-another-run) by actual version and confirmed coverage. All three outcomes remain unknown. With station approval, compare the downloaded RC28 picker and named inspection on one disposable target, decline Start and verify unchanged contents and mounts. Then follow the [physical plan](docs/PHYSICAL_QUALIFICATION.md#suggested-first-cases). Record the first disagreement before changing the procedure. No stable or companion release is authorised.

[Release boundaries](docs/ROADMAP.md#development-sequence) · [Design rules](AGENTS.md#keep-the-direct-order-simple) · [Source map](docs/ARCHITECTURE.md#function-map) · [Owner decisions](docs/0.9.0/rc14/DECISIONS.md#restart-decisions) · [Examples](docs/0.9.0/rc14/ACCEPTANCE.md#restart-examples)

## Implementation and verification

### RC28 controller and test log checks

- [x] **W14-02/05/06/07 · B02/B03/B15.** [Controller grouping, selection controls, use checks and 80-column logs](docs/WORK_0.9.0.md#3-january-2027--rc28-implementation) exercised on source and packages. Check mounted, protected and multi-controller rows against station wiring before accepting physical coverage.

### RC27 in small, reversible changes

- [x] **W14-03/04 · B08–13.** [Control and settlement](docs/0.9.0/rc14/ENGINE.md#interrupt-ownership) include preparation. Wait for the observed child to retire, reject a replacement, preserve confirmed offsets and avoid extra sleeps on successful steps.
- [x] **W14-02/03/05 · B01–06, B15.** [Default interactive entry](docs/0.9.0/rc14/WORKSHOP.md#later-table), direct bypass, hidden inspection, identity binding, ordinary data mounts, terminal restoration and retained progress. [Paired tests](tests/engine/README.md) cover synthetic populations and real terminal handling.
- [x] **W14-01/02 · Review.** [Edit the plan](docs/SETTINGS_AND_POLICY.md) before an explicit default-No Start. Keep a single active order. Invalidate stale exceptions on revisions and preserve inspection-only intent.
- [x] **W14-06/07 · Delivery.** Use a single product package in the loose, installed and portable forms. Verify picker choices and independently checked effects in the offline guest. See the published decision below.

## Physical station recovery

[RC26 field and software evidence](docs/0.9.0/QUALIFICATION-STATUS.md#rc26-software-review) · [Completed recovery work at the release input](https://github.com/Julesc013/disktest/blob/54b0ff2f84d6f84e448dd512ce0fa3e187f64df6/TODO.md#physical-station-recovery). The next open station actions are below.

## Offline distribution and setup

[Setup 2.0 guide](docs/INSTALLATION.md) · [Why each product owns setup](docs/ARCHITECTURE.md#why-setup-stays-separate). DiskTest requires a fresh prefix or an already removed predecessor. No pre-RC27 upgrade. Retain tests for refusing old state intact. Verify compatible upgrades, independent provider changes, relocation, repair, interrupted changes, rollback and uninstall on clean prefixes.

- [ ] **Adaptive LSBLK 2.3.x.** Reproduce regressions before changing the standalone file. Keep short shell commands compatible and document their immediate effect. Track any reproducible live exit timeout separately. Gate packaging and optional navigation on their own evidence.
- [ ] **DiskTwin 0.6.** Keep the assembled download and separate source module. Test a real 0.5 upgrade, provider-only update and rollback, damaged selections, missing siblings and removal alongside both other products. Verify identical capture behaviour with a synthetic input before shipping any maintenance change.
- [x] **W14-06/07 · S04, S07, S09–11, S14, S19.** The [launcher](source/disktest/launcher.py) is packaged with its product. No top-level entry module or compatibility mapping.

- [ ] **Common tests.** Move a repeated disposable-prefix or download check into test support when two products can use it unchanged. Keep product-specific expected results. Review shared shipped code only after concrete duplicate fixes demonstrate the same rule and each release can still run alone.

## Field evidence and stable 0.9

- [x] **W14-08 · A29–32 guidance.** Reconcile [operator guidance](docs/README.md), [support matrix](docs/SUPPORT_MATRIX.md), [station evaluation](docs/PHYSICAL_QUALIFICATION.md) and [stable obligations](docs/0.9.0/STABLE-ACCEPTANCE.md) before freeze. Separate software simulation, candidate evidence, deployment and operator acceptance. Keep untested combinations explicit.
- [ ] **On return to the station.** Use the [per-order checklist](docs/PHYSICAL_QUALIFICATION.md#review-existing-zero-orders-before-another-run). Index each private journal separately. Compare command returns, settled bytes, scoped flush, cleanup, latest health, timestamps, outstanding work, grade, order and delivery with independent evidence. Identify the exact input and any change that makes earlier observations insufficient. Preserve missing, incomplete and adverse cases. No raw identities or logs in Git.
- [ ] **First authorised trial.** With local approval start on one independently identified disposable target using the downloaded candidate. Check inspect, decline and unchanged state before Start. Test outstanding representative HDD and SSD paths, installed entry, isolation, controls, adverse cases and operator understanding. Reuse earlier evidence only with a documented impact decision.
- [ ] **Repeat affected trials.** Correct the first divergence with an opposite case. Rebuild, repeat affected trials and run full stable verification. Check the existing real 12-hour and 63-hour observation requirements, forward-version rehearsal, disposition of older package and settings assumptions, and all open G11/A32 findings. Do not extend writes on a finished drive to fill a time window. A date, three successful logs or a passing CI run cannot close those obligations.

## Release governance and scope

- [x] **W14-08 · S20 · RC26.** [Independent public delivery](docs/0.9.0/rc5/receipts/rc26/G10.txt) completed for this candidate.
- [x] **W14-08 · S20 · Software route.** Exercise direct formats, tag and asset conflicts, wrong branches, repeat publication and stable preservation in a simulated service. Keep older paths for historical evidence.
- [x] **W14-08 · S20 · RC27.** [Independent G1–G9](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.27/docs/0.9.0/rc5/RELEASE-READINESS.json), [software and publication](https://github.com/Julesc013/disktest/actions/runs/53277187692) and [independent G10](docs/0.9.0/rc5/receipts/rc27/G10.txt) passed. The development register is open for a future input.
- [x] **W14-08 · S20 · RC28.** [Independent software decisions](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.28/docs/0.9.0/rc5/RELEASE-READINESS.json), [publication](https://github.com/Julesc013/disktest/actions/runs/53341442079) and [independent retrieval](docs/0.9.0/rc5/receipts/rc28/G10.txt).
- [ ] **Stable packaging.** Before stable, repeat with the real stable version, notes and G11 acceptance. Explicit dispatch on main requires separate approval.

- [ ] **Repository transition.** First remove unintended publication side effects with tested replacements. Then integrate current companion sources on `dev` in separate reviewed changes. Check both product-only and aggregate inputs. Proposed cutover at stable 0.9 avoids reverting the default source to DiskTest 0.8.5 in the interim. Confirm this timing before changing `main`. Follow [source and release ownership](CONTRIBUTING.md#source-and-release-ownership). No whole-branch promotion of unrelated experiments.

## Later work

### After the RC28 comparison

- [ ] **Owner decisions before stable.** Confirm the [supported release boundary](docs/0.9.0/STABLE-ACCEPTANCE.md#proposed-09-boundary), site policy, supported station combinations, operator pilot, retained records and distribution scope. No blanket acceptance or automatic upgrade from old layouts. A new installation never inherits drive authority.
- [ ] **RC29 only if needed.** Isolate any failing path, complete operator trials and document scope. Consider limited presentation preferences after repeat demand. Defer unqualified optional changes instead of tying them to a station fix.
- [ ] **Before stable.** Resolve the [G11 decisions](docs/0.9.0/STABLE-ACCEPTANCE.md) on the actual station, supported scenarios, packaging and acceptance. Retain earlier readers and resolve the pre-long health question with [paired evidence](docs/0.9.0/rc14/PROCEDURE.md#reviewing-the-order-before-a-new-default) before changing behaviour.
- [ ] **0.9.x through 1.0.** Keep 0.9 maintenance compatible. Select a new method or read-only recovery improvement only when justified. Decide whether an independent 0.10 adds value. Preserve [recovery boundaries](docs/0.9.0/rc14/ENGINE.md#recovery-boundaries) and test forward compatibility, deployment, rollback and unassisted use before 1.0.

### Independent companions

- [ ] **Source integration.** Recheck published versions and reviewed development heads. [DiskTwin 0.5.0](https://github.com/Julesc013/disktest/releases/tag/disktwin-v0.5.0) and [Adaptive LSBLK 2.3.0](https://github.com/Julesc013/disktest/releases/tag/alsblk-v2.3.0) are separately published. Check the [stable validation record](https://github.com/Julesc013/disktest/blob/alsblk-v2.3.0/docs/alsblk/validation-2.3.0.json) before bringing any ALSBLK source into this branch. Preserve the original 2.0.0 archive, replace the active-tree assumption in the verifier and port tests and builders by product. Repeat the [combined build trial](docs/WORK_0.9.0.md#1-january-2027--inline-picker-and-command-review).
- [ ] **Legacy dependencies.** Trace qualification and integration imports of the old installer before retiring any root files. Test single-product archives, common prefixes, aliases, PATH, removal order and the standalone source ZIP without siblings. Keep all three release decisions separate.
- [ ] **Independent delivery.** Keep three product-owned setups. Reuse a black-box check only after a second consumer, beginning with offline installation and removal in both orders. Exercise sibling damage, isolated and shared prefixes, and a checkout without Git. Prove that promoting one stable product cannot release a sibling or advance an RC to stable. Follow [source ownership](CONTRIBUTING.md#source-and-release-ownership).

## Open repository issues

- [ ] [#4](https://github.com/Julesc013/disktest/issues/4) · [Source, call path, observation counts and software cost](docs/PERFORMANCE.md#how-much-work-sits-between-a-name-and-a-test) recorded. Compare storage probes and command exit times on an approved station before changing the helper loop or making physical performance claims.
- [x] [#12](https://github.com/Julesc013/disktest/issues/12) · Recover both discussion transcripts and the text archive. [Reconcile earlier claims and check the structured evidence](docs/WORK_0.9.0.md#historical-log-archive-and-prior-requirements) without importing customer data or old verdicts.
- [x] W14-03/05 · [Reconstruct legacy I/O errors and geometry reports](docs/WORK_0.9.0.md#what-the-older-errors-mean) with invented devices and independent byte checks. Keep original device grades unknown.
- [ ] [#6](https://github.com/Julesc013/disktest/issues/6) · Maintainer decision on licence terms and scope remains open.

## Completed work

[RC24 and RC25 review history, original estimate and prior queue](https://github.com/Julesc013/disktest/blob/fe94c79c863d17a7993e0ec16ed2c2202032ec1e/TODO.md) · [Qualification record](docs/0.9.0/QUALIFICATION-STATUS.md) · [Engineering record](docs/WORK_0.9.0.md) · [Changelog](CHANGELOG.md). Prior checkmarks apply only to their own inputs.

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
