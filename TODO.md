# DiskTest work plan

## Next action

**RC27 proposal · 2 January 2027 AEDT.** [RC26 is published](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.26) and its [public downloads](docs/0.9.0/QUALIFICATION-STATUS.md#rc26-public-downloads) have been checked. Keep the [RC26 direct order](https://github.com/Julesc013/disktest/tree/54b0ff2f84d6f84e448dd512ce0fa3e187f64df6) as the reference. [DiskTest 0.8.5](https://github.com/Julesc013/disktest/releases/tag/v0.8.5) remains stable. The two reported SSD runs ended early. The three HDD Zero outcomes are unknown until their records are reviewed. No hardware authorization follows from this plan.

**Start here.** Read the [launcher and publication trials](docs/WORK_0.9.0.md#2-january-2027--launcher-and-publication-trials), [partition, interruption and terminal findings](docs/WORK_0.9.0.md#2-january-2027--partition-interrupt-and-terminal-checks), [inline picker and command review](docs/WORK_0.9.0.md#1-january-2027--inline-picker-and-command-review), [operator contract](docs/0.9.0/rc14/WORKSHOP.md#later-table) and [paired checks](docs/0.9.0/rc14/ACCEPTANCE.md#rc27-proposed-comparison). Start a short work branch from current dev. Run `python3 -IB -m unittest discover -s tools/measure -p test_picker.py -v` and `python3 -IB -m unittest discover -s tests/engine -t . -v`. The experiment tests rendering only. B15 stays open as the sole expected engine skip. Keep the new register open. No RC27 publication is authorised.

[Release boundaries](docs/ROADMAP.md#development-sequence) · [Design rules](AGENTS.md#keep-the-direct-order-simple) · [Source map](docs/ARCHITECTURE.md#function-map) · [Owner decisions](docs/0.9.0/rc14/DECISIONS.md#restart-decisions) · [Examples](docs/0.9.0/rc14/ACCEPTANCE.md#restart-examples)

## Implementation and verification

### RC27 in small, reversible changes

**Sequence.** Check field evidence, fix B08 and B09–13 first, then deliver the smallest usable B15 from typed input through isolated downloads. Add arrows, retained output and review edits in separate increments. Rehearse the [publication route](#release-governance-and-scope) early. Keep [launcher placement](#offline-distribution-and-setup) separate from changing the order, the package inventory for the picker and the release branch. Decide inclusion before freezing the candidate. Keep the direct path available throughout.

- [ ] **W14-01/03/05 · Field evidence first.** If private journals have arrived, run the [read-only review](docs/PHYSICAL_QUALIFICATION.md#review-existing-zero-orders-before-another-run). Commit a synthetic reproduction and its opposite case for the first new discrepancy. A material defect takes priority over the table. Keep direct trials possible while the interface is in development.
- [x] **W14-02/05 · Design experiment.** Record the new interactive default and H scope. Compare inline output, terminal and journal bursts, command results, Another and a combined product tree. Only synthetic inputs go in the repository.
- [ ] **W14-03/04 · B08 · First reproducible divergence.** After removal simulate one observation of the original child followed by absence. Pair with an actual replacement child, persistent presence and failed reread. Implement [target-local convergence](docs/0.9.0/rc14/PROCEDURE.md#waiting-and-retrying). No repeated destructive calls or delay on a ready target. Prove the outcome in a disposable guest before attributing the symptom to a station.
- [ ] **W14-04/05 · B09–13 · Interruption.** Extend control ownership around preparation, settlement and delivery. Test [the interruption matrix](docs/0.9.0/rc14/ENGINE.md#interrupt-ownership) with real signals, blocked helpers, input loss and process death. Preserve one explicit Skip. Distinguish retryable failure and unmet prerequisite from operator omission. Exercise simultaneous independent sessions and refuse a duplicate target.

- [ ] **W14-02/03 · B01–06, B15.** Commit paired entry tests first. With no device at a capable terminal the picker opens. With a positional name or `--device` a failing snapshot reader is never called. Preserve `--inspect`. Test the [19 observations](tests/engine/fixtures/menu.json), protected H rows, a broken peer, stale reuse, aliases and no eligible devices. Use one read-only inventory on entry or Refresh. No per-row health or process scan. Measure 0, 1, 8, 11, 16 and larger populations.
- [ ] **W14-02/06 · Selection.** Implement number, name, inspection and fallback before arrows. Show `C Change drive` before Start. Preserve A as an alias. Keep one approved order per process. Bind snapshot identity to fresh resolution. On removal or replacement invalidate the selection. Compare approved plan, bytes and evidence to a typed request in all three downloads. Follow the [interaction contract](docs/0.9.0/rc14/WORKSHOP.md#first-implementation-slice).
- [ ] **W14-02/05 · Input and presentation.** Add a bounded terminal reader, arrows and visible focus only where supported. Keep a plain route. Check partial sequences, resize, narrow and Unicode screens, redirection, cancellation, Ctrl+C, paste isolation, exact restoration and transcript parity. Patch owned rows only. Test 0–48 devices over prior output. Use exact byte counts plus appropriate SI or IEC labels. Compare proposed compact, standard and spacious displays and plain human logs against one guest transcript. Preserve the last menu and settled progress in scrollback. Show incomplete status and outstanding bytes before grade. Test output bursts and slow sinks. Share navigation only between matching choices.
- [ ] **W14-01/02 · Review.** Make the procedure itself the [review surface](docs/0.9.0/rc14/WORKSHOP.md#inline-procedure-review). Edit order fields, export and Read or Zero in place. Reuse terminal mechanics and keep destructive approval independent. Test policy and override invalidation, changed device and fresh default-No consent. Avoid additional prompts on the straight path. Keep saved defaults and alternative procedures out of the first slice.
- [ ] **W14-06/07/08 · Delivered behaviour.** Rehearse a new module in the product inventory, upgrade from RC26 using trusted new media, invoke the new feature, verify rollback and test recovery. Replace the B15 placeholder and both skip allowances together only with passing built-entry and guest evidence. Require fresh independent decisions and explicit release approval.

## Physical station recovery

[RC26 field and software evidence](docs/0.9.0/QUALIFICATION-STATUS.md#rc26-software-review) · [Completed recovery work at the release input](https://github.com/Julesc013/disktest/blob/54b0ff2f84d6f84e448dd512ce0fa3e187f64df6/TODO.md#physical-station-recovery). The next open station actions are below.

## Offline distribution and setup

[RC26 delivery work](https://github.com/Julesc013/disktest/blob/54b0ff2f84d6f84e448dd512ce0fa3e187f64df6/TODO.md#offline-distribution-and-setup) · [Installation guide](docs/INSTALLATION.md) · [Setup design decision](docs/ARCHITECTURE.md#why-setup-stays-separate). Preserve the product-owned provider and the independent runnable PYZ. Test every future inventory change against the older provider. Keep the frozen installer and companion coverage separate from the new application entry.

- [x] **W14-06 · S07 · Source layout.** Place DiskTest setup in [the product directory](source/disktest/setup/). Preserve the installed launcher, private archive package and receipt format. Check [old media, interrupted changes and sibling removal](docs/WORK_0.9.0.md#2-january-2027--setup-source-layout).
- [ ] **Adaptive LSBLK 2.3.x.** Reproduce regressions before changing the standalone file. Keep short shell commands compatible and document their immediate effect. Track any reproducible live exit timeout separately. Gate packaging and optional navigation on their own evidence.
- [ ] **DiskTwin 0.6.** Keep the assembled download and separate source module. Test a real 0.5 upgrade, provider-only update and rollback, damaged selections, missing siblings and removal alongside both other products. Verify identical capture behaviour with a synthetic input before shipping any maintenance change.
- [ ] **W14-06 · S07, S14 · Launcher placement proposal.** Reproduce the [four layouts](docs/WORK_0.9.0.md#2-january-2027--launcher-and-publication-trials) with the actual candidate inventory. Prefer [`source/disktest/launcher.py`](docs/ARCHITECTURE.md#launcher-proposal-for-rc27) and keep the installed script and private setup import stable. Test the real checkout, source ZIP, PYZ, setup ZIP and guest. Retire the old authored path in the same change. No second launcher or required reinstall. Leave the existing layout if it is the only proven route for an urgent field fix.
- [ ] **W14-06/07 · S04, S07, S09–11, S19 · Version changes.** Test an old reader refusing an unknown inventory before mutation, then run the incoming media’s own setup, exercise the actual new feature and roll back. Rehearse changed and missing commands, an older damaged app with newer setup, shared damage, recovery twice, removal and the real system scope in a disposable guest. Give a precise matching-media remedy for incompatible inputs. Before stable, repeat the comparison from a fresh 0.9 prefix with a version-only update and a new module. Test both PATH orders when using a second prefix. Validate [the failure controls](docs/0.9.0/rc14/ACCEPTANCE.md#rc27-field-and-interface-additions) alongside the two version checks.
- [ ] **Common tests.** Move a repeated disposable-prefix or download check into test support when two products can use it unchanged. Keep product-specific expected results. Review shared shipped code only after concrete duplicate fixes demonstrate the same rule and each release can still run alone.

## Field evidence and stable 0.9

- [x] **W14-08 · A29–32 guidance.** Reconcile [operator guidance](docs/README.md), [support matrix](docs/SUPPORT_MATRIX.md), [station evaluation](docs/PHYSICAL_QUALIFICATION.md) and [stable obligations](docs/0.9.0/STABLE-ACCEPTANCE.md) before freeze. Separate software simulation, candidate evidence, deployment and operator acceptance. Keep untested combinations explicit.
- [ ] **On return to the station.** Use the [per-order checklist](docs/PHYSICAL_QUALIFICATION.md#review-existing-zero-orders-before-another-run). Index each private journal separately. Compare command returns, settled bytes, scoped flush, cleanup, latest health, timestamps, outstanding work, grade, order and delivery with independent evidence. Identify the exact input and any change that makes earlier observations insufficient. Preserve missing, incomplete and adverse cases. No raw identities or logs in Git.
- [ ] **First authorised trial.** With local approval start on one independently identified disposable target using the downloaded candidate. Check inspect, decline and unchanged state before Start. Test outstanding representative HDD and SSD paths, installed entry, isolation, controls, adverse cases and operator understanding. Reuse earlier evidence only with a documented impact decision.
- [ ] **Repeat affected trials.** Correct the first divergence with an opposite case. Rebuild, repeat affected trials and run full stable verification. Check the existing real 12-hour and 63-hour observation requirements, forward-version rehearsal, disposition of older package and settings assumptions, and all open G11/A32 findings. Do not extend writes on a finished drive to fill a time window. A date, three successful logs or a passing CI run cannot close those obligations.

## Release governance and scope

- [x] **W14-08 · S20 · RC26.** [Independent public delivery](docs/0.9.0/rc5/receipts/rc26/G10.txt) completed for this candidate.
- [ ] **W14-08 · S20 · First failing release cases.** Reproduce [both mismatches](docs/WORK_0.9.0.md#2-january-2027--launcher-and-publication-trials) with no publishing credentials. In the offline packaging job run `python3 -IB -m unittest discover -s tests -p test_product_publication_090.py -v` plus exact RC27 and stable inputs. Exercise branch selection, candidate and stable flags, title, assets, required reviews, existing tags, retries and wrong-channel refusal. Keep release notes and versions consistent across entry probes, runnable formats, checksums and workflow tests.
- [ ] **W14-08 · S20 · Next candidate.** Use the [release rules](CONTRIBUTING.md#releases). Propose the existing shared default `release/disktest-0.9.0-rc.27` for the frozen candidate, leaving `main` for stable work. Confirm the route before promotion. Use [one branch decision](tools/publish_release.py) for preparation, explicit dispatch and publication. Derive filenames and channel from the tested version and preserve historical exceptions. Reject an ordinary push, version edit, old marker or stale branch head as release authority. Reopen independent G1–G9 review on the frozen candidate. Obtain explicit release authority, independently check public downloads at G10 and return the actual candidate for [field evaluation](#field-evidence-and-stable-09).
- [ ] **W14-08 · Stable packaging.** Replace the retired builder in the active stable route with the tested direct formats and matching validation inputs. Retain historical tools for historical evidence. Exercise a distinct local `0.9.0` and a forward dry build before freeze. Check all five [G11 components](docs/0.9.0/STABLE-ACCEPTANCE.md) and a missing-component refusal. Confirm the stable publication design, explicit authority and latest-release behaviour before touching `main`.
- [ ] **Repository transition.** First remove unintended publication side effects with tested replacements. Then integrate current companion sources on `dev` in separate reviewed changes. Check both product-only and aggregate inputs. Proposed cutover at stable 0.9 avoids reverting the default source to DiskTest 0.8.5 in the interim. Confirm this timing before changing `main`. Follow [source and release ownership](CONTRIBUTING.md#source-and-release-ownership). No whole-branch promotion of unrelated experiments.

## Later work

### After the RC27 comparison

- [ ] **Owner decisions before stable.** Confirm the [supported release boundary](docs/0.9.0/STABLE-ACCEPTANCE.md#proposed-09-boundary), site policy, supported station combinations, operator pilot, retained records and distribution scope. No blanket acceptance or automatic upgrade from old layouts. A new installation never inherits drive authority.
- [ ] **RC28 only if needed.** Isolate any failing path, complete operator trials and document scope. Consider limited presentation preferences after repeat demand. Defer unqualified optional changes instead of tying them to a station fix.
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
