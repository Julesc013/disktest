# RC5 fixture matrix and remaining qualification

**Checkpoint:** 6 December 2026 (AEDT). This supplements, and does not replace, the [RC5 plan](PLAN.md), [work ledger](work-items.csv) and [fio strategy](FIO-AND-CAPABILITY-STRATEGY.md). The production launcher/runtime is unchanged by this fixture checkpoint. This is not an RC5 release or physical-drive qualification.

## Executable evidence and limits

| Collection | What is exercised | Qualification limits |
| --- | --- | --- |
| New curated discovery matrix | 57 individually named cases: 4 work-eligible after normal gates, 28 read-only, 25 inventory-only. Real discovery and planning code consumes fake commands, device numbers and proc/sys trees; the test blocks subprocesses and `os.open` calls for `/dev/` paths. | Two generic HDD/SSD identities, with deliberate signature, parent/child, active-use, namespace, ownership and geometry variations; no claim that an arbitrary host/bridge behaves identically. Work-eligible is not authorization. |
| New fio rejection matrix | 15 cases: 14 enforced, including a positive control and mixed-fault, transferred-byte, incomplete-evidence, interrupted, and unresolved-actor prohibitions; F19 is an explicit pending acceptance control. | Tests the current pure classifier only, not native execution or actual retry settlement. The F19 diagnostic is reconstructed from an anonymized receipt; its JSON body is invented. |
| Existing simulator | 43 reviewed scenarios are exercised through the synthetic CLI. Includes SATA/SAS/NVMe, HDD/SSD, 4Kn and atypical logical/physical geometry, protection, HP/HPE, EMC, SUN, USB, encryption, missing tools, hot drives, errors, identity change, cancellation and a synthetic async fallback. | Each is an example, not an exhaustive product/firmware or cross-product matrix; expected PASS is simulated software behavior, not a certification of real media. |
| Existing anonymized historical materials | 22 conditional drive-plan projections, five anonymized captured discovery responses, 22 scoped kernel observations and three conditional terminal-text assessments. | Historical observed facts and explicitly simulated bench assumptions must remain distinguishable. These are not 22 verified hardware passes and do not prove current device presence, ownership or continued condition. |
| Other existing tests | Older field fixtures and admission, identity, multi-namespace, race, command, recovery, output, packaging and PTY tests remain part of the repository suite. | Passing a software test does not validate unsupported protocols, distributions, kernels, devices or live operator behavior. |

Counts are not additive as a number of distinct real devices: catalogs overlap and the new discovery cases are fabricated variations. Nothing can enumerate every future drive or failure. Add a case when a new observation, compatibility condition or threat changes a safety or result decision.

The editable generator is `tools/generate_rc5_fixtures.py`; its checked-in output is `tests/fixtures/rc5/drive_and_fio_matrix.json`. Expectations are deliberately specified in the generator before execution, rather than inferred from a passing current run. Test behavior with:

```sh
python3 -B tools/generate_rc5_fixtures.py --check
PYTHONPATH=.:tests python3 -B -m unittest -v test_rc5_fixture_matrix
PYTHONPATH=.:tests python3 -B tests/test_rc5_fixture_matrix.py --audit-pending
PYTHONPATH=. python3 -B tools/validate_cli08.py --output-dir /tmp/disktest-cli-check
python3 -B tools/replay_field08.py --output /tmp/disktest-field-replay.json
python3 -B tests/run_suite_08.py --report-json /tmp/disktest-offline-suite.json
```

`--audit-pending` intentionally returns nonzero while the fio prefix defect remains open. It must become green when F19 is repaired, then that case must be moved into the enforced set; a permanently expected failure is not a release gate. Results in `/tmp` are local evidence, not automatically published qualification receipts. The historical planning validation receipt is scoped to its original planning-only tree; do not present it as a verification of this newer tree or weaken that check to make it green.

The [checkpoint summary](receipts/fixture-checkpoint.json) and linked compressed full receipts retain this session's actual evidence: 1,878 offline methods ran on Python 3.12.16, with no failures or errors and 13 native-fio-related skips; all 43 simulated CLI cases passed; the historical replay completed; and the F19 pending audit remained open. The full suite binds the runtime, test, tool and fixture bytes actually used. These are not evidence for the later RC5 implementation or a substitute for a green candidate pipeline. The historical planning-only checker now rejects this tree because it contains test and tool changes; run it on its original planning commit to reproduce that old checkpoint.

The 22-case standalone replay had a stale `dc` import after source decomposition. The repair imports the actual package modules, identifies the complete runtime source tree in its output, and retains the limited conditional scope. Its output is not a new observation. The full release/source gallery remains a separate gate.

## Safety decisions revealed or clarified

- **Partitions:** A fabricated unmounted partition with no recognized member signature remains eligible for a destructive plan after normal safeguards. Current review warns generically that existing partitions/data are erased; this fixture does not establish a separate target-specific detected-partition warning. RC5 must detect and plainly disclose observed partition/layout facts before an operator authorizes a relevant action, distinguish an unmounted partition from active or unknown use, and retest immediately before execution. Do not report the disk as empty simply because signatures are absent. Detection failure is unknown, not absence. The user must be able to understand exactly what will be erased and approve the bound target; an active/system/unknown hard hold must not be turned into a casual override.
- **F19:** A terminated `io_uring` read attempt may contain an initialization diagnostic before final JSON on stdout. For the reproduced pure pre-transfer condition, a bounded, fully checked final document and terminal actor state should permit one audited equivalent `psync` read. Generic permission denial, I/O/media faults, partial or contradictory output, unknown actor state, progress or any transfer do not qualify. The synthetic positive is an acceptance hypothesis based on the receipt; do not parse arbitrary mixed output leniently. Repeat native file-only controls after the fix.
- **HP/HPE:** The historical no-`dd` wording is unresolved in scope. Current default HPE workflow can include metadata and `fio` sample writes; other routes can expose explicit full-zero behavior. Do not claim a blanket no-write policy or authorize any disputed physical effect without explicit owner clarification. Model policy separately from evidence, and test both proposed interpretations before selecting one.
- **Unknown/limited observations:** Missing binaries, permissions, SMART/identify data, stale/contradictory topology or signatures must not be translated into safe, healthy, unused, complete, or an ordinary PASS. Whether a safe read-only path exists is a per-operation contract, never a blanket fallback.

## RC5 additions to the acceptance ledger

These fixture-oriented items refine existing WP03, WP04, WP05 and WP08; they are open unless a source-bound candidate receipt proves them.

| ID | Required work and observable closure |
| --- | --- |
| R5-FIX-01 | Finish target-specific partitions/layout/data warning and two-stage bound approval; test blank/partitioned/inactive member/mounted/OS/root/swap/unknown, plus changes between preview and execution. Keep hard holds and ordinary user cancel non-destructive. |
| R5-FIX-02 | Implement and enforce F19 without weakening any of the 14 positive/negative controls. Exercise supervisor, native file-only fio and `psync`/`dd` equivalence, process settlement and complete source-bound evidence. |
| R5-FIX-03 | Grow a declarative family/transport × sector geometry × protocol × safety × tool/version × fault matrix; document supported cells and explicit unknowns rather than generating every meaningless cross-product. Verify noninterference between attached drives and controls. |
| R5-FIX-04 | Add adversarial raw-output fixtures: missing, malformed, partial, truncated, invalid Unicode, non-UTF-8 bytes, fragmented streams, delayed/duplicated/out-of-order status, conflicting kernel/SMART/NVMe sources and ambiguous vendor fields. Preserve provenance and prevent falsely healthy or complete results. |
| R5-FIX-05 | Add modeled identity/ownership races: aliases/multipath, device number or serial reuse, namespace visibility, swapfiles, layered RAID/LVM/encryption, bridges, target hotplug, holder arrival, exclusive-open denial and process leaks. Prove no new effect after stale authority. |
| R5-FIX-06 | Model read and mutation errors independently: media EIO, write-protection, transport loss, short I/O, timeouts, crashes/interrupts, stalled/orphaned worker, full or failed log sink, thermal stops and incomplete cleanup. Verify honest verdict, original finding, partial coverage and custody. |
| R5-FIX-07 | Extend fixtures for ATA/SATA/PATA, SAS/SCSI, FC, NVMe namespaces, USB/enclosures, enterprise protection/sector sizes, 512e/4Kn, vendor variants, SSD/HDD and missing health telemetry. Label unsupported/unverified cells; never imply emulation qualifies the hardware. FC/shared ownership remains a hard hold absent an independently designed procedure. |
| R5-FIX-08 | Exercise display/log pairs and golden terminal fixtures in normal/verbose/debug/none, independent file levels, structured JSONL, full command bytes, controls, progress, resize, escape/Unicode safety and failure paths. Check sensitive data policy and lossless provenance; no duplicate records. |
| R5-FIX-09 | Capture install/portable/upgrade/rollback/uninstall/air-gapped and permission behavior for each actually delivered artifact. Build and run fresh source, wheel, sdist and zipapp; distinguish Python/source archive from an OS package and describe native dependencies honestly. |
| R5-FIX-10 | Freeze candidate-specific fixtures, source/test hashes, expected results, environment identities and evidence. Test Debian, Arch, Fedora, and RHEL/RHEL-derived plus a named rescue boot with truthful kernel/container limitations, all supported Python minors and prerelease lanes. A skipped, simulated, inherited or stale result is never silently upgraded to pass. |
| R5-FIX-11 | Before stable, obtain separately authorized real workshop receipts for representative controllers, protocols and device families, and novice/operator flows; document exactly what each covers. Unavailable or failed cells remain blockers or narrow the published claims. |

Synthetic generation can broaden software coverage cheaply. It cannot reproduce unrecorded firmware, controller behavior, device defects, kernel drivers or every physical race. Tests must include safe controls, unsafe and ambiguous controls, faults with expected findings, and honest incomplete states—not just more PASS scenarios.
