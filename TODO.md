# DiskTest work plan

## Next action

**RC26 implementation · 1 January 2027 AEDT.** [DiskTest RC25](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.25) is the published direct candidate. [0.8.5](https://github.com/Julesc013/disktest/releases/tag/v0.8.5) remains stable. Two reported SSD trials reached early assessment. Neither demonstrated a full long read. Three HDD Zero records are expected on return to the station. Their contents and outcomes are unknown.

**Field reproductions committed.** On current `dev` use the [checkout commands](docs/0.9.0/rc14/HANDOFF.md#restart-checkout). Run the paired field reproductions in `tests/engine/test_workshop_journey.py` and `tests/engine/test_procedure.py`. Use invented inputs. Run `python3 -B -m unittest tests.engine.test_workshop_journey tests.engine.test_procedure -v`. Next verify the installed orders in the offline guest and run adverse controls on the installation transaction. [Field checks](https://github.com/Julesc013/disktest/actions/runs/52992420991) passed on 371f70fe. Preserve the typed direct order throughout.

[Release boundaries](docs/ROADMAP.md#development-sequence) · [Design rules](AGENTS.md#keep-the-direct-order-simple) · [Source map](docs/ARCHITECTURE.md#function-map) · [Owner decisions](docs/0.9.0/rc14/DECISIONS.md#restart-decisions) · [Examples](docs/0.9.0/rc14/ACCEPTANCE.md#restart-examples)

## Implementation and verification

The dates below assume a Friday to Monday window in Melbourne. Use the day numbers if access changes. These are priorities and exit criteria. The sequence authorises neither publication nor operation on a physical device.

| Day | Main work | Evidence before moving on |
| --- | --- | --- |
| 1 · Fri 1 January 2027 | Reproduce field findings, fix intake and observation, check retry and output. Begin the setup router and local package inventory. | Both permitted and refused journeys, failure at each effect boundary, working source and PYZ. Setup help works with a broken application import. |
| 2 · Sat 2 January | Complete the offline lifecycle, including a safe way out of every mutation. Keep the order engine untouched by installation work. | Clean disconnected guest, three local versions, all three media, actual installed launch, rollback, repair, recovery and removal. No required sibling or network. |
| 3 · Sun 3 January | Integrate the smallest reviewed changes. Run the full software matrix, qualify the actual artifacts, update guides and prepare RC26. | Independent decisions on the exact frozen input, then separate release authority and public download checks. Record any open gap. Never announce an incomplete setup as complete. |
| 4 · Mon 4 January | Review the three existing Zero jobs before scheduling any repeat. Compare against the intended candidate and close only the remaining physical cases. | Evidence per order, effect of any revision change, station findings, owner decision. RC27 or later only for a demonstrated correction or missing release requirement. |

If time is short, defer optional online selection, styling, repository consolidation and additional procedures first. Keep the complete offline lifecycle in RC26 scope. Keep a runnable development checkpoint if qualification is incomplete. No blanket waiver and no new installer or procedure just to meet a date.

## Physical station recovery

- [x] **W14-01/03 · B01–06.** Replay both ordinary launches, the interrupted SAS read and the NVMe End with invented identities. Show non-admin readiness before order questions, preserve inspection, handle E and Edit, and reprompt unknown input. Test default No, EOF, denial, explicit Start and edit invalidation. Never implicitly elevate.
- [x] **W14-03/05 · B02–06, B11.** Separate attachment, protocol, medium and unit identity. Combine health evidence independently of page order. Retain disputes and scope. Exercise an unavailable swap entry, an unrelated missing neighbour and a target-backed swapfile. Scope a failure where possible. Unresolved live use blocks effects.
- [x] **W14-04/05 · B07–11, B13.** Preserve interruptible capped backoff pending a new workshop decision. Trace zero progress, retry wake-up, delayed settlement, invalid helper, Skip during work and backoff, End, cleanup and final observation. Check exact settled offsets and return conditions. Separate operator omissions, dependency blocks, failed attempts and an incomplete delivery. Protect an unaffected peer.
- [x] **W14-02/06 · B12.** Make the existing transcript easier to scan. Name the session location at entry and close, show the operation and result, record interruption cause and final delivery or loss. Follow the [diagnostic design](docs/ARCHITECTURE.md#extending-the-evidence-without-another-logger) and [field controls](docs/0.9.0/rc14/ACCEPTANCE.md#rc26-field-controls). Keep diagnostic evidence independent and off target. Prove identical decisions and a readable plain log across widths, colour and export failure.

## Offline distribution and setup

- [x] **W14-06/07 · B14, S05–07 and S14–16.** Route maintenance before application imports. Build one product from equivalent local inputs into a self-contained PYZ, runnable setup ZIP and standalone source ZIP. Prove dry run, no installation by default, no sibling, no mandatory hash and zero attempted network access.
- [ ] **W14-07 · S01–04 and S08–13.** Inspect, plan, confirm, revalidate, stage, activate and verify. Test user, system, movable and custom scopes. Include status, compare, verification, repair, update, setup-only maintenance, pins, rollback, recovery, measured cleanup and uninstall. Exercise interrupted changes, modified installs, active locks and independent ownership.
- [ ] **W14-06/07/08 · B12–14, S17–20.** Run scoped delivery checks from generated downloads and a Git-free checkout. Exercise the exact installed entry with synthetic media in a disconnected guest. Retain the direct path after a broken installation. Execute [setup cases](docs/0.9.0/rc14/ACCEPTANCE.md#setup-acceptance) against [the installation design](docs/0.9.0/rc14/ENGINE.md#installation-and-activation). Record changed scope explicitly.

## Field evidence and stable 0.9

- [ ] **W14-08 · A29–32.** Reconcile [operator guidance](docs/README.md), [support matrix](docs/SUPPORT_MATRIX.md), [station evaluation](docs/PHYSICAL_QUALIFICATION.md) and [stable obligations](docs/0.9.0/STABLE-ACCEPTANCE.md) before freeze. Separate software simulation, candidate evidence, deployment and operator acceptance. Keep untested combinations explicit.
- [ ] **Day four.** Use the [per-order checklist](docs/PHYSICAL_QUALIFICATION.md#review-existing-zero-orders-before-another-run). Index each private journal separately. Compare command returns, settled bytes, scoped flush, cleanup, latest health, timestamps, outstanding work, grade, order and delivery with independent evidence. Identify the exact input and any change that makes earlier observations insufficient. Preserve missing, incomplete and adverse cases. No raw identities or logs in Git.
- [ ] **Round one.** With local approval start on one independently identified disposable target using the downloaded candidate. Check inspect, decline and unchanged state before Start. Test outstanding representative HDD and SSD paths, installed entry, isolation, controls, adverse cases and operator understanding. Reuse earlier evidence only with a documented impact decision.
- [ ] **Round two if required.** Correct the first divergence with an opposite case. Rebuild, repeat affected trials and run full stable verification. Check the existing real 12-hour and 63-hour observation requirements, forward-version rehearsal, disposition of older package and settings assumptions, and all open G11/A32 findings. Do not extend writes on a finished drive to fill a time window. A date, three successful logs or a passing CI run cannot close those obligations.

## Release governance and scope

- [ ] **W14-08.** Use [the publication rules](CONTRIBUTING.md#releases). Reopen independent G1–G9 review on each new candidate input. Verify actual downloaded assets at G10. Keep owner authority and physical acceptance separate. Stable requires full qualification and its own approval.
- [ ] **Repository transition.** First remove unintended publication side effects with tested replacements. Then integrate current companion sources on `dev` in separate reviewed changes. Check both product-only and aggregate inputs. Proposed cutover at stable 0.9 avoids reverting the default source to DiskTest 0.8.5 in the interim. Confirm this timing before changing `main`. Follow [source and release ownership](CONTRIBUTING.md#source-and-release-ownership). No whole-branch promotion of unrelated experiments.

## Later work

### Operator experience after the station repair

- [ ] **0.10 Beta 1 · B15.** Optional [keyboard table](docs/0.9.0/rc14/WORKSHOP.md#later-table), with the typed path permanent. Remove the expected B15 skip in tests and CI together when the executable case passes.
- [ ] **0.10 Beta 2.** Test accessible presentation, optional fields and validated site settings. Decide whether a stable 0.10 adds value. Use the [roadmap](docs/ROADMAP.md#optional-work-after-the-direct-path) for possible new methods and cross-process recovery. No default workload changes.

### Independent companions

- [ ] **DiskTwin 0.4.** Prove tool lookup and consistent interpretation of bare and absolute helper paths. Reconcile shared probes with per-device journals, partial captures, retries, verification and independent setup. Keep historical readers and private captures separate.
- [ ] **Adaptive LSBLK 2.2.** Start from released 2.1.0. Preserve the frozen 2.0.0 archive, native argument and live-terminal behaviour. Exercise independent setup, scope conflicts, aliases and removal. See the [product contract](CONTRIBUTING.md#adaptive-lsblk-release-contract).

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
