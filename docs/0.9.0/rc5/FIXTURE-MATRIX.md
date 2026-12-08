# RC5 fixture matrix and remaining qualification

**Current closeout — 8 December 2026:** See the [integrated RC5 review](RC5-CLOSEOUT-20261208.md)
and [retained exact evidence](receipts/qualification-7e0b6d4/README.md).
Integrated software, screen/requirement/delivery review is complete within
its declared scope. Current actions are reviewed register seal, exact
sealed-source validation and immutable candidate publication/verification.
The following earlier stage/status text retains historical source and
accepted design/qualification contracts; its earlier open software items
are superseded by the current [completion register](completion-register.csv).
Stable hardware/operator/company/design acceptance remains external.

---

**Updated:** 7 December 2026 (AEDT). This supplements the [completion plan](COMPLETION-PLAN.md), [work ledger](work-items.csv) and [fio strategy](FIO-AND-CAPABILITY-STRATEGY.md). F19 and target-specific layout disclosure now have implementation and focused regressions. The original fixture checkpoint below remains historical; no physical qualification or RC5 publication is implied. All 11 acceptance items have a current disposition in [completion-register.csv](completion-register.csv).

## Executable evidence and limits

| Collection | What is exercised | Qualification limits |
| --- | --- | --- |
| New curated discovery matrix | 57 individually named cases: 4 work-eligible after normal gates, 28 read-only, 25 inventory-only. Real discovery and planning code consumes fake commands, device numbers and proc/sys trees; the test blocks subprocesses and `os.open` calls for `/dev/` paths. | Two generic HDD/SSD identities, with deliberate signature, parent/child, active-use, namespace, ownership and geometry variations; no claim that an arbitrary host/bridge behaves identically. Work-eligible is not authorization. |
| New fio rejection matrix | 28 enforced cases, including the implemented F19 prefix control, positive recovery and mixed-fault, transferred-byte, incomplete-evidence, interrupted and unresolved-actor prohibitions. | The catalog is synthetic, including a reconstructed anonymized F19 diagnostic and invented JSON body. Separate test_rc5_fio and the source-bound F19 receipt add actual safe supervision/file-only controls; neither is physical qualification. |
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

`--audit-pending` is retained as a compatibility audit entry, but F19 is now
in the enforced set; an empty pending set is not a new native acceptance result.
The historical planning validators remain bound to their original planning
source. Use current independent regressions and the final test plan after
implementation; do not relax an old source-identity check to obtain a pass.

The [checkpoint summary](receipts/fixture-checkpoint.json) and linked compressed full receipts retain this session's actual evidence: 1,878 offline methods ran on Python 3.12.16, with no failures or errors and 13 native-fio-related skips; all 43 simulated CLI cases passed; the historical replay completed; and the F19 pending audit remained open. The full suite binds the runtime, test, tool and fixture bytes actually used. These are not evidence for the later RC5 implementation or a substitute for a green candidate pipeline. The historical planning-only checker now rejects this tree because it contains test and tool changes; run it on its original planning commit to reproduce that old checkpoint.

The 22-case standalone replay had a stale `dc` import after source decomposition. The repair imports the actual package modules, identifies the complete runtime source tree in its output, and retains the limited conditional scope. Its output is not a new observation. The full release/source gallery remains a separate gate.

## Safety decisions revealed or clarified

- **Partitions:** Current development discloses target-specific layout and binds it to approval, with a fresh pre-mutation hold when it changes. Tests distinguish partition-only from empty/signature-free. Complete the full required state/race mapping; active/system/unknown use still cannot become a casual override.
- **F19:** Current development recognizes only the bounded matching initialization prefix plus one strict zero-I/O terminal JSON document with accounted actor/custody. The independent correction and negative controls are retained in [the receipt](receipts/f19-implementation.json); generic permission errors, mixed media/path faults, partial counts, malformed frames and unresolved actors remain ineligible. Final-source mapping remains required.
- **HP/HPE:** Development commit d500212 restores selected/required HDD zero and dependent comparison through ordinary gates, matching the confirmed owner clarification and DT090-013. Its 234 focused methods passed; full candidate and physical evidence remain separate. [POLICY-RECONCILIATION.md](POLICY-RECONCILIATION.md) specifies default-read, explicit/required-zero and SSD positive controls plus independent restriction/authority negatives. The incorrect HOLD expectations and focused captures are corrected; regenerate the canonical gallery after all runtime increments, without inferring physical or complete acceptance.
- **Unknown/limited observations:** Missing binaries, permissions, SMART/identify data, stale/contradictory topology or signatures must not be translated into safe, healthy, unused, complete, or an ordinary PASS. Whether a safe read-only path exists is a per-operation contract, never a blanket fallback.

## RC5 additions to the acceptance ledger

These fixture-oriented items refine existing WP03, WP04, WP05 and WP08; they are open unless a source-bound candidate receipt proves them.

| ID | Required work and observable closure |
| --- | --- |
| R5-FIX-01 | Retain the implemented target-specific partitions/layout/data warning and bound review/approval; test blank/partitioned/inactive member/mounted/OS/root/swap/unknown, plus changes between preview and execution. Keep hard holds and ordinary user cancel non-destructive. |
| R5-FIX-02 | Bind the implemented F19 correction and all 28 enforced classifier controls to final source without weakening their negative boundaries. Exercise supervisor, native file-only fio and `psync`/`dd` equivalence, process settlement and complete source-bound evidence. |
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
