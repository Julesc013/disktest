# DiskTest 0.9 RC14 implementation handoff

Read [AGENTS.md](../../../AGENTS.md) and [the root queue](../../../TODO.md) on current `dev`. The queue owns the order and status of every job. This page explains how to resume, reproduce the evidence and check a completed change. The [findings](REVIEW.md), [decisions](DECISIONS.md), [engine contracts](ENGINE.md#integration-decisions-after-the-restart-review) and [acceptance cases](ACCEPTANCE.md) are in the same checkout.

**Development input, 24 December 2026.** The launcher uses the single `source/disktest` package. Keep the controller archive and release authority separate from this application.

## Current checkpoint and next integration

**24 December · Real kernel checks.** Reproduce the [guest workflow](https://github.com/Julesc013/disktest/blob/dev/.github/workflows/guest.yml) from a tracked checkout. Use the exact archive permissions and both container commands there. The [launcher](https://github.com/Julesc013/disktest/blob/dev/tools/guest/boot.sh) runs a private initramfs without host drives, shared folders or network. Never run guest scripts on the host. Keep both read-only controls. A VirtIO disk must lack a direct SAS route. A stock emulated SAS disk must retain all five live identity observations yet stay out of the picker because the target port differs. The state drive must be excluded as both mounted and in use for records. Check both original image digests after shutdown. Reproduce port and VPD decisions locally with `python3 -B -m unittest tests.engine.test_sat_order tests.engine.test_linux_station tests.engine.test_station_picker tests.engine.test_discovery tests.engine.test_sas_link tests.engine.test_sas_wire tests.engine.test_native_order tests.engine.test_sas_protection`.

**24 December · Full Verify in a separate guest.** The [isolated order](https://github.com/Julesc013/disktest/blob/dev/tools/guest/verify.py) requires a dedicated VM identity. It first requires rejection of the stock port. Only the test process supplies a synthetic target-port observation and firmware activity and health responses. Retain real inquiry, VPD, capacity, ownership, Linux direct transfers, persistence, partition changes, grading and checked export. Compare the entire file after power down to an independent generator. A clean result here still needs independent controller and firmware qualification. The [access regression](../../../tests/engine/test_received_partitions.py) must preserve the original numbers and last confirmed child view on contradictory evidence.

The [installed workflow](https://github.com/Julesc013/disktest/blob/dev/tools/guest/terminal.py) adds another boot with a real technician account, a foreground terminal and a system install. Only the guest harness calls the internal supervised entry point. Require denial of competing opens at approval and review and verify the user report against administrator evidence. Keep these VM fixtures out of every operator archive. Include `python3 -B -m tests.engine.measure_recording` in the [storage comparison](BENCH.md#what-gets-written-during-a-long-verify).

**24 December · Held orders and terminal loss.** Reproduce [8d754894](https://github.com/Julesc013/disktest/tree/8d754894ec781ea0ec16cecb950cc95f5cca08e8) or its successor in a clean Linux checkout as an ordinary user. Run `python3 -B -m unittest tests.engine.test_sat tests.engine.test_sat_order tests.engine.test_device_access tests.engine.test_operator_files tests.engine.test_held_terminals tests.engine.test_station_picker`. Follow with `python3 -IB tests/engine/measure_held_orders.py` and `python3 -IB tests/engine/measure_held_terminals.py`. These require real private files, PTYs and process groups. The disk and controller are substituted. The public launcher cannot perform destructive testing. Follow the [queue](../../../TODO.md#next-action) for the remaining virtual kernel, transport and delivery work. Do not grant release credit from an interpreter pass or a decoded historical log.

**24 December · Operator fields, site rules and received partitions.** Start from [cb1dc0f2](https://github.com/Julesc013/disktest/tree/cb1dc0f22763b261fcf3d34f2a9b7aad1b34fdc5) or its successor. Run `python3 -B -m unittest tests.engine.test_operator_fields tests.engine.test_settings_menu tests.engine.test_site_rules tests.engine.test_station_picker tests.engine.test_received_partitions tests.engine.test_linux_station tests.engine.test_block_counters`. Compare the [order defaults](../../../source/disktest/README.md#order-and-brand-defaults), [policy contract](PROCEDURE.md#one-policy-resolver) and [current provider](PROCEDURE.md#current-direct-sas-development-route) with the queue. Use the held order and substituted kernel throughout. A replacement trial does not qualify partition creation or external exclusion.

**24 December · Operator and write boundaries.** Read [the results and limits](../../WORK_0.9.0.md#24-december-2026-aedt--operator-input-and-write-custody). Run `python3 -B -m unittest tests.engine.test_action_meter tests.engine.test_progress_layout tests.engine.test_prompt_contract tests.engine.test_settings_menu tests.engine.test_write_overlap tests.engine.test_block_counters tests.engine.test_sas_writes` and `python3 -IB tests/engine/measure_terminals.py`. Keep the foreground test attached to its own pseudoterminal. Use a private home and the disposable providers. Independent opens and injected media changes exercise different failure paths. A lost order's incomplete report must pass only the incomplete verification path. Continue with the ownership and delivery items in [the queue](../../../TODO.md#next-action).

**23 December · Capacity, review and delivery.** Start with the [size sweep](BENCH.md#capacity-and-settlement) and [measurements](../../WORK_0.9.0.md#23-december-2026-aedt--capacity-and-delivery). Run `python3 -B -m unittest tests.engine.test_capacity tests.engine.test_activity_scale tests.engine.test_sas_writes tests.engine.test_progress_layout tests.engine.test_transfer_receipts tests.engine.test_application_receipt` from a clean checkout. Reproduce the multi-request failure independently of the aligned end and one-byte-short journal controls. The file change check applies to simulated regular files only. Rechecking timestamps does not establish exclusive physical access.

Use [the complete receipt download](../../../CONTRIBUTING.md#run-the-software-suite) for a single development run. Include both control artifacts alongside the interpreter and Linux lanes. The application matrix carries those controls and both installed predecessor histories into candidate assembly. The older workflow remains a separate prerequisite with retired scenario consumers. Reconcile each requirement before replacing those consumers. Keep the public hardware path closed until continuous exclusion, complete procedure evidence and independent release review are established.

**23 December · Request sizes and late review.** From an ordinary account run `python3 -B -m unittest tests.engine.test_requests tests.engine.test_block_counters tests.engine.test_sas_writes tests.engine.test_station_picker tests.engine.test_application_receipt`. Use [the measurement commands](BENCH.md#request-size-and-recovery) for actual large transfers. The [hosted workflow](https://github.com/Julesc013/disktest/blob/1afde8624652e43edcabc82d49a8fa40ee2f1d38/.github/workflows/workshop.yml) retains separate utility, provider and recovery files. The application receipts now include the Linux interpreter in each invocation digest. Rebuild the exact same revision when reconciling the receipts.

The [latest review](../../WORK_0.9.0.md#23-december-2026-aedt--request-size-and-late-review) requires two different controls. Change only the drive count after a settled PASS and expect withdrawal at review. Then model a change invisible to both the drive and host. The second case demonstrates the remaining ownership gap. Do not promote the direct provider until it prevents that competing access. An isolated local download rehearsal cannot certify the candidate publisher.

Start with the [direct station results](../../WORK_0.9.0.md#23-december-2026-aedt--direct-sas-station-and-evidence-recovery) and [current queue](../../../TODO.md#next-action). From a clean tree run `python3 -B -m unittest tests.engine.test_station_picker tests.engine.test_linux_station tests.engine.test_evidence_growth tests.engine.test_direct_diagnostic tests.engine.test_operator_account tests.engine.test_collect`. Continue with the full suite. Use synthetic proc, sysfs, endpoint and command observations only. No operator-supplied qualification is needed to develop the candidate.

**Command control and late withdrawal.** Run `python3 -B -m unittest tests.engine.test_inflight tests.engine.test_live_interrupt tests.engine.test_direct_diagnostic tests.engine.test_native_record tests.engine.test_review_controls tests.engine.test_self_test_controls`. Compare a withdrawn intent to an uncertain submission and a newly mounted target. Prove final layout and fresh health when authority survives. Exercise the visible helper with and without shared file table proof. Measure time to acknowledge a control separately from time to settle the actual command.

**23 December, W14-01–08.** Reproduce the [overnight behaviour](PROCEDURE.md#what-runs-until-morning) and [keyboard workflow](WORKSHOP.md#keyboard-and-approval-contract) from a clean frozen tree. Run `python3 -B -m unittest tests.engine.test_order_menu tests.engine.test_overnight_routes tests.engine.test_native_order tests.engine.test_workflow tests.engine.test_direct_order tests.engine.test_streaming tests.engine.test_portable_trial tests.engine.test_resolution_history tests.engine.test_review_boundary tests.engine.test_rehearsal`. Verify the four distributions on ordinary disk-backed temporary storage and tmpfs. Keep scripted exhaustion separate from live observation. Test late conflict after a quiet preview, unconfirmed evidence, EOF, Ctrl+C, reopen and all eight standard descriptor combinations. The same operator workflow now accepts a held Linux order in a substituted host test. The physical CLI and the production owner remain unavailable. See [Next action](../../../TODO.md#next-action).

**22 December, W14-05–07.** Inspect [settings, migration and installation scope](../../../source/disktest/README.md#settings-and-private-output). Run `python3 -B -m unittest tests.engine.test_install_locations tests.engine.test_defaults tests.engine.test_progress_layout tests.engine.test_streaming` in a disposable account. Recheck `python3 -B -m tests.engine.measure_install` and `python3 -B -m tests.engine.measure_delivery` on clean tracked source. Preserve the distinction between a managed portable tree and loose read-only distribution files. A reported byte marker has no settlement authority.

**22 December, W14-03–06.** [Updated operator and storage checks](../../WORK_0.9.0.md#22-december-2026-aedt--terminal-and-storage-recheck) cover four selectable levels, per-operation command summaries, permanent progress rows, activity observations, verified archives and pinned output directories. Run `python3 -B -m tests.engine.measure_archives` on Linux for isolated pressure checks. The direct SAS transport remains image-only. Next connect the same output checks to the real host observation boundary. Physical qualification follows a released candidate.

**Earlier on 22 December, W14-05/06.** The [scrolling console and private debug archive](../../../source/disktest/README.md#scrolling-console-and-automatic-diagnostics) are in the application. See [capture, crash and timing checks](../../WORK_0.9.0.md#22-december-2026-aedt--scrolling-console-and-verified-archives). Use a disposable home for automated runs. Exercise both a colour TTY and redirected output. Help, version and report verification remain read-only. The full-screen idea is deferred. Keep the next production-provider work focused on one verified path through discovery, preview, ownership, effects and final evidence.

Start with [TODO.md](../../../TODO.md) and the [active guide](../../../source/disktest/README.md). Review [the current tests](../../../tests/engine), [the engine](ENGINE.md) and [the measurements](../../WORK_0.9.0.md). The operator entry and managed formats now share one authored package. Verify both the negative inventory boundary and disposable end-to-end execution after changes.

```sh
python3 -IBS run.py --version
python3 -IBS run.py --fixture sas-direct-pi2 --scripted verify --tail-sample --report
python3 -IBS run.py --fixture sas-direct-ssd --scripted read --report
python3 -IB -m unittest discover -s tests/engine -t . -p 'test_workshop*.py' -v
python3 -B -m tests.engine.measure_workshop
python3 -B -m tests.engine.measure_requests
```

Do not infer physical capability from an inventory row or a fictional pass. The next integration must connect a held live attachment to complete observed protocol and health capabilities before review. Keep unhandled protections and unknown ownership explicit. Never substitute the simulated exclusion, idle or spare responses in a real route. Physical workshop acceptance follows a separately authorised RC and precedes stable release.

### Provider boundaries

Trace [observation](../../../source/disktest/inventory.py), [selection](../../../source/disktest/discovery.py), [holding the selected scope](../../../source/disktest/linux_owner.py) and [order acquisition](../../../source/disktest/sas_order.py) separately. `acquire` accepts only an image transport. `acquire_native` uses the Linux owner and requires a live exclusion lease before opening the selected disk. It accepts no image, alternate host or caller-supplied command transport. The [native entry tests](../../../tests/engine/test_native_order.py) replace the kernel boundary with fictional observations and an ordinary file. The internal [station](../../../source/disktest/linux_station.py) now holds the generic device and observes activity and the peer at dispatch. The [workshop foreground](../../../source/disktest/workshop.py) is exercised through kernel substitutions. The public entry has no physical path. Next prove exclusion across submission and completion, including transient independent clients, and connect the narrow device owner to the ordinary operator process. Never allow the application to turn a user preference into device authority.

A live order that exhausts its approved health methods can reconsider them on the existing observation schedule. Keep unknown effects, changed attachments, explicit skips and active firmware separate. A fixed script can finish when it has exhausted its observations. The [overnight cases](../../../tests/engine/test_overnight_routes.py) and [nested order cases](../../../tests/engine/test_route_isolation.py) exercise these differences.

## Verify a slice

Run from the appropriate root. The first command covers the model. The four reference checks exercise examples and an independent file harness. Use a second supported interpreter where available. The worker and journal checks use temporary files and up to sixteen worker processes.

```sh
python3 -IB -m unittest discover -s tests/engine -t . -v
python3 -IB docs/0.9.0/rc14/cases/check_ranges.py
python3 -IB docs/0.9.0/rc14/cases/check_journeys.py
python3 -IB docs/0.9.0/rc14/cases/check_controls.py
python3 -IB docs/0.9.0/rc14/cases/check_workers.py
python3 -IB docs/0.9.0/rc14/cases/compare_journals.py
python3 -IB tests/engine/measure_sessions.py
python3 -IB tests/engine/measure_sessions.py --supervised
python3 -IB tests/engine/measure_orders.py
python3 -IB tests/engine/measure_direct.py
python3 -IB tests/engine/measure_diagnostic.py
python3 -IB tests/engine/measure_terminals.py
python3 -IB tests/engine/measure_install.py
python3 -IB tests/engine/measure_delivery.py
python3 -IB run.py --scripted verify
python3 -IB run.py --scripted verify --report
python3 -IB run.py --fixture hpe-ssd --scripted read --report
python3 -IB run.py --fixture sas-direct-ssd-extended --scripted verify --short-test --tail-sample --report
python3 -IB tools/check_rc14_lineage.py
PYTHONPATH=source:tools:tests python3 -B -m unittest test_rc10_delivery test_rc11_delivery test_rc5_validation_lanes
```

Use the [historical driver](REVIEW.md#reproduce-without-a-drive) only for its frozen inputs. Never make a historical defect the success condition. Follow the actor, actual launches, effect ranges, synced prefix, next wake, current assessment and operator explanation to the end. A matching method label alone cannot demonstrate safe execution.

Follow the [remote checkpoint protocol](../rc10/CHECKPOINTS.md) with current work IDs. Commit the paired failing witness first, then a focused fix, then the verified result. Record the W14 unit, cases, evidence, exclusions and first remaining difference. Confirm remote SHAs after each push. Integrate passing slices into current `dev` after reconciling intervening commits. Update the [same queue](../../../TODO.md) at integration. Use actual Git history to identify the latest checkpoint.

## Cutover and delivery

W14-07 and W14-08 use the [release controls](../../../CONTRIBUTING.md#releases). These are technical references for those jobs.

- [Predecessor policy](../../../tools/validation_lanes.py) now binds the RC13 comparison to `f57a36cc15bc15c604267685e5ee5c15dfbd0603`. The [archived tree](../rc13/receipts/archive-f57a36cc/check_archive.txt) SHA-256 was independently reproduced as `f6ca21b31de9905a65ad7ba48b4f3beedeb300a19d86a3424751474ce7994462`. Preserve prior input rejection checks. Distinguish the installed predecessor and verify the new lifecycle and settings schema before cutover. The failed archive supplies no qualification credit.
- Review [discovery](../../../tools/source_metadata.py), [packaging](../../../tools/build_release.py), [receipt assembly](../../../tools/assemble_validation.py), [CI](https://github.com/Julesc013/disktest/blob/dev/.github/workflows/ci.yml), version triggers, installer ownership, launcher and legacy layout assumptions. The switch to `source/disktest` is complete on dev. Keep the [active verification](https://github.com/Julesc013/disktest/blob/dev/.github/workflows/workshop.yml) distinct from archived acceptance and publication. Finish migrating the remaining release assertions before offering the candidate. Do not import the archived code to satisfy an old test.
- Independently rebuild installer ZIP, portable pyz, wheel and source tar.zst. Verify actual PATH winners, clean and managed installations, upgrade, rollback and removal under both user and administrator scope. Exercise Bash, dash, Zsh and fish, supported interpreters and Linux userspaces. Keep booted platforms and physical results separate. Verify companion isolation and unchanged historical bytes.
- [Readiness](../../../tools/release_readiness.py) uses the [existing register](../rc5/RELEASE-READINESS.json). Bind independent review records and hashes for G1–G9 to the frozen source. Recheck every adverse finding, seal only the register, then run exact-source verification and publication preflight. The [candidate workflow](https://github.com/Julesc013/disktest/blob/dev/.github/workflows/candidate.yml) is a publication path. No rehearsal on a release branch.
- G10 checks the new tag and source, prerelease flag, unchanged latest stable and all seven downloads including delivery manifest, validation and checksums. Preserve public receipts. A material correction requires a new candidate. [A32 and G11](../STABLE-ACCEPTANCE.md) are separate from software publication. Use [the companion contract](../../../CONTRIBUTING.md#adaptive-lsblk-release-contract) for any future coordinated stable release.
