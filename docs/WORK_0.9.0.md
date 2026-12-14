# DiskTest 0.9.0 development and crash-recovery checkpoint

## 14 December 2026 AEDT — SCSI activity and partial replies

**R10-03/24, T10-03/22/44.** The [synthetic failures](https://github.com/Julesc013/disktest/commit/ea8bfd13a870610ac19b61d53dabb16f01d79db8) reproduced 12 false idle results. Fixed replies truncated inside a marked-valid field now leave activity unknown even with zero padding. The test follows discovery through the typed H-IDLE admission finding and the policy blocking a firmware start and zero write. A complete zero-progress field remains ambiguous. A clean short reply with no validity bit remains distinct. A skipped, stopped, stalled or unsettled command cannot supply idle proof.

**Verification.** All 179 Python 3.12.16 methods passed in `test_scsi_sense_051 test_rc10_intake test_smart_recovery_051 test_rc9_field_diagnostics test_diagnostics_08 test_field_final_08 test_smart_field_084 test_scsi_capacity_rc5 test_target_clock`. The first corrected run exposed two assertions looking in the free-text reasons instead of admission findings. The final assertions also check the resulting restricted plan. No real drive or firmware was used. The source of the correlated non-medium counter change on the bench remains unproved.

**Earlier elapsed evidence.** The a269f0ff simulation with `--seconds 1200 --width 8 --interval 60` yielded 168 jobs in 21 waves, 126 expected passes and 42 expected ATA rejections. Reinspection with [c525138d](https://github.com/Julesc013/disktest/commit/c525138dd583c8d43f2f82e0a883fe9a9aa1ea96) measured 1,201.444 seconds through the last worker exit and verified 153,429,596 bytes of history and Debug records. The original close clock gave 1,201.558 seconds. This run predates the comparison, relapse and SCSI changes. Repeat on integrated source and inspect the exact hosted runs. Longer endurance and independent review remain open.

## 14 December 2026 AEDT — Read recovery ownership

**R10-25/39–41, T10-45/59–61.** [9d31796a](https://github.com/Julesc013/disktest/commit/9d31796a64969aa8aadb813249e7def4a93ea254) moved read and zero-comparison investigations to [read_recovery.py](../source/disktest/read_recovery.py). Execution retains the command gate. The code coordinator fell from 3,391 to 3,017 lines. Existing receipt-damage and linked-incident tests follow the new owner without changing test IDs. On Python 3.12.16 the initial focused suite passed 167 of 168 methods. Its static inventory detected nine unclassified sites. The revised inventory identifies the five data fields and requires all four event sites. All 37 methods in `test_event_producer_inventory_rc5 test_source_layout test_incident_turns test_empty_read_stage test_rc10_delivery` passed.

**Reproduction.** Run `python3 -B tests/probe_rc10_continuation.py` and repeat with `--sweep`. At [e46b7552](https://github.com/Julesc013/disktest/commit/e46b7552e42ff3c1f5697267fce80d35deb36711) and the extracted owner, all 78 controls and 1,536 schedules matched byte for byte. The respective JSONL SHA-256 values are `26c30e51c998fc089e60139aba40d28456a5d08c34e724f023a8e03d2ad27ca5` and `89399152525a3a19b9762c494abfc1ac3a11b1bdb90fb44220eed82a16ac4449`. Relative to a269f0ff, 504 inputs each gained two bounded probes. The new observation touching the injected byte failed in 252 and succeeded in 252. All 1,536 retained exactly their earlier coverage, post, classification and exit. The other 1,032 traces were identical. The 660 recurrent gaps remain unqualified. These synthetic scripts exercise 186 distinct observed paths. Check SCSI activity admission next. No device, seal or publication.

## 14 December 2026 AEDT — Recurrent read failures

**R10-25/35, T10-45/55.** [Sixteen failed checks](https://github.com/Julesc013/disktest/commit/26333dac9355546cb4b78b9699c27b2b65ffeec5) exposed a missing investigation after a fault returned. A settled single incident with independently verified outside work can use a new, aligned split within its allowance. Both answers remain diagnostic. The original relapse, unverified window and all prior events survive. Earlier tests still require exactly the original number of whole-window observations. The extra request touching the injected byte has a smaller extent.

**Verification.** Python 3.12.16 passed 80 methods in `test_deferred_reads test_incident_windows test_incident_turns test_rc10_recovery test_read_subdivision test_read_continuation test_rc10_stage_recovery test_disjoint_faults test_empty_read_stage`. Recheck the complete synthetic input sweep after separating the read coordinator. No effect authority or acceptance threshold changed. No hardware or release.

## 14 December 2026 AEDT — Independent zero comparisons

**R10-23/24/35, T10-43/44/55.** [Eleven failing comparison cases](https://github.com/Julesc013/disktest/commit/d2b5086debb89acf7f578749172ffc12d7bf6780) omitted a 16 GiB checkpoint and the final sector. The readback loop checks current write and persistence proof, keeps the unproved interval open, and reports exact comparison intervals. A pattern mismatch or a lost prerequisite still stops the comparison. The simulator asserted the three original zero extents exactly once, no corrective writes, no credit for missing intervals and current final health.

**Verification.** Python 3.12.16 passed all 135 methods in `test_rc10_stage_recovery test_read_continuation test_read_subdivision test_deferred_reads test_rc10_recovery test_empty_read_stage test_disjoint_faults test_rc10_local_remedy test_rc10_proofs test_incident_turns test_approved_work test_procedure_order`. Resume with mixed-incident and relapse controls. All 660 incomplete cases in the [earlier sweep](#14-december-2026-aedt--elapsed-evidence-and-recovered-work) had a fault after a successful observation and a 4 MiB dispute. In 96 schedules no further scripted failure remained. That unused suffix cannot serve as observed evidence. No physical I/O or release.

## 14 December 2026 AEDT — elapsed evidence and recovered work

**R10-29/38, T10-49/58, U12.** The [original seven controls](https://github.com/Julesc013/disktest/commit/31b5c0b19ca6cc38519fa4a060edb3819ab5f708) and [backdated plan](https://github.com/Julesc013/disktest/commit/1fd6cd4c2f586b171253a5211b880a6f9888e810) detected invalid duration, worker and status claims. The [elapsed verifier](QUALIFICATION_REPORT.md#repeating-an-elapsed-software-check) now uses first registration and final worker exit. Python 3.12.16 passed all 14 methods in `test_shift_receipts test_shift_clock test_batch_handover`. A two-worker, four-second minimum exercise completed six jobs over 4.924 seconds. Reinspection matched all four expected passes and two expected rejections. No long-duration credit follows from this smoke check.

**Recovery point.** The input [a269f0ff](https://github.com/Julesc013/disktest/actions/runs/49203384103) passed Verify after retrying the rejected UBI 9 image pull. [Publication preflight](https://github.com/Julesc013/disktest/actions/runs/49203384026) passed. All 23 commits following the previous assessment were present on dev. In four simulated 14 TB replays all 801 subsequent checkpoints ran and final health completed. The three cases with a target medium report retained a 4 MiB gap and withheld PASS. The clean control proved full coverage. No correction was issued. The 1,536-case continuation sweep on that input recorded 876 passes, 660 incomplete reads and 1,536 completed post stages (JSONL SHA-256 `5981d29305a5a45158607424eded8edf74ba4f9b19272812253320081cab0354`). Check the failed challenges for reachable work and repeat on integrated source. The [publication register](0.9.0/rc5/RELEASE-READINESS.json) remains open. There was no physical run.

## 14 December 2026 AEDT — avoid redundant simulation helper processes

**T10-46, T10-49 and T10-56.** On [f53b2c73](https://github.com/Julesc013/disktest/actions/runs/49199375870) the extended job passed its 2,703 regression methods, 67 native regular-file checks, terminal captures and 149 administrator lifecycle checks. The paired SSD case exceeded the existing wall allowance by 1.303 ms. The workflow failed and did not assemble a candidate. The local paired run had passed. No failed measurement was removed or threshold changed.

**Evidence.** [bd7010c9](https://github.com/Julesc013/disktest/commit/bd7010c903cd11ee274e24f1878a4d898424ad5b) demonstrated three extra processes at three simulated checkpoints. The supervised writer now rechecks both descriptors before each still-separate sync. A local instrumented SSD trial retained 44 checkpoints and 1,138 writer requests. The number of separate supervised helpers fell from 48 to four. Every physical-style check retains the current device and external guard. Synchronization failures, replaced files and stalled workers remain blocking. All 160 focused methods passed across journal transport, checkpoint supervision, logging, receipts and history segments. Use the [same paired benchmark](PERFORMANCE.md) on the new source and inspect its hosted results before independent review. No physical or publication decision follows from the measurement.

## 14 December 2026 AEDT — recorded success screens

**T10-34, T10-57 and T10-60.** All 275 transcript cases passed on [c9dcc01b](https://github.com/Julesc013/disktest/commit/c9dcc01bb22f5ab9105565fac5741cec9a99d522) but S64 retained the old unlabelled simulated target in two recorded success screens. [d535de52](https://github.com/Julesc013/disktest/commit/d535de52b9be0447622c2979b88e36f7b4ae15ba) reproduced both stale expectations. The new map requires the complete simulated target and guidance. It replaces a duplicate explanation with coverage and checks the decision ID. The original captures then passed all 82 screen contracts across 436 bindings. All 13 focused methods passed in `test_entry_guidance test_rc5_screen_coverage test_rc10_recovered_transcript`. No runtime or historical evidence bytes changed.

**Earlier evidence and next check.** The preceding local Python 3.12.16 run recorded 2,688 passes, 14 missing-fio skips and no failures. All 51 CLI cases matched their expected exit, all three drive failures had current post and all 145 user-install checks passed. [That workflow](https://github.com/Julesc013/disktest/actions/runs/49198130970) belongs to the earlier map. Check the latest [dev workflow](https://github.com/Julesc013/disktest/actions/workflows/ci.yml?query=branch%3Adev) for exact-source verification. The [remaining checklist](../TODO.md) includes independent review and the source seal. No live target or public release was involved.

## 14 December 2026 AEDT — historical register and full verification handoff

**T10-60–61.** [35e0a7ff](https://github.com/Julesc013/disktest/commit/35e0a7ffe6d58b0ac0ebde10aba79638b22cf774) preserved the old source lookup failure. The completion checker now reports all 16 relocated modules and refuses duplicate candidates, absent files, unrelated paths and symlinks. It preserves the original register and retained archive bytes. One trailing space in this log prevented the historical formatting check and has been removed. An extracted ZIP reports that the original verification archives require a full checkout.

**Evidence.** On Linux Python 3.12.16 all 62 methods passed in `test_source_layout test_build_inputs test_rc7_markdown test_rc10_delivery test_rc5_documented_routes test_rc5_control_verification test_release_packaging_082 test_rc8_delivery_contract`. The original RC5 checker verified its 86 entries, 172 inherited IDs and both hosted archives without asserting publication or physical readiness. The last runtime change remains [fccdbb5d](https://github.com/Julesc013/disktest/commit/fccdbb5dcf94fff7c789bfa2eef52e39fdf33979).

**Resume.** Fetch dev and inspect its [exact verification run](https://github.com/Julesc013/disktest/actions/workflows/ci.yml?query=branch%3Adev) before changing inputs. Use the [checklist](../TODO.md) and [review sequence](0.9.0/rc10/IMPLEMENTATION-AND-DELIVERY.md#k-decision-and-exact-publication-sequence). This entry records a software integration checkpoint. No reviewer signature, candidate, publication, physical trial or stable promotion is implied.

## 14 December 2026 AEDT — current release work and guide index

**T10-50 and T10-61.** The [current checklist](../TODO.md) separates engineering, independent review, prerelease verification and post-publication field work. It links the [entire previous checklist](https://github.com/Julesc013/disktest/blob/fccdbb5dcf94fff7c789bfa2eef52e39fdf33979/TODO.md) for historical receipts. The [guide index](README.md) directs operators and maintainers to the appropriate current document. The public Markdown check includes the new index.

**Verification.** Six rendered documents passed 108 local path and fragment checks. The separate historical RC5 integrity checker could not resolve 16 old runtime paths in its completion register. All 16 current owners exist under `source/disktest/`. Reproduce this in isolation before adapting the reader. Preserve historical evidence bytes.

**Restart.** The last runtime change is [fccdbb5d](https://github.com/Julesc013/disktest/commit/fccdbb5dcf94fff7c789bfa2eef52e39fdf33979). Verify the integrated revision through [hosted qualification](https://github.com/Julesc013/disktest/actions/workflows/ci.yml?query=branch%3Adev). Reconcile failures and scope limits against the [acceptance register](0.9.0/rc10/README.md#acceptance-register). The [source-bound register](0.9.0/rc5/RELEASE-READINESS.json) remains open. An independent review and exact-source seal precede candidate creation. No physical workshop or release decision is recorded here.

## 14 December 2026 AEDT — trial results and effective limits

**T10-34, T10-50, T10-53 and T10-57.** [4b74e9d7](https://github.com/Julesc013/disktest/commit/4b74e9d7a57c30c599c2aafd9dbafa38df28fc78) captured simulation results with physical stock instructions. [bfa42571](https://github.com/Julesc013/disktest/commit/bfa425715f3b04abf522213032ca461c81140b51) exposed three contradictory review screens. The committed card now identifies the simulated target and gives practice guidance for a fictional PASS or FAIL. The active read restrictions and correction authority are distinct from dormant settings. All 198 focused methods passed across entry guidance, restore limits, readability, CLI, transcript, UI, review, qualification, finalization, correction, temperature, procedure, post and UX tests. The documented fictional HDD trial returned a simulation-labelled result.

**Schedule replay.** On [af8281e1](https://github.com/Julesc013/disktest/commit/af8281e153e3967be6dba986cde5785346f9301b), all 78 scripted and 1,536 eight-hit cases completed post. The sweep was byte-identical to the pre-change run. Four zero-budget cases reached the final initial 512 bytes with the failed range still uncredited. No passing case lacked required steps or read bytes. This deliberately adverse input set measures behavior. It cannot estimate the production error rate.

## 14 December 2026 AEDT — continuity through the last evidence check

**T10-47, T10-56 and T10-57.** [b7b1d5a2](https://github.com/Julesc013/disktest/commit/b7b1d5a22acb9f719e45a8af75d7acfbc38b3436) reproduced two exit-zero PASS results under injected changes. An earlier part disappeared while the final input was checked, or the boot identity changed before publication. The third control, space exhaustion at close, already withheld the decision. The active writer now verifies its original boot before further admission and publication. The verifier rechecks all part identities and the mandatory journal metadata after the content checks. The ordered part digest takes constant space. On Linux Python 3.12.16, repeated copies of one stat record at 1, 1,000 and 100,000 updates used 637, 693 and 685 peak traced bytes for the index alone. This does not bound the other replay indexes or prevent subsequent edits by the owner.

**Evidence.** All 64 methods passed in `test_history_segments test_history_reservation test_rc10_job_finalization test_rc10_history_serialization test_rc10_history_transport test_rc10_history_inspection test_history_custody test_commit_inputs test_batch_handover test_shift_clock test_shift_receipts`. These are simulated boot and storage failures with private regular files. Repeat the full workflow and independent review against the exact source before sealing.

## 14 December 2026 AEDT — active recovery guidance

**T10-34, T10-44 and T10-59.** [a7853f69](https://github.com/Julesc013/disktest/commit/a7853f69d60bdd3f981d925868d7a65690f09f0d) captured three stale Ctrl+C contexts. The screen now follows the incident transition for the active stage, hides an exhausted timer and drops old instructions when moving to final health. The original incident remains in evidence. All 66 methods passed in `test_read_continuation test_rc10_ui test_session_085 test_rc10_local_remedy test_incident_turns test_incident_windows test_deferred_reads test_empty_read_stage test_read_subdivision`.

**Delivery.** On [3f0ec1b3](https://github.com/Julesc013/disktest/commit/3f0ec1b33ed0b62e516154d5308173ce3a85a8eb) repeated four-format builds and offline wheel reconstruction matched. All 3,746 extracted-package checks and 20 format cases passed. Continue the close and replay fault checks before the next full run.

## 14 December 2026 AEDT — more than one failed checkpoint

**T10-43–45 and T10-55.** [06c2571b](https://github.com/Julesc013/disktest/commit/06c2571bef0a1bff638f6b502be98c9542f62ac4) reproduced five premature stops. A persistent gap followed by a transient error lost the remaining initial reads. Selected allowances of zero, three, four or five questions could also cancel unrelated reads. Auto now distinguishes a diagnostic that never started from one with settled receipts. Only the matching earlier command, target epoch, generation and disjoint range permit the prior gap to stay open. The current verified intervals still determine credit. Ask, Stop, disputed custody, mixed causes and corrective effects cannot use that exception.

**Evidence.** All 139 methods passed in `test_deferred_reads test_empty_read_stage test_incident_turns test_incident_windows test_rc10_field_extent test_rc10_local_remedy test_rc10_proofs test_rc10_recovery test_rc10_stage_recovery test_rc7_question_recovery test_rc7_surface_recovery test_rc9_reader_recovery test_read_continuation test_read_subdivision`. The virtual 14 TB case again started all 801 later reads, retained 4 MiB unverified with the target report and passed the clean control. No physical target was exercised. On predecessor `a9a62b82` the Linux 3.12.16 suite ran 2,688 methods with 14 skips and no failures. Two four-format builds matched, the extracted wheel rebuilt identically, 3,746 package checks and 20 smoke cases passed. Repeat on the final input and reconcile native coverage before independent review.

## 14 December 2026 AEDT — first run, reference help and installer preview

**Package.** At `ee825c39` two builds matched across all four formats and the extracted package check failed on a stale link in the architecture guide. The corrected [306444e2](https://github.com/Julesc013/disktest/commit/306444e212caff05aad776643761620e95a5ad30) tree passed two-build comparison, an offline pip rebuild with identical wheel bytes, 3,742 extracted checks and 20 format smoke cases. [Preflight](https://github.com/Julesc013/disktest/actions/runs/49194591266) passed. Keep the [interim Verify run](https://github.com/Julesc013/disktest/actions/runs/49194591262) separate from final review.

**T10-12, T10-34, T10-50.** At `d95b2e4d` five checks failed across help widths, topic navigation and installer instructions. After regrouping, all 121 focused methods passed on Linux Python 3.12.16. The before/after inventory matched for all 101 parser actions including destination, flags, type, default, choices and exclusion groups. Source verification passed 29 checks. Verify the new text on installed, source, wheel and portable entries with the complete matrix. Preserve the independent review and physical limits.

## 14 December 2026 AEDT — root entry points and distribution inputs

**T10-60–61.** The [read continuation fix](https://github.com/Julesc013/disktest/commit/eb9c84a85c667e6e7485a5dbc9e4d08347390eba) is integrated. At `48b81e30`, four existing layout tests passed and three new controls failed. The checkout now exposes `run.py` and `install.py`. The backend moved under `tools/build/` and the settings templates under `examples/disktest/`. The release builder, Python build metadata, extracted-package verifier, source rebuild, current capture inputs and test receipts agree on those paths. Historical RC4 build commands still use their original checkout. RC8 and RC9 source readers recognize their released backend placement.

**Local verification.** All 95 focused methods in `test_source_layout test_build_inputs test_rc8_delivery_contract test_delivery_rc6 test_rc10_delivery test_rc5_control_verification test_validation_receipts_083 test_rc5_documented_routes test_routing` passed on Linux Python 3.12.16. Rebuild from the committed source, recheck all four artifacts and repeat the installed and extracted checks before qualification.

## 14 December 2026 AEDT — a clean challenge with an unresolved medium report

**Input and scope.** [Verify on 2d523c5d](https://github.com/Julesc013/disktest/actions/runs/49179535425) passed 23 jobs and [preflight](https://github.com/Julesc013/disktest/actions/runs/49179535449) passed. All three export tests found in an earlier uncommitted snapshot already have equal or stronger checks on dev. No older change was reapplied.

**R10-05, R10-13, R10-23.** At [934810bd](https://github.com/Julesc013/disktest/commit/934810bd714d19445847d4e76ba8c8f58c0a0c8c) the clean and mixed-controller controls passed. Both target-only variants skipped the last independent 512 bytes. After separating read validation from continuation, all four methods in `test_read_continuation` and 138 methods including the related recovery, proof, order and export suites passed on Python 3.12.16. At 14,000,519,643,136 simulated bytes, two four-record runs and a constructed CDB variant attempted all 801 later checkpoints. Only the 4 MiB window remained uncredited. The clean control passed. All four reached post without a corrective write. This tests one fault plus subsequent successful reads and synthetic kernel messages. No actual drive or stock decision was involved.

**Next.** Check the staged package and original distribution routes together during the layout change. Repeat integration, elapsed tests and independent release review against the final input. Keep G1–G9 open.

## 14 December 2026 AEDT — controller pressure, joined incidents and hosted setup

**Input.** On [4a14eeea](https://github.com/Julesc013/disktest/commit/4a14eeeac374050c1f82f912c0b3a8c60d4089ca), Linux Python 3.12.16 ran 2,672 methods with 14 local native fio skips, 51 CLI cases, 78 scripted cases and 1,536 schedules. The two schedule files matched the prior input byte for byte. All 82 local screen contracts and 436 bindings passed. Across 275 transcript runs the material actions and results agreed for all 51 scenarios. Twenty targeted code mutations were detected by assertions with clean controls. Two builds were identical across all formats, extracted verification passed 3,730 checks and 20 isolated format smoke cases passed. The 100-process RC9 comparison passed the declared gates. [Preflight](https://github.com/Julesc013/disktest/actions/runs/49176151115) passed. [Python 3.15 on Verify](https://github.com/Julesc013/disktest/actions/runs/49176151100/job/151278122621) failed before tests when an unrelated Microsoft APT index returned HTTP 403. Preserve that attempt separately from subsequent verification.

**Hosted dependencies.** At `ef603943` four controls failed. At `1ef734fe`, both `python3 -B .github/check_qualification.py` methods passed. The hosted verification, reviewed Python build and release encoder setup select the existing Ubuntu distribution source per command. A missing required source or a failed update remains fatal. The fixture records shell calls on an empty search path. A separate unprivileged APT URI-only experiment on two offline test domains retained only the distribution source. Workflow structure, permissions and release conditions are unchanged. This has no effect on the DiskTest installer.

**T10-46 and T10-55.** At `dcbff140`, identical 250 ms delays applied to one and eight predecessors. At `dfc66a8e`, the front of a moving queue checks sooner while a stationary queue backs off. All 24 focused methods passed. With 16 simulated jobs on one queue the external Linux process experiment measured 20.94 s and 1,290 polls before the change and 4.16 s / 602 polls and 3.90 s / 579 polls after it. At [f98e7a27](https://github.com/Julesc013/disktest/commit/f98e7a27ae143dbe07baddc226cb5f5c129fce87), the [repeatable witness](QUALIFICATION_REPORT.md#measuring-controller-queue-pressure) passed 77 jobs, 462 turns and 34 drained queues. That same configuration took 3.87 s and 554 polls. Ten controller methods passed, including six changed-record controls. These measurements describe a particular host and deliberate delays. Physical controllers, resets and real I/O remain separate.

**T10-45 and T10-55.** The `231ef48c` witness crossed an apparently clean interval with a relapse. The old merge retained the command IDs and lost the second comparison series. All three failing paths passed at `f38c0f83`. The linked windows remain separate, the adverse or relapsed status survives and the combined record cannot grant correction authority. The 66-method focused recovery run and the 16-method observation and transition run passed without skips.

**Restart.** Verify the exact integrated input from a clean checkout. Check queue evidence, native test provisioning, independent delivery receipts, controller and mixed-cause coverage, actual elapsed tests, observer loss and storage pressure. Retain the open [release gates](0.9.0/rc10/IMPLEMENTATION-AND-DELIVERY.md#7-qualification-and-shipment) until their evidence and independent review are complete. No physical effect, candidate branch, tag or release was created by these changes.

## 14 December 2026 AEDT — conditional correction and visible coverage

**Input.** [Verify on e631d5e4](https://github.com/Julesc013/disktest/actions/runs/49173964670) passed 21 jobs. Python 3.12.16 ran 2,666 methods successfully, then failed the S29 terminal check. Assembly was skipped. [Preflight](https://github.com/Julesc013/disktest/actions/runs/49173964694) passed. The separate local suite had 14 native fio skips. On this input, all 51 local CLI scenarios matched, the 1,536-case sweep retained 876 passes and 660 incomplete results, and the revised mutation witnesses detected all 16 deliberate edits. In a separate 48-case read exercise, the three-, four- and twelve-failure schedules recovered. The 36-, 96- and permanent-failure inputs had indistinguishable prefixes at the logical-block boundary. Those 24 runs kept a 4 MiB gap, a long-test fallback and fresh final health. None wrote to the incident area. No claim of eventual recovery follows from the future fault schedule.

**S29 and S36.** Both checks lost the same line in the local 80 × 65 operation view. The isolated witness at `adae6df5` exposed the missing standalone summary across three profiles. At `015eb5ff` the operations and plan views share one coverage renderer. The summary follows the current rows without another plan build. Screen sizes, tokens and verification rules are unchanged.

**T10-47 and T10-54–55.** The virtual HPE witness at `49e94b9f` found seven corrections that could never complete verification. An interior block was written at four through eight selected rounds, with an eleven-request budget, or without an exact comparison backend. At `5fbc6384` all seven withheld authority and the nine-round and twelve-request controls passed. The next four failing cases at `c3d0d46c` challenged an edge block, the displayed limit and a cross-target buffer barrier at two boundaries. At [e521458a](https://github.com/Julesc013/disktest/tree/e521458ae62f3f060c8b9c3cfb7901509e95b09c) the independent endpoint rule is applied to planned and actual evidence. Only proved, disjoint original remainders may separate the exact checks. See the [incident budget](SETTINGS_AND_POLICY.md#rc10-incident-budget).

**Verification.** Linux Python 3.12.16 ran 55 methods in `test_rc10_local_remedy test_incident_turns test_rc10_restore_limits test_rc5_review_options_finishing test_rc10_recovery` and 72 in `test_completion_071 test_completion_09 test_evidence_07 test_rc5_capability_evidence` with `PYTHONPATH=source:tests:tools:. python3 -B -m unittest`. All passed. A preliminary terminal capture displaced the specialist classification indicator. After shortening the default queue explanation, seven fresh sessions with 95 prompts and 42 viewports retained all 34 registered bindings. Check the full matrix on the integrated input.

**Next.** Repeat exact-source verification, including elapsed and separate virtual tests. Complete remaining mixed-cause, worker, storage and controller qualification. A stopped fault schedule alone is insufficient evidence of an external recovery. Preserve the open [acceptance register](0.9.0/rc10/README.md#acceptance-register) and obtain independent review of the actual release input before any candidate branch. The software remains unreleased. No physical test or operator acceptance is claimed.

## 14 December 2026 AEDT — zero credit, useful work and dispatch integrity

**Red input.** [Verify on 658d705e](https://github.com/Julesc013/disktest/actions/runs/49172500934) passed 13 jobs. All nine Python jobs ran 2,664 methods with the same one RC7 failure. Assembly was skipped. [Preflight](https://github.com/Julesc013/disktest/actions/runs/49172500971) passed. The local suite had the same failure and 14 native fio skips. The fifth read was the independent suffix, beyond the old four-request cap. The stronger test at `f8d1b4fa` required exact ranges, only two repeats on the original window, the final 512-byte tail, no coverage, a long test and current post. Neither the tail nor the long test had run.

**T10-43, T10-44 and T10-47.** At `b286cf0e`, 88 focused methods passed. At `08bdb00d` four artificial receipt faults still allowed a subsequent read. At [77ef41af](https://github.com/Julesc013/disktest/tree/77ef41af601182736ec2ec52687cd2edcbcefe97), 52 methods passed without skips. The positive fixture proved only the separate final 512 bytes. All twelve receipt faults kept that request from starting. Reproduce with `PYTHONPATH=source:tests:tools:. python3 -B -m unittest test_empty_read_stage test_rc7_surface_recovery.ExactReplayTests.test_ambiguous_recurring_read_error_gets_two_rereads_not_false_pass test_disjoint_faults test_deferred_reads test_read_subdivision test_rc10_recovery test_incident_turns test_shift_clock`. All device activity was synthetic.

**T10-57 and T10-59.** A local exercise on `658d705e` detected 14 of 16 deliberately altered rules. Two checks were masked by later refusals. At `114c0906`, verification tests isolate the dispatch prefix and decision ID. All 16 alterations then caused assertion failures in disposable copies. On `658d705e`, two fresh CLI profiles agreed on 51 calls to `build_plan` across 51 simulations. The same whole-invocation measurement on `75ff83f` gave 1,133, including 51 engine calls. Live validation remains active. The 66 modules still form an acyclic import graph. Projecting the proposed package map intact still creates cycles. Prefer extracting owners over moving whole files.

**Next.** Verify the new integrated source from a clean snapshot. Keep the earlier run separate from any new elapsed run. Revisit independently corroborated relapse, exhaustion beyond the existing observation routes, shared-path attribution, independent storage pressure and remaining delivery review. Keep G1–G9 open until the [publication requirements](0.9.0/rc10/IMPLEMENTATION-AND-DELIVERY.md#7-qualification-and-shipment) are met. The current software is unreleased.

## 14 December 2026 AEDT — roster, elapsed checks and clock changes

**Hosted verification.** All nine Python jobs in [Verify on 1f9f7c64](https://github.com/Julesc013/disktest/actions/runs/49170585333) ran 2,650 methods. Each had the same single inventory failure. Thirteen jobs passed and assembly was skipped. At `79889358` the corrected local Python 3.12.16 suite ran 2,655 methods with 14 native fio skips and no failures in 334.343 seconds. Check the exact replacement integration separately.

**U02, U03 and U12.** At `9c748984`, 20 focused methods passed, including 22 virtual schedule cases across 899 to 226,800 seconds, wall-clock jumps, the limits of 900 and 1,800 seconds and regions 32, 33, 64 and 65. The delayed queue fixture models one late wake. It cannot measure elapsed endurance, absence of busy polling for a whole weekend or the timing of real hardware.

**T10-49 and T10-58.** At `25ad3940` there was no elapsed runner. The first eight-process attempt at `0139f8cb` failed before qualification because the runner supplied a parent component in its state path. At `c32e8a18`, eight fresh jobs and the independent inspection agreed. At `084158a9`, one altered warning survived inspection. At [73e4d4b7](https://github.com/Julesc013/disktest/tree/73e4d4b739c4a1a85ade6ed713c2c1cc73b03b0c), 13 focused methods passed. A [single wave](QUALIFICATION_REPORT.md#repeating-an-elapsed-software-check) of 16 simultaneous synthetic jobs returned 12 expected passes and four expected drive failures. The wave took 3.405 seconds, retained 14,597,602 history and Debug bytes, and reinspection reproduced the summary byte for byte. The fixed negative controls represent expected simulated drive failures.

**Next.** Run the integrated regression suite, paired timing and package checks and collect the exact hosted evidence. Retain the remaining actions below, in particular the unresolved relapse and long-run cases and G1–G9 independent review. Clock simulations and short concurrent waves do not close the 12-hour or 63-hour elapsed checks. The RC10 branch and stable promotion remain pending.

## 14 December 2026 AEDT — nested observations and independent ranges

**Integration status.** [Verify on f91a1467](https://github.com/Julesc013/disktest/actions/runs/49167316650) completed with 23 passing jobs. [Preflight on 1f9f7c64](https://github.com/Julesc013/disktest/actions/runs/49170585393) passed. [Verify on 1f9f7c64](https://github.com/Julesc013/disktest/actions/runs/49170585333) failed. The full local run had 2,650 methods, one failure and 14 native fio skips. The [hosted 3.14.10 result](https://github.com/Julesc013/disktest/actions/runs/49170585333/job/151260294420) reproduced the event inventory failure. Four indirect UI references in the detached Details replay escaped classification. At `79889358`, ten focused tests passed after replacing the references with explicit calls and leaving the inventory intact.

**Read investigation.** At `98cc0336` the permanent HPE control stopped at 2 MiB. At `e5adb5b5` the old verifier refused the new traces. At `b366e09a`, 79 focused methods passed including 4 and 12 initial failures, EIO and short transfer, 512-byte and 4Kn tails, a logical-block refusal, selected limits, mixed causes and corrupted proofs. The original test expected all commands after the initial request to be incident reads. Independently checking the final SSD tail corrected that assumption. The [operator guide](RUN_RECOVERY.md#a-read-fails-repeatedly) describes the admission rules.

**Deterministic sweep.** At `b366e09a`, `python3 -B tests/probe_rc10_continuation.py --sweep` produced SHA-256 `5981d29305a5a45158607424eded8edf74ba4f9b19272812253320081cab0354`. All 1,536 schedules reached post. The 876 passes consisted of 768 initial successes and 108 recovered reads. No passing case lacked a byte. All 660 observed relapses remained incomplete. No incident issued a write. A suffix never reached by the test has no evidentiary value. The sweep models neither continuous hardware loss nor throughput.

**Independent work.** At `d87bf34d`, nine double-fault cases dropped the far sibling. Three mixed transport controls stopped correctly. At [52f06619](https://github.com/Julesc013/disktest/tree/52f06619fb3c11d345f49d7e06cfdcef75f790bd), 43 focused checks passed including earlier and later second faults. All 51 CLI simulations and 29 source checks passed. The 78 scripted observations matched `b366e09a` byte for byte. Reproduce on Linux using `PYTHONPATH=source:tests:tools:. python3 -B -m unittest test_read_subdivision test_disjoint_faults test_deferred_reads test_transfer_supervision test_final_observation test_controller_pacing test_rc10_stage_recovery`.

**Next.** Verify the integrated source and independently review [the remaining obligations](0.9.0/rc10/README.md#acceptance-register). A changed causal condition after relapse, deeper independent faults, multiple shifts, worker loss and final source review remain separate from these demonstrations. The 64-request guard still constrains an individual route. No claims of physical or operator qualification.

## 14 December 2026 AEDT — one completed view and supervised transfers

**T10-57 and T10-59.** At `41151f67`, six classes of post-close edits reached the export and the detached and cross-job tests errored. At `f8ed6b33`, 36 methods passed including oversized optional delivery, pending and damaged snapshots, preflight changes, detached replay and changed target facts. The Details action at `56a55a81` still displayed an injected warning. At `ba6ec517`, 58 methods passed including the committed card and unchanged accounting. The [report](QUALIFICATION_REPORT.md) is detached for this invocation only. Inspection after restart still depends on the retained job and decision.

**T10-46, T10-55 and U04.** At `8e438fa5` the synthetic HPE incident exposed 18 mismatches across three timeout choices. At [627f5dbc](https://github.com/Julesc013/disktest/tree/627f5dbcc8661df7f9be6f8fd9fdcfd94391e800), 55 focused checks passed on Linux with Python 3.12.16. The 1,536 MiB sibling now receives up to 2,136 seconds automatically. The 120 and 1,200 second selections survive dispatch. Explicit earlier limits remain binding. These measurements cover the launch parameters only. Reproduce with `PYTHONPATH=source:tests:tools:. python3 -B -m unittest test_transfer_supervision test_controller_pacing test_rc10_recovery test_rc10_local_remedy test_incident_turns test_deferred_reads test_target_clock`.

**Verification.** The same runtime at `627f5dbc` passed all 51 CLI simulations, yielded byte-identical output to `654b5ddb` on all 78 scripted continuations and passed the RC9 performance gates with ten paired repetitions per case. Median synthetic HDD and SSD wall times rose from 0.533 to 0.594 seconds and 0.564 to 0.619 seconds respectively. These are 100 fresh local processes. No drive throughput is inferred. At this checkpoint the [previous Verify run](https://github.com/Julesc013/disktest/actions/runs/49167316650) had passed 22 jobs including profiling, installation and capture. Assembly was still in progress.

**Next.** Check hosted assembly and the next exact integration. Address the remaining split failure and late relapse witnesses in [C01–04](0.9.0/rc10/CONTINUATION-VALIDATION.md#short-repeatable-tests-for-every-change). Keep explicit limits, read-only scope and the complete ordered receipt history. Software gates, real elapsed soak, physical qualification and publication remain open.

## 14 December 2026 AEDT — admission, ordering and fixture ownership

**Controller and closure.** The controller witnesses at `59ed273f` led to ordered tickets at `01d889a1`. A revoked waiter still spent a turn. At `c3d38ed6`, 76 focused methods passed, including eight concurrent Python processes, abandoned and inherited tickets and independent queues. The allocation witnesses at `eca159d1` led to per-job closure reserves at `ca709257`. On Linux with Python 3.12.16, 38 focused methods passed, including eight concurrent allocations in a private temporary directory, sparse backing, rollover and ENOSPC. See [probe admission](RUN_RECOVERY.md#sharing-a-controller) and [space requirements](QUALIFICATION_REPORT.md#keeping-a-long-job-together). Shared physical paths, live reset attribution, competing writers during release of blocks and independent journal saturation need separate evidence.

**Procedure.** At `e2e2e74e` input order could put work before baseline and a fabricated reason could omit baseline. At `4f142f7c`, 98 focused tests passed and `python3 -B tools/validate_cli08.py --output-dir DIR` matched all 51 simulated CLI expectations. Exercise the core witnesses with `PYTHONPATH=source:tests:tools:. python3 -B -m unittest test_procedure_order test_controller_pacing test_history_reservation`. They cover settlement, distinct successful prerequisites, independent selection checks and the limits on probe admission.

**Fixture ownership.** At `9858da92` the inventory identified 127 imports from case modules. Three extraction commits ending at `669e3bf5` retained the 2,640 discovered IDs and the independently catalogued set. The SHA-256 of sorted IDs with one LF per ID was `7158e8788c4c40209211e4837e84dded7300a313007cbf1edd6cb2e8b8fa7b7d`. Normalizing changed fixture import and class references preserved the syntax trees of 1,640 original test methods in touched case files. The new ownership check exposed missing inputs in the terminal evidence. At [a4adaf62](https://github.com/Julesc013/disktest/tree/a4adaf62a31cc015586b0ac9c4959c8a0ddf437f), 46 focused checks passed. The full local suite ran 2,641 tests in 300.844 seconds with 14 skips for unavailable native fio and no failures. Runtime, tests and fixtures remained unchanged during the run.

**Next.** The [previous integration](https://github.com/Julesc013/disktest/actions/runs/49167316650) passed 21 jobs and was still in progress at this checkpoint. Its [preflight](https://github.com/Julesc013/disktest/actions/runs/49167316679) passed. Check the completed result, including the terminal evidence, before the next integration. Complete detached qualification exports, recurrent fault investigation and the outstanding software and delivery review. No hardware or operator acceptance is claimed.

## 14 December 2026 AEDT — recovered branch, repeated reads and closed inputs

**Recovery.** Started at [f1b470a](https://github.com/Julesc013/disktest/tree/f1b470a3479a80d5534f857c4f3e832171c4c552). [Verify](https://github.com/Julesc013/disktest/actions/runs/49129694731) passed 21 jobs, failed the RC9 baseline lookup and skipped assembly. [Preflight](https://github.com/Julesc013/disktest/actions/runs/49129694712) passed. The two newer commits on `work/rc10/close-evidence` restored the historic launcher independently of the current distribution. At `77fb4426`, 24 profiling and gate tests passed. The ten-pair, five-case RC9 comparison passed all applied gates. Local Python 3.12.16 ran 2,613 methods, 14 skipped for missing native fio. In [the next Verify run](https://github.com/Julesc013/disktest/actions/runs/49166014767), the 3.10 worker reported an I/O error reading its dpkg database before testing. Preserve that failure separately. Porting the independent checks from `6de08888` exposed seven lost evidence paths at `b6708ce8`. At `98e6be02`, `python3 -B .github/check_qualification.py` passed. All jobs still require their own prerequisites and failed jobs block assembly.

**Repeated reads.** At `2ba0d5da`, six FFF cases stopped with 4 MiB missing. At `8c7d3eff`, seven altered descriptions passed independent closure. After [654b5ddb](https://github.com/Julesc013/disktest/tree/654b5ddb7e03b96008704d69712633b6212c8996), 90 focused methods passed. Running `python3 -B tests/probe_rc10_continuation.py` on `77fb4426` and `654b5ddb` raised passes from 18 to 24 of 78, with all six added cases proving the missing interval. All 78 reached post. With `--sweep`, all 1,536 reached post. Of 846 passes, 768 saw only the initial clean read, 78 recovered and none lacked a byte. The other 690 remained incomplete. The ordered output SHA-256 was `485e4483bd896a1ea31aab25810725256e784440ebb7aa04cd49028a4e7b8aa2`. Suffixes never attempted cannot count as observations. These synthetic inputs cannot establish field reliability.

**Advisory and publication.** At `9c2abc58`, both the one-fault and three-fault NVMe temperature cases failed at read closure. At `96662ed4`, 100 focused methods passed, including mixed warning, media growth and explicit guard controls. At `5607dae9`, all nine closed-file faults yielded exit zero. At [6b38ba52](https://github.com/Julesc013/disktest/tree/6b38ba521d21b3affc041672effa29baf19e832b), 41 methods passed including all nine refusals, segmented history and lost publication acknowledgement. Reproduce with `PYTHONPATH=source:tests:tools:. python3 -B -m unittest test_deferred_reads test_commit_inputs test_rc10_job_finalization test_history_segments` on ordinary-account Linux. Only synthetic devices and private disposable files were used.

**Next.** Check integrated Verify and preflight. Continue shared-controller pacing, competing storage writers, unresolved relapses, mixed causes, all-stage proof, long streams and the [open acceptance cases](0.9.0/rc10/README.md#acceptance-register). Keep G1–G9 open pending exact software and delivery review.

## 14 December 2026 AEDT — custody, batch handover and terminal verification

**Integration input.** [Verify on f720bbc](https://github.com/Julesc013/disktest/actions/runs/49127589242) passed 21 jobs, failed the Python 3.12.16 text capture at the disabled read-only recheck and skipped assembly. [Preflight](https://github.com/Julesc013/disktest/actions/runs/49127589084) passed. A refusal now records the actual decision. After `5a7b8f4`, `68d6a8a` checks the proposed action and its explicit disabled refusal. A separate 12-second local control timeout under load at `ea3c0b0` led to a slow-prompt warning and an independent hard limit at `f063720`. Ten route tests and 42 control tests passed. Local captures across these identical runtime trees yielded 131 startup sessions, 19 controls and 147 routes. All 82 screen contracts bound to 436 frames. Require fresh evidence on the integrated commit.

**T10-46.** On `f720bbc` a separate same-order CLI exercise with widths 1, 2, 8 and 16 closed 27 distinct jobs and decisions. Each simulated SATA SSD had 2,147,484,160 bytes of verified full-read range. Elapsed times per job were 1.929 s, 5.527–6.101 s, 16.316–18.454 s and 43.172–57.436 s respectively, with overlapping local work. This measures the simulator under host load. Controller isolation, reset attribution and fairness remain open.

**T10-58.** Tests at `1e3fdc5` exposed the missing [handover verifier](QUALIFICATION_REPORT.md#checking-a-batch-handover). At `3df1cc4` seven tests passed. With synthetic custody assertions and private copies of earlier jobs, a delayed receipt and a linked successful retry raised the PASS count from two to four. One FAIL, one STOP and all three injected errors remained. Both reports kept the errors open pending cause, prevention and retest. Live roster capture and independent operational review remain open.

**T10-47.** At `a8612a8` the reader accepted seven damaged command histories and three unknown local settlement states. At [0bbebe0](https://github.com/Julesc013/disktest/tree/0bbebe0bac1ee68dfbf95d6a7c676f191f90e57c) 61 focused tests passed without skips, followed by four custody checks including the additional uncertain spawn case. Reinspection of 18,762 records from 51 earlier synthetic jobs at `7ebb171` preserved all classifications without granting runtime credit. Static and discovered test catalogues agree on 2,612 methods. These prefix checks cannot establish the result of actual power loss.

**Next.** Verify the new integration and assembled release inputs. Retain the [open acceptance cases](0.9.0/rc10/README.md#acceptance-register). Prioritize deferred attempts with live preconditions, shared controller supervision, capacity reservation and remaining crash boundaries before software and delivery review. No release gate has been sealed.

## 14 December 2026 AEDT — incident ownership and long job records

**Hosted finding.** [Verify on f0cfb40](https://github.com/Julesc013/disktest/actions/runs/49125286515) passed 21 jobs, failed Python 3.12.16 at screen S06 and skipped assembly. [Preflight](https://github.com/Julesc013/disktest/actions/runs/49125286506) passed. The failing lane had passed 2,583 regression methods and captured 131 startup sessions with 1,238 prompts and 418 views. The screen register still expected obsolete labels, a preference origin absent from the selected defaults and the invocation end in the later decision viewport. At `9893517` seven checks reproduced the capture gaps. At [776d1bf](https://github.com/Julesc013/disktest/tree/776d1bf7afa78bde61bf0b0de6381b2513c98b94) all 46 focused checks passed. The template journey now explicitly selects queue depth 8 and four directory resets. The live Debug capture separately retained the earlier invocation and later decision. Static and discovered catalogues agree on 2,598 tests. Check the next integrated hosted run before crediting delivery.

**T10-55 and T10-59.** Witnesses `afe0b4b` and `5fd2d2d` exposed retired incident spending, region-limit renewal after joining ranges, and stale conditions after interactive approval. The explicit eligibility checks and fresh gates in `2dcd745` and `064e048` passed 88 methods across seven related modules. No new effect was permitted.

**T10-56 and T10-57.** On `7b31bfc`, reducing the job writer to 37 records or 96 KiB caused a healthy simulation to stop. [Linked history](QUALIFICATION_REPORT.md#keeping-a-long-job-together) at `ede9e08` passed 45 storage, execution and identity tests. The free-space and inode controls at `d24bf7c` reproduced three false admissions. After `ec28f89`, all 49 methods passed, including both eight-process batches. At `6c9443e` all four forced handover methods passed, including filename collision and removal of a predecessor after close. The checks used Python 3.12.16, synthetic commands and disposable regular files.

**Next.** Reconcile the full workflow, especially the two Debug views, configuration provenance and extracted distribution. Keep shared-controller supervision, multi-writer capacity reservation, bounded historical indexes, durable deferred attempts, production handover and physical evidence open. The [controlling register](0.9.0/rc10/README.md#acceptance-register) distinguishes partial work from qualification.

## 14 December 2026 AEDT — decision validation and continued diagnostics

**Integration input.** [Verify on 0030c00](https://github.com/Julesc013/disktest/actions/runs/49122846001) passed 21 jobs. The Python 3.12.16 lane passed 2,571 regression methods and all 51 CLI cases, then failed a startup journey. Assembly was skipped. [Preflight](https://github.com/Julesc013/disktest/actions/runs/49122846022) passed. `356fb0a` reproduced six false prompts after a destination echo. `b2d572a` passed 23 terminal tests. Recheck the entire startup matrix and the exact integration's own Verify run.

**T10-43–45.** At `7afb1fe`, all 1,536 eight-hit input schedules reached post. Of 840 passing schedules, 768 only reached the initial successful read and 72 observed recovery. The remaining 696 were incomplete, including all observed relapses. No pass had a missing read byte. The input suffix after an actual stop is unobserved. These are synthetic schedules, not independent drives or measured recovery probabilities. The ordered JSONL from `python3 -B tests/probe_rc10_continuation.py --sweep` had SHA-256 `5f21b43b252c7f9c3d705744ecbecc9eb1d442e3906cbc200659a6fa9966b0c7`. At `adf94ae` the initial ATA pending-sector case only ran post. `c281c34` retained the rejection and ran baseline, both selected firmware tests and post without host writes. Seven modules passed 103 tests. Retain growth, unsupported, omission, custody and explicit guard controls.

**T10-44 and T10-57.** All 15 disputed but rehashed sidecars inspected as closed at `548a9d3`. `a2b9f43` bound the proposed result into the job chain and passed 19 tests, including two eight-job batches. All 51 CLI cases matched but only 50 histories inspected. `bdd3bfb` isolated an overwritten target epoch. At [7ebb171](https://github.com/Julesc013/disktest/tree/7ebb1713b24d51f61f8466ac1874ce3e460e9310) all 51 CLI results matched and all 51 histories inspected. Final health was current in 47, attempted but unavailable in three and prohibited for one replacement. The results were 23 PASS, 3 FAIL, 5 STOP and 20 DISKTEST ERROR. A closed error is a recorded unsuccessful job. A passing harness checks the prescribed fault behaviour. Neither establishes production suitability.

**T10-47, T10-57 and T10-60.** At `13dc0ff` dropping the publisher reply left a valid PASS with process exit 2. `b914091` passed eight finalization methods, including lost, absent and damaged publication controls. At `e79a497` release assembly accepted eight invalid or missing inspection summaries. [97f031c](https://github.com/Julesc013/disktest/tree/97f031c0a606608c960e636fe74a14f9157e7a1e) passed 23 receipt and transcript tests. It requires per-scenario inspection, private Debug byte checks and matching identifiers. On that exact input all 51 fresh isolated CLI cases passed both the harness and independent assembly reader. The static and discovered catalogues both contained 2,583 methods. Reproduce with `python3 -B tools/validate_cli08.py --output-dir /tmp/disktest-rc10-cli` in a clean checkout. All focused evidence here is Python 3.12.16 on simulated targets and disposable host files.

**Next.** Verify the resulting receipts and hosted workflow. Continue the attempt queue, mixed-cause handling, controller pacing, long-run journal capacity and crash cuts. Review the [remaining checklist](../TODO.md) before advancing any release gate. No hardware, workshop, release or stable qualification is claimed.

## 14 December 2026 AEDT — finding identity and isolated entry points

**Source and recovery.** The integrated input before this slice was [bbb2aa2](https://github.com/Julesc013/disktest/tree/bbb2aa2bdccc200e280ffcc98acead5401592849). [Publication preflight](https://github.com/Julesc013/disktest/actions/runs/49121269815) passed. [Verify](https://github.com/Julesc013/disktest/actions/runs/49121269814) failed in the external inventory interrupt test. The fixture imported the checkout root. All three signal subcases failed locally with `PYTHONPATH` unset. After `c2124e2`, all 21 inventory methods passed in that environment. Check the containing integration's own hosted run before crediting delivery.

**T10-59.** The collision at `81e89a2` hid three independent notices through one text match. At `886e398`, a live finding owns one warning and only the failed command's observation can identify its bounded diagnostic replacement. Eight focused modules passed 171 tests, then all four cause controls passed including ambiguous command IDs. Closure tests use real warning issuance. Keep failed and limited observations independently visible.

**T10-60–61.** The isolated correction entry and native count refresh failed on `bbb2aa2`. The fix at `7b0000b` passed 44 focused tests and the text route verifier accepted 147 cases with 210 views. Two local control sessions on that input missed different Ctrl+C transitions despite three passing active-control retries. The separately reproduced silent-command redraw regression was corrected in `bc8f76c`. All 42 focused controls passed, as did a full control capture and independent terminal replay across 19 sessions and 44 views. The earlier missed interrupts still require stress testing. These are synthetic, disposable regular-file and process results on Python 3.12.16.

**Continuation.** At [7afb1fe](https://github.com/Julesc013/disktest/tree/7afb1fed16d898a2f146f1f20ba3f6536962b277) shared read stimuli removed five more imports between test modules. Static and live inventories agreed on 2,571 methods with all prior IDs retained. All 77 focused tests passed. Run `python3 -B tests/probe_rc10_continuation.py` for 78 cases, all with completed post, 18 passed and 60 incomplete. The latter remain investigation cases. Rerun with `--sweep` for 1,536 scheduled inputs. Check actual attempted observations independently of unused schedule suffixes.

**Next.** Verify the exact integration. Reconcile the final decision with the recorded health source and retained journal receipts during inspection, including cut points at publication. Continue the outstanding recovery, per-controller scheduling, capacity, endurance and structural gates. No release gate has been sealed.

## 14 December 2026 AEDT — application source and independent proof

**Entry changed.** Use `python3 -I -S -B run.py --version` from a complete checkout or extracted ZIP. The operator command remains `disktest`. Follow the [architecture and product map](ARCHITECTURE.md#target-layout) and the [register](0.9.0/rc10/README.md#acceptance-register). Check the exact integrated tip before using this evidence. The [preceding Verify run](https://github.com/Julesc013/disktest/actions/runs/49119426887) on `dd9f0cb` passed 13 jobs. All nine Python jobs rejected the same step-navigation assertion. Assembly was skipped and [preflight](https://github.com/Julesc013/disktest/actions/runs/49119426896) passed. At `6a03a71` the control verifier distinguished exactly two attempted stages from explicitly explained omissions. All 98 focused control, delivery and history methods passed on that input.

**T10-45 and T10-55.** At `1525644`, three confirmations, separate disjoint evidence and a later challenge were required for ordinary transient read recovery. The 61 focused methods passed. The 78-schedule comparison against `9a2bbfc` showed 12 early or late relapse traces that previously passed and now remain incomplete. At `4527fbc` default Auto read deadlines were separated from explicitly selected ceilings. A virtual 901-second delay at region 33 recovered under Auto and respected a selected limit of 32. The original write time and region limits remain binding. A virtual shift cannot qualify real elapsed use.

**T10-60–61.** `2bc69d4` and `d0293a8` recorded the original paths and checkout name collision. All three layout controls passed after moving 64 modules and renaming the source entry. All 2,561 prior method IDs survived, with three new IDs. On [3a5089e](https://github.com/Julesc013/disktest/commit/3a5089ee2f9fa05da32cd6fe103640790788891f) the ZIP, wheel, pyz and source tarball built. The ordinary-account lifecycle ran 145 checks with the RC4 and RC9 sources. Independent Adaptive qualification passed 141/141. The first 179 delivery tests exposed five historical performance-fixture errors. The corrected rerun passed 132 performance, installer and integration tests. Current documentation and source verification passed 29 checks before this checkpoint. The administrator lane, complete hosted suite, extracted artifact verification, historical receipts and remaining layout work need their own review on the integrated tree.

**Next.** Inspect hosted findings. Continue delayed recovery and controller isolation, independent proof and cause closure, job capacity and restart boundaries. No stage reason proves a missing obligation. Physical qualification, independent review and publication remain outstanding.

## 14 December 2026 AEDT — reviewed work selection and incident evidence

**Latest integration.** Inspect the current branch and its own verification before resuming. [Verify on 902b791](https://github.com/Julesc013/disktest/actions/runs/49117799547) passed 13 jobs. All nine Python versions failed the same three methods and the combined receipt was skipped. [Preflight](https://github.com/Julesc013/disktest/actions/runs/49117799571) passed. Local independent qualification on that input passed 141 methods. The separate startup PTY capture passed 131 sessions, 1,238 prompts and 418 text viewports. Neither replaces the failed matrix. At `d8af643` the affected inventory paths passed 16 controls and five real CLI projections of the USB simulation. A diagnostic history retains the original observed epoch without claiming a stable identity or recoverable job selections.

**T10-43–44, T10-59.** Red cases `06d365b` and `143b081` cover ignored selections, missing rows and entering a diagnostic handler without an actual firmware command. At `9a2bbfc` the selector owns the next operation and reconciles every reviewed key. The medium-error simulation earned an independent long-test proof after a settled failed read. New growth stopped the command. The original rejection and missing read remained. The focused rerun passed 95 tests. In 51 simulated plans, 392 obligations had a terminal row, 51 unattempted rows retained reasons and only replacement prevented post. Other recovery routes still require conversion. An explanation alone cannot justify overlooking a reachable test.

**T10-45.** The 78 scheduled continuations exposed an early relapse that became PASS after identical retries and a late relapse discarding both disjoint read proofs. Preserve the independent red cases at `298707b` and `782e725`. Use `python3 -B tests/probe_rc10_continuation.py` for the schedule comparison and `PYTHONPATH=tests:tools:. python3 -B -m unittest test_incident_windows test_rc10_recovery test_rc10_proofs test_rc10_local_remedy` for the interval, remedy and proof oracles. At `49d33d9` all 63 focused invocations passed, including three repeated challenge cases. In the 78-case replay all six failed, successful, failed traces lost premature acceptance. The next revision must exercise the later fourth check separately from the original three confirmations. An observation trend has no independent release authority. An unmeasured shared path is still unqualified.

**Next.** Keep late and early recurrences unresolved until a materially different challenge can discriminate the cause. Reconcile aged incidents, the 33rd region, explicit restrictions and shared-path load without refreshing write authority. Review actual interruption and resource boundaries before enabling new effects. Continue the outstanding paths and gates in the [acceptance register](0.9.0/rc10/README.md#acceptance-register). No physical execution, issue closure or release.

## 14 December 2026 AEDT — independent delivery and post-close replay

**Resume from the live tip.** [Verify on 648c387](https://github.com/Julesc013/disktest/actions/runs/49115862596) passed 21 jobs. The Python 3.12.16 lane passed all 2,540 methods and rejected all 275 transcript combinations. Complete release evidence was skipped. [Publication preflight](https://github.com/Julesc013/disktest/actions/runs/49115862589) passed. Inspect the new integrated run independently. No current release, readiness seal, endurance or physical qualification is claimed.

**R10-37, 39 and 40.** The red CLI witness `e631dfc` preceded [the decision replay change](https://github.com/Julesc013/disktest/commit/dcbd7508c174a4a0dc0a61cd99a7844c32ba3f45). The private and operator streams end at their respective synchronized prefixes. Verify the single committed card from the approved job, including the original epoch if later observation detects a replacement. Running `tools/capture_transcripts_rc7.py` with `--no-cross` and `--case` for ata-pending, emc-520 and identity-change passed 15/15 CLI captures. The finalization and RC7/8/10 transcript groups passed 25 methods. A separate startup PTY caught a prompt returning after confirmed quit during cooling. Preserve the explicit user interruption and the automatic expiry control.

**R10-40–41.** Shared setup in `aabc377` removed 30 imports between case modules. The move at `9fb900a` retained identical sets of 2,540 DiskTest and 140 independent method IDs. Correct the old combined-install assumption about automatic provider activation and add a separate payload exclusion check. On `cbbe15a`, `tools/qualify_companion.py` passed 141/141. Independent golden and Unicode tests compared 180,000 widths. The synthetic process suite passed 23/23. The original ZIP and 30 catalogue members verified byte-for-byte. Neither the renderer nor its archive was in the 865-member DiskTest source ZIP. The separate receipt assembler missed the new boundary. At `441dfe8` the affected 37 controls passed. Repeat both product suites on the integrated source. The frozen bytes remain in `releases/alsblk/2.0.0/`.

**Next.** Follow T10-43 and T10-59 for scheduler handover and omission accounting. Continue T10-45–47 and T10-55–57 for deferred recovery, shared load, custody and durability before relaxing any effect gate. The DiskTest source migration and independent installation matrix remain open. A passing suite does not substitute for gate-specific review.

## 14 December 2026 AEDT — result migration and suite isolation

**Resume here.** Start with [c70330d](https://github.com/Julesc013/disktest/commit/c70330dbc8ab01f43874cf99dbf8137b1c475289), then inspect the containing integration's own verification. The [first Verify run](https://github.com/Julesc013/disktest/actions/runs/49114612623) on `94d506d` passed 13 jobs but all nine Python regression jobs failed on the same 24 methods, with 35 failed assertions and three errors including subtests. [Publication preflight](https://github.com/Julesc013/disktest/actions/runs/49114612632) passed independently. This is failed verification, without release authority.

**Corrections.** T10-46 / T10-54 at `a2c3f8b` uses one target observation clock across pause and command changes. The 31, 45 and 59 second controls previously ran at 60 seconds. An initial change suppressed independent callbacks. Binding each deadline to its observer fixed the late-mount and worker checks. The focused rerun passed 44 methods. The sandbox lacks native fio and skipped four observer checks in the earlier run. Verify these on hosted Linux.

**Outcomes and evidence.** T10-48 / T10-57 at `98d2141` introduced [schema 2](QUALIFICATION_REPORT.md) and the four public results. The seven failing T10-48 assertions at `c70a5cf` included mixed cancellation, internal error and recording failure with a confirmed drive finding. Preserve the finding while reporting failed automation. R10-33 / T10-53 and R10-40 / T10-60 fixture corrections at `c70330d` retain actual completed executions for delivery, isolate interrupted state across methods and preserve current self-test intent. The overlapping Python 3.12.16 reruns passed 104 outcome and report methods, 16 control and origin methods and 33 review, recovery and self-test methods. Reproduce with `python3 -B tests/run_suite_08.py --report-json /tmp/disktest-suite.json`. These focused checks do not replace the full rerun.

**Next.** Check the new hosted input, including CLI, installation, control and extracted package consumers. Continue R10-23–26 and R10-35 with representative failed intervals, controller pressure, exact observation windows, independent delayed challenges and backlog fairness. R10-36–41 remain open, including storage exhaustion, interrupted publication, restructuring and release qualification. No physical test or readiness seal.

## 14 December 2026 AEDT — first RC10 execution and evidence changes

**First integration.** At `a2682eb` the Dell simulation exceeded the batch deadline. The concurrent full suite also exposed the short CLI deadline and assertions about premature log publication and late replacement reads. [T10-49 and T10-60 changes](https://github.com/Julesc013/disktest/commit/d74c7323be4d69de88fa88b79dae946e2ea455e6) retain each case and check package-qualified method IDs. Static and discovered sets agreed at 2,534 methods on that input. The four-worker CLI replay passed 51/51 on runtime tree `39394507c085a54fadef54c07c1b5b5c56b73a0da8c4e27ae21bca4bf83f5f04` under Python 3.12.16. Dell took 74.185 seconds and triggered two warnings. The 300-second hard limit is for synthetic harness containment only. The [projection controls](https://github.com/Julesc013/disktest/commit/6e107aa2a6546348ede1124a76372ee29218fc03) retain pre- and post-observation replacement cases. Inspect the containing dev workflow before crediting the first integration. No readiness gate has been sealed.

**Resume from the live tip.** Base `75ff83f`, tested runtime [a2682eb](https://github.com/Julesc013/disktest/tree/a2682ebe04539b7e2efaf182fe7adf4704d2b549). Compare `dev` with `work/rc10/close-evidence` before editing. R10-23–24, 31–33, 37 and 39 are partial. [The register](0.9.0/rc10/README.md#acceptance-register) remains open. Do not promote from these checks.

| Witness and repair | Local Python 3.12.16 evidence |
| --- | --- |
| T10-44 · `72d7ae8`, `4577cb4`, `b1be255`, `e600338` | Eight failures on the original six methods. The stale final source changed from 32 °C to the observed 39 °C after two reads. The in-process replay at `4577cb4` reached post in 50 of 51 scenarios. Replacement was fenced. A separate SAS simulation caught a flush at index 80 after sample 69. The repair moved persistence before sampling, kept removal independently gated and passed 80 focused checks. |
| T10-57 · `c7b22e8`, `0844f38`, `90b9836`, `5abcf16` | The two injected mandatory close failures stopped publishing PASS. The job prefix is prepared until the private sibling decision binds its digest, closed journal bytes and assessment. 33 checks passed including deletion, corruption, isolated Debug failure and concurrent jobs. |
| T10-51–53 · `f97ca2a`, `0ba498c`, `59faf48`, `a2682eb` | Three restore collisions each overwrote seven current choices. Preserve selected settings, including local choices and explicit defaults. Keep isolated heat advisory with protection off. 129 checks passed across temperature, continuity, adverse evidence, local recovery and post. Display thresholds remain provisional. |
| T10-59 · `9200134`, `e73fb16`, `0f2f21c` | One SATA SSD replay went from 26 redundant selections to zero with all 11 live checks retained. 112 methods passed. Across 51 in-process simulations, all 333 reached attempts and 32 conditional decisions agreed on their operation key in shadow mode. This comparison excludes work the old executor never reached. |

**Reproduce.** Run `PYTHONPATH=tests:. python3 -B -m unittest test_approved_work test_final_observation test_bench_policy test_rc10_job_finalization test_rc10_state`. The counts above are overlapping, source-specific focused checks with no skips. The full suite and four-process CLI checks started on a detached checkout of `a2682eb`. Confirm the corresponding hosted runs before crediting a later input. All device observations here are synthetic.

**Next.** Reconcile broad regressions. Review public result mapping, confirmed cancellation, storage exhaustion, interrupted commit, loss of mandatory telemetry and every remaining adverse-work transition. Extend selector coverage beyond the restricted post turn. Preserve deadlines, deferred ranges, relapse and controller-pressure witnesses before replacing those owners. Reconcile recursive suite and static discovery before moving tests. The full T10-43–61 register, installed matrix, actual endurance, independent review and all publication and workshop gates still apply. A Git rollback cannot reverse drive effects or grant authority to resume an earlier job.

## 13 December 2026 AEDT — architecture and repository integration

**Package link correction and worker reconciliation.** [f0fd510](https://github.com/Julesc013/disktest/tree/f0fd5107bd9c2d8caf8040f5ae55afdefb459d0f) added revision 3. Its [preflight](https://github.com/Julesc013/disktest/actions/runs/49103909876) passed. The [extracted package verification](https://github.com/Julesc013/disktest/actions/runs/49103909932/job/151048206215) failed because two new links from the architecture guide pointed into `.github/workflows/`, which exists only in the checkout. Link to the pinned workflow sources on GitHub. Keep the package allowlist and link checks intact. Check the follow-up commit’s own hosted run. The [review of 41 worker refs](0.9.0/rc10/CONTINUATION-PLAN.md#worker-refs-reviewed-on-13-december-2026-aedt) identifies the overlapping changes to reconcile without importing old evidence. T10-44 remains first.

**Resume here.** [Revision 3](0.9.0/rc10/README.md#incremental-replacement) adds R10-39–41 / T10-59–61. The [path and decision audit](ARCHITECTURE.md#8-structural-debt-that-remains) covers [8d472b65c12aa32e2aea163e5d07a1ae8f7245fa](https://github.com/Julesc013/disktest/tree/8d472b65c12aa32e2aea163e5d07a1ae8f7245fa), tree `e0da892307c69f3ae690004c7a584df63903f2ef`. This is a static planning change. No source move, test execution, hardware exercise or readiness change was performed locally. See the [revision 2 observations](0.9.0/rc10/CONTINUATION-AUDIT.md#revision-2-baseline) for the earlier executed evidence. Check the containing commit's hosted results separately.

**Next action.** Fetch the live dev and work refs, inspect pending changes and [reconcile worker ownership](0.9.0/rc10/CONTINUATION-PLAN.md#integration-handoff). Keep T10-44 first. On a work branch preserve the failing late-read and missing-post observations beside `tests/test_rc10_proofs.py` on the existing paths, including the unchanged, cancelled and replaced-target controls below. Capture T10-57 and T10-51–53 before changing their owners. Inventory current discovery, consumers and package inputs in parallel. Keep moves separate from behaviour changes. The [structural checks](0.9.0/rc10/CONTINUATION-VALIDATION.md#structural-acceptance), T10-43–58, independent G1–G9 review, integrated candidate, G10 downloads, field pilot and G11 remain open. Earlier failures and skipped lanes keep their recorded scope.

## 13 December 2026 AEDT — RC10 planning revision 2

**Revision 2 checkpoint.** [Revision 2](0.9.0/rc10/README.md) defines the outcome and bench rules. Follow the [acceptance register](0.9.0/rc10/README.md#acceptance-register) and [implementation order](0.9.0/rc10/README.md#implementation-and-release-order). R10-31–38 and T10-51–58 extend the existing obligations. All new behaviour is open. A thermal-only warning is advisory by default through final assessment. Continue useful approved work without a whole-job expiry and investigate every production DISKTEST ERROR. Preserve effect limits, fresh post, a single committed result and the independent release gates.

**Reviewed input.** [8bc8d3f343358383264dc0b350f855dddc0b032d](https://github.com/Julesc013/disktest/commit/8bc8d3f343358383264dc0b350f855dddc0b032d) passed [23 Verify jobs](https://github.com/Julesc013/disktest/actions/runs/49089739647) and [publication preflight](https://github.com/Julesc013/disktest/actions/runs/49089739663). The [pinned audit and runnable probes](0.9.0/rc10/CONTINUATION-AUDIT.md#revision-2-baseline) reproduce missed and stale post, a persistent isolated thermal HOLD, lost current guard and timer choices, early PASS on job close failure and a passing report that remained available after a Debug close failure. Historical indexes and archived synthetic transcripts were checked separately. No private material was imported.

**Local checks.** Python 3.12.16 passed 222 focused methods without skips on the reviewed input. Run the following from the repository root as an ordinary account. The existing tests describe legacy behaviour. Use the [new fixture expectations](0.9.0/rc10/CONTINUATION-VALIDATION.md#revision-2-fixtures) for corrective work.

```sh
PYTHONPATH=tests:. python3 -B -m unittest -v \
    test_temperature_core_081 test_temperature_settings_081 test_health_continuity_081 \
    test_settings_083 test_rc10_restore_limits test_stable_recovery_090 test_rc7_firmware_history \
    test_rc10_field_extent test_rc10_job_finalization test_rc10_history_serialization \
    test_rc10_history_transport test_rc10_history_inspection test_rc10_local_remedy \
    test_rc10_proofs test_rc10_recovery test_rc10_stage_recovery test_rc10_state \
    test_rc10_summary_compaction test_field_final_08 test_rc7_surface_recovery test_rc9_reader_recovery
```

**Next commit.** Fetch current dev and verify the remote SHA. Use the [checkpoint protocol](0.9.0/rc10/CHECKPOINTS.md) to preserve a failing T10-44 witness on a work branch. Port the [late-read probe](0.9.0/rc10/CONTINUATION-AUDIT.md#a-stale-final-source-after-new-work) into a focused test beside `test_rc10_proofs.py`. Assert that every eligible adverse case attempts post and that the selected source follows the last material operation. Include unchanged, cancelled and changed-target controls. Require agreement across stage proof, assessment and delivered views. Capture both T10-57 close failures before changing result delivery, then the thermal and settings pairs. Do not weaken the existing validators to obtain passing tests.

This single documentation change leaves runtime, fixtures, installer, readiness register, main, tags and releases unchanged. Check the containing commit’s own hosted runs separately. T10-43–58, elapsed endurance, G1–G9 review, exact-candidate qualification and delivery, the post-publication workshop pilot and G11 stable work remain open.

## 13 December 2026 AEDT — unified specification, revision 1

**Revision 1 checkpoint.** The [RC10 specification](0.9.0/rc10/README.md) is the single decision and implementation entry point. Earlier drafts retain supporting detail. Update [R10-23–30 and T10-43–50](0.9.0/rc10/README.md#acceptance-register) with each affected change. The implementation remains open. This planning commit changes documentation only and confers no new authority or release readiness.

**Tested input.** [6b1fd6d](https://github.com/Julesc013/disktest/commit/6b1fd6d94d75650b87f509eb1a870383e3fecb16), [Verify](https://github.com/Julesc013/disktest/actions/runs/49081578230) and [preflight](https://github.com/Julesc013/disktest/actions/runs/49081578254). The hosted run passed all 23 jobs under the legacy expectations. The local standard four-process CLI run timed out twice on the simulated Dell case. Serial and longer eight-process observations passed separately. The cause of the local timing difference remains open. See [health and concurrency evidence](0.9.0/rc10/CONTINUATION-AUDIT.md#final-health-and-shared-load).

On the same runtime, all 51 in-process plans selected post. Only 41 reported COMPLETE with a health source ID. Two were LIMITED and eight never entered it. A new CRC fixture triggered diagnostic reads after the nominal final sample and produced different temperatures in the cited evidence and the final-health field. No false PASS is claimed. The 131 focused tests passed on Python 3.12.16 without skips. Reproduce from the repository root.

```sh
PYTHONPATH=tests:. python3 -B -m unittest -v test_rc10_field_extent test_rc10_job_finalization test_rc10_local_remedy test_rc10_proofs test_rc10_recovery test_rc10_restore_limits test_rc10_stage_recovery test_rc10_state test_rc10_summary_compaction test_field_final_08 test_health_continuity_081 test_stable_recovery_090 test_rc7_surface_recovery test_rc9_reader_recovery
```

**First implementation commit.** Preserve a failing test for T10-44 from the [runnable trace](0.9.0/rc10/CONTINUATION-AUDIT.md#final-health-and-shared-load), with no diagnostic follow-up, late reread, missing telemetry, lost target and cancellation controls. Assert the selected observation set follows all material work and agrees across ledger and output. Add T10-43, T10-45 and T10-46 before replacing the corresponding decisions. Prove durable custody before changing effects. G1–G9, exact candidate verification, physical workshop work and stable acceptance remain separate. Check the current remote tip and its own workflow before using any prior result.

## 13 December 2026 AEDT — unattended overnight completion is required

**Earlier planning checkpoint.** Follow the [unattended review, measurements and U01–U12](0.9.0/rc10/OVERNIGHT.md), [coordinator and all fourteen stages](0.9.0/rc10/CONTINUATION-PLAN.md) and [earlier scenario matrix](0.9.0/rc10/CONTINUATION-VALIDATION.md). A drive can have a true disqualification while the program still owes work. Every incomplete job remains visible. Restrict effects and supervise the worker. Never let lifetime retry counts, idle age, a new region or a lucky success streak decide the drive. Keep the candidate unpublished until the corrective work and the independent review are complete.

Reviewed [4bffa91](https://github.com/Julesc013/disktest/commit/4bffa91be1f3d604ea84f6f6e0abb76a90a07ef1) and its [prior verification](https://github.com/Julesc013/disktest/actions/runs/49056930920). [Limits](https://github.com/Julesc013/disktest/commit/ced8a95a64366623b14aaac3dda184a5ced22afc), [completion contract](https://github.com/Julesc013/disktest/commit/0c82dca407ee56749481471d7c82362cfad2ef72) and [parallel reproduction](https://github.com/Julesc013/disktest/commit/2a246fb80125462857fec9fefcf589cb2f8a1595) are planning checkpoints. The three-setting test ran 4,608 simulated executions. All 1,536 normalized records matched across settings. Each configuration produced 936 PASS and 600 HOLD. Six selected eight-process batches returned three PASS, two FAIL and three HOLD per batch. The 396 round-setting executions and the simulated-clock boundary tests describe the unchanged implementation. No controller, long elapsed soak or physical drive was qualified.

Focused regressions on Python 3.12.16 passed 80 methods without skips. Reproduce with `PYTHONPATH=tests:. python3 -B -m unittest test_rc10_recovery test_rc10_field_extent test_rc10_restore_limits test_rc7_question_recovery test_rc7_surface_recovery test_evidence_07 test_recovery_09`. This documentation-only integration has its own dev workflow. Check the merged SHA before borrowing any evidence. No production code, installer, readiness register, publication branch or tag changed.

**Next implementation.** Preserve failing action-history tests for C01–C05, C16–C17 and U01–U06. First make a valid delayed return past the old 900 s expiry, retention across region 33, a late relapse, a mandatory post check and continued safe coverage after an adverse finding independently testable. Replace the one-way decision points with pure pending-work selection and independent finality checks. Start with approved reads and comparisons. No new unattended write authority. Continue the remaining slices in order. Keep G1–G9 open, qualify and publish the candidate only after review, then do the physical workshop pilot before stable.

## 13 December 2026 AEDT — investigation must finish inside the procedure

**Earlier planning checkpoint.** Read the [source and scheduling audit](0.9.0/rc10/CONTINUATION-AUDIT.md), [control flow and per-stage design](0.9.0/rc10/CONTINUATION-PLAN.md) and [implementation and test sequence](0.9.0/rc10/CONTINUATION-VALIDATION.md). The owner clarified that continuing safe investigation is a release requirement. The previous software matrix passed its own expectations. It did not test whether all available recovery actions had been exhausted. Do not publish on that evidence.

[Baseline a508242](https://github.com/Julesc013/disktest/commit/a508242ff87987456cb3ad7bef53efe286c966e4), [probe 26b2b75](https://github.com/Julesc013/disktest/commit/26b2b757cf587975ef61f83d24584db734137783), [architecture and all fourteen operations 98adfb2](https://github.com/Julesc013/disktest/commit/98adfb2f00a5c1916e649077fea23488e3572fb1). The scheduling work adds a test-only probe and planning records. No runtime or approval changes. No physical test, release branch or tag. The earlier qualification report is preserved at its tested revision.

The 51 CLI cases met their old expected labels. The focused run across all 19 RC10 test modules plus completion, recovery and evidence controls ran 252 methods, 251 passed and one native fio check was skipped. The 78 scripted rows and the separate 1,536 eight-hit schedules are characterization, not additional passing unit tests. The latter reduced to 66 observed device, signal and hit-pattern combinations. In 42 cases the job held with only successful scripted requests remaining. Another 150 passed after recovery with an unobserved later scripted failure. These are opportunities for investigation, not estimates of field accuracy.

**Next executable work.** Commit red C01–C05 and C16–C17 action traces with independently specified expected transitions. Start with the HPE FFF gap, the FSSF delayed relapse and persistent and mixed-path controls. Separate a stage from an attempt. Add a pure pending-work model and apply it first to already approved read and compare paths. Prove all new finality conditions before advancing the independent G1–G9 review. Keep physical qualification after the candidate and before stable.

## 13 December 2026 AEDT — a508242 software verification complete, independent review pending

[Qualification report and 51-case matrix](0.9.0/rc10/QUALIFICATION-a508242.md) · [Exact dev commit](https://github.com/Julesc013/disktest/commit/a508242ff87987456cb3ad7bef53efe286c966e4) · [Verify](https://github.com/Julesc013/disktest/actions/runs/49005041670) · [Preflight](https://github.com/Julesc013/disktest/actions/runs/49005041725)

Git tree `2b1de19b7c3fe99bd4ef8ee8342943eb95c8989f`, runtime SHA-256 `ee60de16f1d09b82fbbe8d2a7320abe4a27992f3f4638e47cc80737ebd97dcab`. All 23 verification jobs passed. Every Python lane passed 2,510 methods with zero skips. Verified 22 downloaded archive digests and rebuilt the 12,437,472-byte validation file byte for byte. Repeated both sets of 27 adverse controls, twelve GNU dd probes, 91 historical groups, 11 stress cases, 204 packaged scenario runs and guided setup. No timing advisories on this revision. Physical checks executed zero. The release register correctly rejected the unsealed input.

This evidence follows the frozen dev commit on the review branch. Obtain an independent trace and disposition for each of G1–G9. Resolve any findings and integrate the reviewed files and release notes before computing a new fingerprint. Seal only the active register in the subsequent commit. Follow the [guarded publication procedure](0.9.0/rc10/IMPLEMENTATION-AND-DELIVERY.md#k-decision-and-exact-publication-sequence). The workshop pilot follows candidate delivery and remains required before stable.

## 13 December 2026 AEDT — fio job identity and counter reconciliation

[Integrated 8e5be29](https://github.com/Julesc013/disktest/actions/runs/49003023725) passed all 23 hosted jobs. Every Python lane from 3.8 to the 3.16 preview passed 2,508 methods with no skips, including all 14 skipped locally. Twelve Linux userspaces, 67 native disposable-file checks, 149 administrator checks, 82 screen contracts and 434 frame bindings passed. The five-case profile passed without advisories. All 22 archive digests matched. Independent reconstruction from the 21 input archives and local ZIP reproduced the 12,470,334-byte validation file, SHA-256 `dda225dcd00801504cc7a9137c647d85a63e5ae7432d1d49b8876cc9e48d7fee`. The local ordinary-account lifecycle passed 145 checks. The [software review](0.9.0/rc10/SOFTWARE-REVIEW-2026-12-13.md) explains the four-route installation and CLI checks.

Subsequent [failing controls](https://github.com/Julesc013/disktest/commit/114083907e865efd49eec07ffe181d0e4ef22a69) exposed 27 false passes, 12 deficient counter checks and four incorrect initialization fallbacks. The [corrected work](https://github.com/Julesc013/disktest/commit/f8ab03255ecb7c80b20f3e309d1d1fa5fa589dd0) has Git tree `00afc6f1c8d758102c3ffc7c3ed2aa29c788f6ab`, runtime SHA-256 `ee60de16f1d09b82fbbe8d2a7320abe4a27992f3f4638e47cc80737ebd97dcab`. The fetched source passed all 51 synthetic cases, 38 of 39 focused methods with one unavailable fio test, historical replay, 12 GNU dd probes and 11 stress cases. Peak RSS at 100,000 retained observations was 279,996 KiB. Stress receipt SHA-256 `487292d2ce947299a3bbfa968d4a38aeb401384853236bda0945325d8d7c83d1`. No physical target operations.

Next verify the exact new dev merge and reassemble its hosted evidence. Keep all nine release gates open until independent review. Record the reviewed documents and any resulting corrections, update the release body, seal only the register in a separate commit, then verify that exact source before triggering the [guarded publication sequence](0.9.0/rc10/IMPLEMENTATION-AND-DELIVERY.md#k-decision-and-exact-publication-sequence). Workshop evaluation follows publication.

## 13 December 2026 AEDT — complete terminal report checks and historical replay

See the [software review](0.9.0/rc10/SOFTWARE-REVIEW-2026-12-13.md) and [aggregate historical results](0.9.0/rc10/receipts/field-replay-20261213.json). From dev [1df012c](https://github.com/Julesc013/disktest/actions/runs/49000989379), 16 of 27 additional fio probes incorrectly reached PASS. A separate six incompatible verification options and six malformed dd summaries also bypassed their respective checks. Corrected work [02e4551](https://github.com/Julesc013/disktest/commit/02e4551a707731ff89022ba8f8178465b7fb2b21), tree `bb38d5a13ce303ba02056ed2f69dad291597e790`, runtime `3988ba2889f93c0f52aa0c82ad8a535443694b390cfbbbb5130ddf66bcd29347`. Verified the actual fetched work tree. All 27 inconsistent read reports now withhold credit, nine with a connection hold and 18 with incomplete evidence. The 298-method selection had ten unavailable native fio cases. All 225 subsequent dd and recovery checks passed. The two selections overlap. The release readiness register remains open.

On the same fetched tree all 11 stress cases passed, including 100,000 observations at 280,088 KiB peak RSS. Receipt SHA-256 `e19b976c687894cef6292e4223597bac8c0925d4c767c766289e336452106886`. Independent specimen files reproduced all 12 actual dd checks. The 91 historical groups retained their routes. Tests now cover four fault modes across all 14 derived geometry classes, with fabricated drive identities and aligned capacities. No original private command or customer material was committed.

Next fetch the dev merge, run the full suite, package and lifecycle checks, review actual hosted results, independently reconstruct validation, and record a G1–G9 disposition. No manual tag, candidate branch, stable change or physical acceptance in this checkpoint.

## 13 December 2026 AEDT — verified recovery, fault injection and command routing

Remote work [4c12f0e](https://github.com/Julesc013/disktest/commit/4c12f0e872512cc86c5392e110de46ebf04e999a) fetched independently, tree `eab775639979c4fadf6ee0bb70d55ac4c66a3987`, runtime `eb894554a62dcc603adbdc95f198c0251e975973c5f47d86719ba551189245d0`. Prior integrated [330db15](https://github.com/Julesc013/disktest/actions/runs/48998885393) is a different program. The next integration needs its own Verify and publication preflight.

- [Red 45ec42d](https://github.com/Julesc013/disktest/commit/45ec42d42bfbbfb2c55fe6c62ea1e21332ede925) produced four false SCSI holds and five contradictory fio passes. [Fix a09ec6a](https://github.com/Julesc013/disktest/commit/a09ec6a6316c284aecc9c2d582ff9920dfd320a7) binds endpoint, operation, range, errno and job. Recognize the actual selective SCSI health query and still require two fresh health records, three stable reads and restoration of the affected range. The previous one-sector control reported its error beyond the requested extent. Corrected the positive fixture while retaining an explicit out-of-range rejection. 137 focused methods, 130 passed, seven native fio skips.
- [Worker and collision tests](https://github.com/Julesc013/disktest/commit/58fb5f4fbb5bf3a00658cbed07a11a51cd3c0bde) passed 28 focused methods. Eight concurrent processes included three identical order and serial pairs plus a pre-existing log. A separate worker used real temporary-file reads with injected EIO and an independent sentinel check. A worker exiting after a partial write could not return a success receipt. No physical device or kernel fault injection.
- [Red 83e8623](https://github.com/Julesc013/disktest/commit/83e86236bc8bc658202bc51f6757ae561a46ba83) exposed four ambiguous job inputs and one misleading digest label. The corrected command boundary rejects blank and repeated selectors before configuration. Runtime and launcher digests now have distinct labels. 191 focused methods passed, including the earlier controls. Counts overlap.
- Eleven event, journal and observation stress cases passed on 4c12f0e, including 100,000 observations at 276,072 KiB peak RSS. The 512 MiB process limit held. This is a bounded synthetic test. The ledger still retains per-command history. Receipt SHA-256 `ab4c666feeee1bd33f3798ae1f856ef16df6e04f703da338d0f50482d8bdf8d4`.

Next verify the newly integrated dev source, managed lifecycle, complete hosted matrix and independently assembled validation. Keep G1–G9 open until reviewed against the chosen input. No RC10 publication, main change or physical evaluation in this checkpoint.

## 13 December 2026 AEDT — delivery and operator review

From dev `3f17745`, work [af97acf](https://github.com/Julesc013/disktest/commit/af97acf794a5a209ea855ec9ae9269f5d0e82ee1), tested tree `a272fb9f95cd0c5c9ff2512224f9bd3f3ce7c1ef`, runtime `11034a65feff7c629aa2b277063506c22c9b807e85baeae45aaaabce92d02983`. Removed historical gallery trees and nested receipt archives from the distribution only. All source evidence remains in Git. Two local builds were byte-identical. From 7404865 to this tree the installable ZIP fell from 126,570,205 to 4,990,393 bytes, portable from 1,725,556 to 469,604, wheel from 1,737,736 to 474,469 and build source from 336,466 to 334,751. Path-safe instructions and actual movable command/status checks passed. 99 installer and distribution methods, 79 policy/interrupt methods (overlapping sets), 3,410 extracted checks without suite binding and 145 ordinary-account lifecycle checks with RC4 and RC9 passed. No administrator or physical trial locally. Exact publication bytes will vary with commit identity.

The owner requested proportionate performance goals. The [version-bound policy](PERFORMANCE.md) keeps startup, interruption, memory and restricted routes strict and discloses prior crossings for three complete synthetic workflows. Local applied 100-process receipt SHA-256 `7b72bf9749feac19542ccd26a86d2b20e391a511a634ae3c1face4e5220efc07`, independently verified against RC9. Median HDD 517.729→532.654 ms, SSD 538.978→559.629 ms, restricted 350.985→293.525 ms, encrypted 443.419→426.696 ms, startup 273.519→232.617 ms. Zero observations or failures even at the old budget. Local receipts use local commit metadata with equal Git trees and cannot replace final hosted evidence. Next broaden injected fault and concurrency tests, inspect current full CI and reconcile exact source before any candidate branch. G1–G9 still open.

## 13 December 2026 AEDT — reject contradictory recovery evidence

Resumed at dev `7404865745692b8fdfa843cf026d56844852dd09`. [Verify 48984647912](https://github.com/Julesc013/disktest/actions/runs/48984647912) passed 21 jobs. Python 3.12 passed 2,484 methods, 51 CLI scenarios, terminal evidence and 67 native file checks, then failed the SSD time budget (0.829849 to 0.989841 s). Its later installer checks and final assembly were skipped. Preflight passed. Owner prioritizes real responsiveness, correctness and a simpler distribution. Keep this failed measurement visible.

[Red on the same runtime](https://github.com/Julesc013/disktest/commit/14682676c25f55732358653c3fef0590786c8395) exposed eleven failures, including three malformed confirmation records followed by a misleading PASS. Admission, dispatch and final review now require a real short count before status-zero recovery. A replacement must establish exact completion or an eligible, settled fault. A separate range diagnostic had also trusted a last count after an earlier overrun. Shared bounded dd parsing closes both paths. Python 3.12.16 `PYTHONPATH=tests python3 -B -m unittest test_rc10_recovery test_rc10_local_remedy test_rc10_stage_recovery test_rc10_field_extent test_evidence_07 test_rc7_surface_recovery` passed all 63 methods after correction. Synthetic only. Next verify field and concurrency controls, simplify distribution, review performance policy and complete fresh software qualification. No publication or physical trial.

## 13 December 2026 AEDT — continued RC10 software and release-candidate qualification

Owner clarified release candidate is for subsequent controlled physical workshop testing, not stable acceptance; software/delivery gates and strict target authorization remain required. [Continuation and exact red evidence](0.9.0/rc10/POSTQUALIFICATION-2026-12-13.md). Recovered dev `9e7e10547dedc604713286d8bcb8d894cb619c8a`; no candidate branch/tag, main/RC9/stable unchanged. Actual Verify 48965909461 failed the applied wall profile (HDD +19.91%, SSD +19.81%, encrypted read +16.52%; original raw profile retained), and 3.11 artifact finalization ECONNRESET; 20 jobs passed, assembly skipped. Earlier c0adea1 success retains historical scope; do not waive failures or release this input. Next: robust healthy-path overhead correction, actual disposable fault, attribution/false-failure and concurrent controls, exact automated requalification, independent reviewed software gate seal, candidate preflight/actual publish and public download. Physical/operator/company G11 follows actual RC trial before stable.

## 12 December 2026 AEDT — exact RC10 development automated qualification passed

The exact integrated dev source `c0adea1386c3f53f4e4842ea15e864b6b9d86fe1` (tree `06b10ae57744aa9025446f4d113e2157c6add796`, runtime `6fb33538dd4d9f36d0af8f180e4c8bfd330b5f9695f7d39296ac2d35f3421296`) [Verify 48963863405](https://github.com/Julesc013/disktest/actions/runs/48963863405) **passed all 23 jobs**; publication preflight passed. Independently downloaded and SHA-256 verified all 21 lane ZIPs plus official assembled validation artifact, all nine 2,474-method/51-CLI lanes with no skips/errors/failures, 12 named userspaces, 67 native disposable-file checks, 82/434 representative screen, 149/149 actual isolated administrator lifecycle, unchanged applied profile HDD +10.97% / SSD +9.67% passed. Independently reassembled official 20,555,530-byte VALIDATION.json **byte-identically**, SHA-256 `5539a07b51b42680ad2a4a4e1cd9f55e8905bce76e463d247d5c4a167be86dbf`. [Exact qualification supplement](0.9.0/rc10/FINAL-LOCAL-QUALIFICATION-c0adea1.md) and [all 51 synthetic outcomes](0.9.0/rc10/SCENARIO-MATRIX-c0adea1.md); canonical report covers 22 requirements, 42 test families and all fourteen stage operations; first five merges plus performance merge, 24 commits, all runtime work on dev. Exact final local suite 2,474/14 fio skips, 145 user install, full 82/434 and repeated four-format/package verification passed. Subsequent documentation-only integration does not change the tested runtime or retroactively qualify new source input; review/seal and final exact candidate qualification still required. No physical, workshop/operator/company/independent stable acceptance, no RC10 release/tag/branch, no main/latest-stable change. G1–G9 remain unsealed; next W8 actual controlled pilot, owner/site/license decision and independent gate review, then W9/W10 only if applicable. Preserve actual predecessor performance failures and current successful source-bound evidence.

## 12 December 2026 AEDT — resumed corrective engineering, measured performance and exact local qualification

The [resumed engineering and acceptance report](0.9.0/rc10/RESUMED-ENGINEERING-REPORT-2026-12-12.md) reconciles all 22 R10 requirements, 42 T10 families and fourteen registry operations. Actual first frozen dev `e5c2b9b56b61a92d771ba68fcd2b5a6102239c1e`: 2,472 local methods (14 fio skips), all local screen/package/user lifecycle checks; all nine hosted suites 2,472 methods/no skips, twelve userspaces, 82/434 screens and 67 native regular-file checks pass, but hosted applied HDD +19.64% and SSD +19.95% fail. No later administrator/assembly result. Local SSD gate also failed. Preserved remote red `037ec83` / `3cca6d0`, narrowed nonblocking writer readiness protocol, 1,183 acknowledgements unchanged / selectors 2,461→1,277, 206 focused passes/two fio skips. [Passing corrected applied profile](0.9.0/rc10/receipts/w7-local-profiles/1bcc26b-applied-review.md) all five/100 processes, thresholds unchanged. Independently fetched corrected `0538a0134bbf018cd3d0e83bf7671f068c7e1434` (tree `b3f8f5f8a4231870c6d4c7991c50156c3311cb8c`, runtime `6fb33538dd4d9f36d0af8f180e4c8bfd330b5f9695f7d39296ac2d35f3421296`): **2,474 methods (2,460 pass, 14 fio skips, 0 failures/errors), 51 CLI, 275 transcript, 131 startup, 19 control, 147 route, 82/434 screen, 145/145 actual user lifecycle, two reproducible four-format builds, 35 source / 12,312 extracted checks**. Scoped duplicate words 643→0; total Normal −3.01%, summary −19.44%. Source-bound compact actual receipts retained. No physical or system-admin test locally, no owner/company acceptance, no RC10 release/branch/tag or stable change. G1–G9 unsealed, guard rejects. Next integrate this source/report and run new exact dev Verify; review actual native/profile/system/assembly, retain failures and fix genuine blockers, then W8 and W9/W10 through applicable acceptance. Do not restart from the historical W2 planning statements.

## 12 December 2026 AEDT — exact workshop-scale read-failure admission

The [red witness](0.9.0/rc10/receipts/w5b-field-read-admission-red-20261212.md) exposed extra rereads on unbound native diagnostics, despite the correct independent closure refusal. [Green receipt](0.9.0/rc10/receipts/w5b-field-read-admission-green-20261212.md): 130/130 focused methods, including exact 208 GiB accepted prefix after a fourteenth partial ENODATA command, valid 512/4Kn transient tail recovery, no recovery borrowed by a different endpoint or unstructured fio text. Preserve the strict downstream proof and separately authorized diagnostic routes. Next complete final integrated qualification from an unchanged exact remote tree; no physical device, release or stable change.

## 12 December 2026 AEDT — complete current representative software screen review

Recovered the original S58/hosted failure, then extended the nine actual current route identities and eleven semantic bindings. [Independent complete text replay](0.9.0/rc10/receipts/w7-current-screen-routes-green-20261212.md) at local `8a1acbd`, remote equal tree `06b8946`: 275 transcript invocations, 131 startup sessions/418 viewports/1,239 prompts, 19 control sessions/44 viewports, 147 route cases/210 viewports, 82 registered software screen contracts/434 real bindings passed. Review closure does not claim actual human usability or physical devices. Keep final exact-source rerun after subsequent fixes; next reproduce and correct the workshop-scale ENODATA read admission mismatch. No release/main changes.

## 12 December 2026 AEDT — actual installed synthetic qualification and independent restart

Starting remote `3aa88d479944505c8848582007f8ab1a176fa8db`; [red witness](0.9.0/rc10/receipts/w7-installed-job-journey-red-20261212.md). Exact local package/direct installed entry at `4b1a0b9` (remote equal tree `737cd912`): [145/145 ordinary-account installer/lifecycle and actual synthetic job/review checks](0.9.0/rc10/receipts/w7-installed-job-journey-green-20261212.md), four formats/checksums, 38 passing focused methods including eight concurrent job records. The installed procedure completed a synthetic recovered read, correctly retained a cancelled job, declined fresh work after saved-setting adoption and performed a newly approved run with independent job/epoch. Zero physical target operations. Administrator, actual hardware, final exact-source hosted and screen evidence remain open. Next complete current terminal mapping and integrated qualification; no release or main changes.

## 12 December 2026 AEDT — exact conditional recovery scope disclosure

Continued from `0e3605568ee444b0354cf2089469c90d188f37ce`, preserving the remote [red witness](0.9.0/rc10/receipts/w6-correction-scope-red-20261212.md). [Green receipt](0.9.0/rc10/receipts/w6-correction-scope-green-20261212.md): 104 focused methods pass. The actual reviewed parent and aligned subset, bounded additional attempted-write scope, precise authorized correcting range and verified closure are distinct from the larger investigation window and provisional bytes; the cached pause projection retains the recorded scope. No broader remediation authority or site-policy allowance. Updated maintained operator guidance and public Markdown check. The next action is a source-bound installed synthetic qualification/interrupt/review journey and eight-concurrent-run state control, then complete reviewed screen and hosted qualification. Release readiness remains open; no device or published release/main changes.

## 12 December 2026 AEDT — RC10 resumed hosted failure repair

Recovered remote dev `2442c5ee2e928ecab471bfdeae5c36d7b9bc9d9f`, tree `52a9456f39ffe4fb27230add53b5b85d3fa0e0f8`. Verify [48948691438](https://github.com/Julesc013/disktest/actions/runs/48948691438) failed in Python 3.9 terminal-control fixture ordering and Python 3.12 S58 semantic binding; seven other interpreter lanes and all 12 named userspaces passed, evidence assembly skipped. The [actual failure and focused correction receipt](0.9.0/rc10/receipts/w7-hosted-2442c5e-failure-review.md) records the downloaded artifact hash and both repairs, 63 focused methods passed and all 423 corrected marker bindings matched the exact predecessor captures. The full current screen rows, native-file/profile/system-lifecycle reruns and release readiness are still open. Next audit exact correction-range disclosure and new settings/history/installer screen contracts, then freeze/retest. No physical targets or production installation, prior release/tag or main changes.

## 12 December 2026 AEDT — RC10 integrated corrective checkpoint (not a release)

The independently read-back GitHub `dev` tip `20ac3f6f4dee5503d192fb7d6f2ce4c5140d9192` has the exact tree `78376584ec448524614227bd9c6c9242fb17e71b` (local integration `8166fb304eafd7f74b45ba3739daf6b42314fd98`). [Current implementation checkpoint](0.9.0/rc10/IMPLEMENTATION-STATUS-2026-12-12.md). 127 integrated focused methods passed in 20.3 seconds on Python 3.12.16. Canonical identity, typed diagnostics, owned baseline sources, current exact interval proof, bounded transient-read investigation and independent holes, private durable history/preferences, installation transaction front end, focused terminal/interrupt presentation and RC10 delivery routing are integrated. The full exact-tree test run is in progress; do not infer qualification. Local correction and recovery across other stages remain under implementation on separate backed-up work branches. Await green controls and merge them before running fresh exact-source qualification. The release readiness register remains unsealed; no RC10 tag, physical device work, stable promotion or operator acceptance.

## 12 December 2026 AEDT — RC10 implementation entry

Reviewed through `f2210f3574a416720df743e7ffc7269b1e252042`. Read [implementation and delivery](0.9.0/rc10/IMPLEMENTATION-AND-DELIVERY.md) and [remote checkpoints](0.9.0/rc10/CHECKPOINTS.md). Three offline experiments, the private stream cross-check and temporary source ZIP measurement inform the plan. Verify runs 48935314252 and 48936461359 were cancelled following newer pushes. Recheck the current SHA directly. No runtime, test suite, workflow, version or publication change in this planning series. No RC10 qualification claimed. Next fetch dev, check work refs, establish W2 intake fixtures and push the red mismatch and matched-identity evidence before changing the selector. Introduce durable job-state and safe paths before activating remedial writes. Keep the release register unsealed for RC10 until independently reviewed.

## 12 December 2026 AEDT — offline evidence checkpoint

The [field cross-check](0.9.0/rc10/receipts/2026-12-12-field-crosscheck.md) reconciles the private command streams and identifies the additional CDB and conflicting clock evidence. The [reproducible probes](0.9.0/rc10/receipts/2026-12-12-offline-probes.md) at `d0d1adc26eb9e39e5e621148d67807e6aa526911` demonstrate distinct sample, generation, pattern, version and settings problems under Python 3.12.16. These isolated results are planning evidence. No full workflow false PASS was shown. Next bind these to the implementation sequence, then write W2 independent workflow cases. All RC10 qualification gates remain open.

## 12 December 2026 AEDT — preserve work before continuing

At `9685b844b6db905cc7931c7587f5e9687c5151b9` the code, installer, tools, workflows and tests match RC9. The [remote checkpoint protocol](0.9.0/rc10/CHECKPOINTS.md) now applies to RC10. Record the first red witness on a recoverable remote branch before editing the affected runtime. Check for newer remote work at every restart. W2–W10 remain open. This is a documentation checkpoint. Next finish the source and release-route investigation, then reconstruct the missing work from independent evidence.

## 12 December 2026 AEDT — interrupted RC10 implementation recovery

The prior session reported RC10 runtime changes and 16 synthetic methods, but no implementation checkout, patch, object ID or test receipt was recoverable in the current accessible workspace or on inspected GitHub refs. At the pre-checkpoint `dev` head `ab915126feed8a29e200c34fb6a5c4c4705b674e`, runtime, tests, installer, tools and workflows match the published RC9 source; version remains `0.9.0-rc.9`. A fresh Python 3.12.16 focused baseline run passed 86/86 methods with no skips, failures or errors; its [transcript](0.9.0/rc10/receipts/recovery-20261212-focused-baseline.txt) is not RC10 qualification. [Recovery and next-thread handoff](0.9.0/rc10/INTERRUPTED-IMPLEMENTATION-HANDOFF-2026-12-12.md) separates the prior reported progress from verified source, records possible additional recovery routes, and maps remaining W2–W10 work. If no original bytes can be found, begin by reconstructing independent failing W2 cases; do not mark reported work complete. No runtime, physical device, RC10 tag, release or stable pointer changed in this recovery checkpoint.

## 11 December 2026 AEDT — expanded RC10 implementation-entry plan

Audited exact dev e07338ccb31aec4aa1a90f657ba040c69dc20bd0 (tree c65c1e9c33dd1b6cefa67e564bb88930a504eb02), all core modules and targeted existing tests, and reconciled the private nine-journal sample (8,181 events, 538 command terminals). [Master plan](0.9.0/rc10/POSTMORTEM-AND-PLAN.md) now covers R10-01–22, T10-01–42, [unattended recovery and verdicts](0.9.0/rc10/RECOVERY-AND-VERDICTS.md), [terminal focus/clarity and configurable paths](0.9.0/rc10/PRESENTATION-AND-PATHS.md), and [source audit plus executable baseline witnesses](0.9.0/rc10/SOURCE-AUDIT-AND-VALIDATION.md). Python 3.12.16 focused run: 86/86 pass, zero skipped/failure/error; initial snapshot missing-fixture failures corrected by retrieving verified blobs. Found current terminal-only media investigation, cause latch, sample proof and path/focus limitations. No runtime/test edits or physical operations; W1 design authored, proposed numeric engineering budgets not field-qualified and site-specific remap acceptance remains open. **Next: W2 sanitized independent failing end-to-end fixtures/oracles and safety controls before W3/W4/W5a–c/W6a–b implementation.** Full exact-source release matrix, disposable I/O fault lane, physical, installed and operator gates W7–W10 not performed. No RC10 publication, stable promotion or release-version change. Historical RC9 and earlier receipts preserved; do not publish workshop originals.

## 11 December 2026 — RC9 field rejection, RC10 corrective planning

Current baseline: dev ec7c3c7a49126e5eeb98851f57be6ee90781e475 before this documentation checkpoint; RC9 release 430bb4ce51f4541e8ce15bb9556d540103385b74. [Postmortem, requirements, work packages, tests, premortem and exit criteria](0.9.0/rc10/POSTMORTEM-AND-PLAN.md). Reconciled private input (8,181 events, 538 command lifecycles, 1,076 hash-verified streams); exact-source offline witnesses reproduce the observed selector, classifier, sense-state, baseline-proof and ENODATA failure mechanisms. No physical operations, runtime edits or RC10 implementation. RC9 field acceptance failed; stable and company deployment are not supported by the evidence. Next: W1 reconcile procedure/installation/acceptance requirements, then W2 write sanitized independent failing end-to-end fixtures, before W3/W4 corrective implementation. Follow dependency-ordered plan, preserve original data privately, no automatic release or promotion.

## 11 December 2026 — RC9 published and independently verified

The [RC9 prerelease](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.9) was published from `430bb4ce51f4541e8ce15bb9556d540103385b74` on 11 December 2026 13:20:22 AEDT. [Final candidate workflow](https://github.com/Julesc013/disktest/actions/runs/48694622458) and [retained public-delivery receipts](0.9.0/rc9/receipts/publication-430bb4c/README.md) establish G1–G9 and G10 independently for the exact public bytes. All seven assets were downloaded and checked, all 10 smoke/entry checks passed. Prior RC7 and RC8 publications, main and stable remain preserved. Keep the released tag/assets unchanged. Next is the authorized physical workshop retest and actual hardware/operator/stable evidence, not stable promotion or a claim of guaranteed completion.

## 11 December 2026 — RC9 reviewed software qualification complete

The [current exact development-source Verify run](https://github.com/Julesc013/disktest/actions/runs/48690729664) on `2f3d3e52a9d8fb54a933b8aa322404643dfa964b` completed all qualification jobs. The nine actual Python lanes each passed 2317 test methods with zero skips, failures or errors and 51 scenario invocations each; all twelve Linux userspace lanes passed their declared scope. Dedicated native disposable-file checks passed 67; actual isolated administrator lifecycle passed 93 checks, including RC8 upgrade, rollback and reinstall. The independently checked RC9 text catalog closed 82 screen contracts and 414 semantic frame bindings. The profile is bound to the immutable RC8 baseline and actual disposition is `passed`; original timing values and the separate local advisory budget exceedances are retained. [Original receipt and scope](0.9.0/rc9/receipts/qualification-2f3d3e5/README.md). The separate actual local controller/worker regression demonstrated cleared-reader continuation with one native launch and preserved data for both the exit and suspension cases, and hard refusal of a writable opener. Reviewed G1–G9 evidence is recorded. Next bind the committed inputs in the release register and start the final exact-source candidate publication workflow. Do not infer physical acceptance, public delivery or G11 from this development qualification. Preserve the historical RC7/RC8 releases and main.

## 11 December 2026 — RC9 qualification and screen-contract correction

The full local 8a6bdae runtime suite executed 2,317 methods, with 2,303 passes, no failures/errors and 14 unavailable-native-tool skips. All 51 synthetic CLI cases passed, all four formats built and verified, and each of the four text capture harnesses completed. Hosted Verify run 48681666179 completed all eight other Python jobs and 12 Linux userspace jobs successfully. Its 3.12 job passed the runtime suite and synthetic CLI before failing the old RC8 default-log semantic marker; the subsequent native/profile/system/assembly steps did not run. New RC9-specific screen mapping preserves all 82 screen contracts and 414 actual frame bindings, explicitly verifies default None and private Debug, and leaves the historical RC8 map unchanged. Independent local text verification now passes. Continue the exact-source hosted checks and seal only reviewed evidence.

## 11 December 2026 — RC9 overnight incident implementation

The completed eight field captures supersede the earlier partial logs. Four successful native zero-write exits were discarded by the current-consumer stop path before persistence. Changes committed at d79b8f3 implement bounded transient-reader settlement and confirmed live suspension, separate pure temporary host barrier recovery, data-stage advisory locking, primary selective SAS SSD diagnostics and selected native observations. Delivery follow-up at abeef26 retains the RC8 upgrade and public comparison. Focused native disposable-file and workshop-size synthetic checks pass. An integrated exact-source local suite is running on abeef26; the software seal and publication remain open. Next reconcile the complete suite and candidate-specific hosted receipts, review G1–G9 and publish through the existing candidate workflow. Private original logs are deliberately excluded from public source.

## 11 December 2026 — RC9 recovered field-forensics plan

Owner authorized implementation and publication of a new RC9 prerelease. Actual remote dev, main, RC7 and RC8 match the private forensic receipt. [RC9 plan](0.9.0/rc9/PLAN.md) establishes R9-01–R9-09, resets the current readiness register to open, and leaves all physical/stable acceptance separate. Next reproduce defects using sanitized fixtures, implement corrective routes and verify exact bytes before candidate publication. No RC9 software or publication gate is yet closed.

## 10 December 2026 — RC8 published and independently verified

Published [DiskTest 0.9.0 RC 8](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.8) on the exact sealed commit `840b189a5555903ac989dfbb03f5909ce1127898`. The [candidate workflow](https://github.com/Julesc013/disktest/actions/runs/48479073828) passed its final validation, publisher and public-download verification. All nine software readiness gates and G10 publication evidence are complete for this immutable candidate. The [actual receipts](0.9.0/rc8/receipts/publication-840b189/README.md) retain asset hashes, labels, independent checks and prior-publication comparison. RC7, previous releases, companion, main and latest stable are unchanged. Next obtain authorized physical workshop evidence, particularly full-device progress, navigation and installation on the actual bench. Do not change the RC8 release; develop any corrections on dev for a later candidate.

## 10 December 2026 — RC8 exact reviewed software input

The hosted Verify run [48476533727](https://github.com/Julesc013/disktest/actions/runs/48476533727) completed successfully at `d20f2712a876bf6b6b15f531c201bb60c059ec35`. The actual downloaded validation artifact matched GitHub's digest and passed independent receipt revalidation. All nine software readiness reviews are assembled for the exact runtime; the separate register-only seal and final candidate workflow are next. No physical or operator qualification is claimed; RC7 and stable remain frozen. See [review receipt](0.9.0/rc8/receipts/qualification-d20f271/hosted-summary.json).

## 10 December 2026 — RC 8 implementation in progress

Owner authorized implementation, test, documentation and prerelease. Baseline dev is f0e4de63c380ded71f1425f3905e61db5f229100. RC 7 and main remain frozen. Authored changes cover task-level surface presentation, deferred named recording and reversible setup, native inventory and OS-use explanations, managed transaction verification and lifecycle actions, tar.zst delivery and versioned profile/label verification. Workshop-size synthetic transfer replay passes (105 versus one extent, partial 368 GiB). Ordinary disposable managed install and doctor version smoke pass. Initial full suite is exploratory and has outstanding failures; native fio/ext tools absent locally. No release gate closed. Next finish regressions and actual CLI/PTY/package/lifecycle checks, update current guides, then qualify against exact hosted source.

## 10 December 2026 — RC8 review and integrated correction

The first exploratory suite executed 2,277 methods (12 failures, 3 errors, 14 local native-tool skips); because its source changed during the run the receipt is not qualifying evidence. Targeted retesting repaired the actual prompt, target-epoch, log-path and installer verification mismatches. Dev commit a399b59 (local development identity) added conservative numbered inventory and a same-target order/no-orphan regression. A subsequent terminal replay exposed missing Verbose command-start rows and two outdated startup expectations; the command projection now retains all actual starts in Verbose and the independent transcript validator distinguishes repeated successful surface extents from principal or failed attempts. Both affected actual startup journeys pass (41 prompts, 15 viewports). The additional lifecycle harness specifically rehearses the actual RC7 upgrade, rollback, doctor, cleanup and reinstall alongside RC4. Current public documentation is aligned. The complete fresh software and hosted lifecycle receipts remain required; no release or gate closure is inferred from these intermediate findings.

## 10 December 2026 — RC8 actual route and workshop-scale evidence

The full local text matrix at the reviewed intermediate runtime passed 275/275 scenario/level invocations and 130/130 startup journeys; all 137 real ordinary-user entry/install routes and all 19 native-control sessions passed. The ordinary disposable actual RC4/RC7-to-RC8 lifecycle completed verified upgrade, rollback, re-upgrade, doctor, cleanup, repeated removal and reinstall. Workshop-size synthetic PTY replay of one extent versus 105 extents (plus two persistence observations per complete extent) retained five newline characters for each completed stage; the skipped 24th extent retained the exact 368 GiB (21.95%) with SKIPPED rather than success. No native disk command was executed in this replay. Later targeted corrections retain the immediate recording-path parent, protect the first setup Escape, keep verified home and previously saved report receipts, and synchronize the capture/PTY fixtures to actual ready prompts. The revised exact-source GitHub validation run must pass before sealing. Historical failures remain distinct from passing current evidence.

## 10 December 2026 AEDT — RC 8 workshop plan takes precedence

**Current work is RC 8 on dev. RC 7 was published for evaluation and is frozen.** Do not retry its publication, change its release metadata, labels, tag or assets, or merge it into main. Earlier directions describing an active combined RC 7 preceded [publication](https://github.com/Julesc013/disktest/actions/runs/48452005504). Use the [current implementation and prerelease plan](0.9.0/rc8/PLAN.md) for the workshop defects, distribution names, operator defaults and release sequence. This is a planning checkpoint only. No RC 8 implementation, review closure, authorization or prerelease is recorded here.

The reviewed development input was `69e0cd457cf800e01bfdde0ceb84bf22e8bd612a`. The unchanged software baseline was `002ef53ffe07167a6334713125ac702bafb2b03f`. The [most recent inspected integrated run](https://github.com/Julesc013/disktest/actions/runs/48453113219) passed profiling and failed in the installed synthetic plan assertion on the administrator lifecycle path. Complete assembly did not run. On an ordinary-user disposable install the plan-only invocation succeeded and the literal phrase expected by the harness was absent. This does not qualify the administrator path. Keep the original failures and actual scopes.

Next, check the live dev head and the latest workflow results, reproduce the six sanitized field cases in the RC 8 plan and replace the brittle installed-plan check with content and no-execution assertions. Then implement the installer, selector, reversible review, recording and whole-task progress work. The new source download is tar.zst. All uploaded names and display labels are specified in the plan. Keep workshop originals private. Start the publication workflow only when the owner asks for the RC 8 prerelease and the reviewed inputs are ready.

## 10 December 2026 — combined RC7 source recovery and dual recording

The owner directed the unpublished RC7 and RC8 working changes to ship as a single RC7 candidate. Fresh remote inspection established RC6 as the latest tag and dev at `aaf6c5004382300d03e745e6bf6c8a66129f528f`. Recovered the exact earlier RC8 packaged source and overlay from preserved evidence; the 58 approved refined runtime member hashes matched the original manifest (runtime digest `3f7ec34cde895589886a3f6d8a9af01c7fd7787492530a95ed7d897ac48f0a13`), restored at `a575083`. Dual-log implementation at `74eafa3`: default Verbose operator file with named work order/disk identity, mandatory private Debug, append/display history, isolated simulations, independent guarded delivery. Preserve explicit older choices and review RC8 working-name settings into final RC7. No historical receipt certifies this changed runtime. The initial synthetic default and no-operator-file runs completed with the intended separate file roles; full exact-source tests, current text evidence, performance, hosted platform/native/package gates and publication remain open. Do not infer physical qualification.


10 December review: combined development commit `f832287ff01a536872a5ba24f0c5923b659bc823` passed 30/30 representative scenario/level transcript invocations, nine startup journeys/36 viewports, and the focused dual-journal PTY and guard tests. The complete offline suite executed 2,270 methods (2,246 passed, 9 failures, 1 error, 14 native-fio prerequisites unavailable). Corrected terminal JSONL receipt scope, lazy SCSI decoder import, producer-audit classification and independent recording/signal/settings fixtures. All 87 methods in the nine affected post-suite groups passed. The exact revised source requires fresh full software, hosted fio/platform, transcript, performance and package qualification; the readiness register remains open. The owner specifically confirmed publication via dev with the authenticated repository connection; main remains stable.

Hosted run [48431186574](https://github.com/Julesc013/disktest/actions/runs/48431186574) passed all 12 Linux userspaces and 2,268 of 2,270 methods on each of nine Python lanes; two fixtures hard-coded UID 1000 and failed protected journal ownership on the actual GitHub runner. Commit `f538046` uses the actual unprivileged account; both focused regressions pass. Publication preflight passed. The prior file-free performance comparison failed because RC7 retains raw evidence even with the operator file off; the same 10-pair wall/RSS limits passed on the corrected recorded-work comparison. See [performance scope and both original receipts](0.9.0/rc7/PERFORMANCE-SCOPE.md). Complete hosted qualification and final publication remain required.

Hosted run [48435027590](https://github.com/Julesc013/disktest/actions/runs/48435027590) advanced past the offline suite; its 3.11 CLI artifact recorded a simultaneous first-run failure at creation of `.local` (EEXIST). The guarded directory creation now tolerates a concurrent mkdir only after a no-follow reopen and verified private owner/mode. Deterministic accepted/private and rejected/public race witnesses and eight simultaneous first-run synthetic CLI sessions pass. The runtime changed; prior performance and transcript receipts are historical to their exact source, and fresh full qualification is required.

Current reviewed runtime at `d70f05a`: 51/51 standalone scenarios; 275/275 exact transcript invocations, 130 startup/412 viewports, 19 control/44 viewports, 137 routes, 82/82 registered screen contracts and 415 actual semantic frame bindings. Separate capture evidence now binds the actual rejection event rather than later journal closure and the current logging/health semantics. Complete producer classification and all 11 bounded stress cases pass. The latest exact local equivalent-recording performance run failed one restricted-OEM wall-time budget; all results remain retained pending an explicit performance disposition or passing hosted qualification. No publication gate is inferred.

## 9 December 2026 — RC8 semantic rendering and live native text checkpoint

RC8's four human/machine levels are implemented; focused projection, worker-control, target/source attribution and protected-journal tests have passed. The preceding source at `b290095` passed all 275 actual synthetic transcript combinations and 24 actual colour-enabled same-level console/file comparisons. The current source adds explicit cached SMART attribution, preserves the order of final dd diagnostics and counts, and reconciles the remaining older output-specific assertions. Repeat the complete suite and text captures against this source before qualification. The remote write was rejected pending explicit repository/branch authorization; the local commits preserve all work, and the unsealed readiness register prevents premature publication. No physical disk operation was performed.

## 9 December 2026 — RC8 transcript hierarchy authorized

Live dev intake: `aaf6c5004382300d03e745e6bf6c8a66129f528f`; RC6 is published and remote RC7 tag is absent. Adopt the [RC8 transcript contract](0.9.0/rc8/PLAN.md). Preserve RC7 runtime fixes, authority, coverage, custody and historical releases. Next: implement and test a single semantic projection with actual command/result evidence, regenerate text and color-preserving captures, then qualify and publish the exact RC8 prerelease.

## 9 December 2026 — RC7 implementation authorized

Owner-directed RC7 work is implemented in the current source. Focused cases exercised exact checkpoint continuity for both read engines and deterministic zero writes, recovery denial, barrier failure, repeated ambiguous errors and confirmed growth, aligned 512-byte multiples, fresh LBA attribution, STOP/locked and independent eight-process logs and disposable-file writes. The initial complete run exposed 11 legacy diagnostic fixtures using incomplete fabricated native argv and expecting the earlier no-read-after-media-delta behavior; the revised fixtures exercise real exact command scope, typed safety stops and new read-only diagnosis without qualification credit. Subsequent targeted runs passed. Run the exact clean source suite again; local native tooling gaps still require the hosted zero-skip matrix. Regenerate current captures, bind real validation receipts and seal gates only after actual verification. The old RC6 tag and receipts remain unchanged; no stable merge is authorized.

The owner clarified logical sector eligibility (multiples of 512), off-mode thermal behavior, bounded repeatable recovery and targeted fault diagnosis, PASS/FAIL/HOLD/STOP dispositions and an eight-target overnight field trial. See the [RC7 implementation and qualification plan](0.9.0/rc7/PLAN.md). Baseline dev is `4b9742904424408164881cd133a7ea8166aa7ca6`. The RC7 readiness register is open. Preserve RC6 and all historical receipts.


## 9 December 2026 — canonical transcript and native inventory checkpoint

Development only. The screen and file consume one logical event projection; None/Concise/Normal/Verbose/Debug are the same level registry, the terminal adapter owns styling/wrapping/live cursor rows, and the synchronized-file receipt is outside the permanent transcript. Actual sanitized SAS invocations gave byte-identical equal-level files and console streams in all four recording levels, and silent unattended None emitted no routine bytes. The 25-combination same-event regression, native width-profile and identity-filename fixtures pass. In the first runtime-only pass the 51 verbose CLI cases passed and the four representative disks across 40 real mode combinations passed; the subsequent final source must repeat them. The new text-only capture option produced actual 40/80-column startup transcripts and viewports without image generation. Default advisory inventory now uses native lsblk width profiles; auto no longer selects the companion. Default physical recording uses the verified operator home, identity-derived names and O_EXCL; synthetic default destinations stay isolated. A bounded prelude precedes naming, and fresh target changes close the prior named segment. Unprivileged discovery/plan preview is separated from the administrator execution admission boundary.

The inherited full-suite attempt on an intermediate UI snapshot was killed (137) before a JSON receipt. Focused historical presentation tests included deliberate old split-renderer, fixed-width and output wording expectations; these require reconciliation and genuine regression fixes. The release register remains open. Next: complete source-bound text tour across all scenarios/levels and interactive paths; repair tests against the new shared contract; run exact full suite, package and publication gates. No physical evidence has been added.

## 9 December 2026 — recovery answers the question, not a shared counter

Remove the unrelated invocation-wide 16-command allowance and artificial one/two-command route caps. Distinct contract-checked alternatives proceed within the original question deadline; same-argv cycles are refused, diagnostic repeats carry an explicit purpose and prior settled receipt, active state waits retain their real deadlines, and payload repeats still require the original extent and a fresh effect gate. Zero repeats no longer disables distinct alternatives; legacy zero preferences/saved settings migrate to Stop. One successful persisted diagnostic zero retest and comparison now end the write investigation without a second unnecessary mutation. Repeat counts remain operator choices rather than authorization. The new controller fixtures demonstrate a sixth distinct action, exact-repeat limits and legacy/current preference migration. Subsequent full-suite validation and text-only interface review remain open.

## 9 December 2026 — RC7 field regression recovered (software only)

Starting from the preserved candidate `8bb9ea9`, reproduce the workshop SAS same-hour short-test chronology using independently invented identity and power-on values. The uncorrected candidate stopped after baseline with exit 3, incorrectly reported possible host payload changes, and consumed its two-command investigation allowance. The corrected ordered-history predicate is shared by polling and independent stage completion credit. Seven focused regression methods and 36 existing SCSI sense methods passed; the synthetic CLI now reaches the approved next stage and completes with exit 0. An unchanged full ring, sparse/lost history and wrong-kind/failed records do not prove a successful new test. Bound interim SMART samples contribute to the peak; firmware-only stops no longer imply host payload transfer. No real drive was queried.

Next: replace arbitrary shared recovery count with distinct applicable evidence routes under time and repeat controls; unify screen/file projection, review text-only terminal journeys and exact release gates. RC8 remains a possible field-feedback candidate; stable is not being promoted.

## 9 December 2026 — field evaluation starts from the published RC6

[Candidate history, verified source simulations, repository findings and stable plan](0.9.0/FIELD-EVALUATION-REVIEW.md). RC6 remains the workshop runtime. Development verifier correction `417ec3e` recognizes the exact reviewed agent-instructions blob on main. The README and stable acceptance updates precede the field review at `6a396bf`. All 44 catalog simulations ran and 35 focused tests passed locally. Hosted CI and any future exact stable source require their own evidence. Next action is the first authorized physical run and review of the actual log against the proposed effects, observed coverage and final drive state.


## Recovery checkpoint — 9 December 2026 (AEDT): RC6 released and verified

RC6 publication is complete. [Release](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.6) ·
[Successful final workflow](https://github.com/Julesc013/disktest/actions/runs/48208916638) ·
[Original publication/G10 receipts](0.9.0/rc6/receipts/publication-5ae4c4f/README.md).
Published 13:05:25 AEDT, seven assets, ordinary prerelease, `immutable: false`.
Exact released source `5ae4c4f2290a333af066dacf7b028a1c1580580e`, tree
`11c54998756e119842b3620babc2deea04e359dc`; source fingerprint
`b75d588d48869563dc3c57978fd09edb1ca7f730ef81c6e112a6d23bb50b6a30`.
All final software gates and actual public-download verification passed.

The [current status](0.9.0/rc6/STATUS.md) and [integrated review](0.9.0/rc6/REVIEW-20261209.md)
record fixes, exact software/visual/guide/profile scopes and retained original
failures. Direct authored-source qualification was `91f190e`, run 48206606477;
the separate PR merge `6a1116d` had the identical tree and remains separately
identified. Do not relabel execution commits or repeat completed stages.

The product homepage update at `955bb68f524ebd97fb13820f4ebc00cbccdf9e7d`
changes only main's README after G10. Stable runtime/latest remain 0.8.5.
Its history is integrated into dev with the checkout's relative-link README
retained, avoiding a later homepage merge conflict. This development closeout
adds original publication receipts and current documentation without changing
released code, tests or tools. The readiness seal belongs to the published tag.

RC5 at `f97f8f31b9fe8701a4ca7dd659e0a1bc809f5961` and all its assets remain
preserved. No physical target was exercised. Next is named field evaluation,
applicable operator/company acceptance and the separate stable protocol.
Preserve prior releases and disabled GitHub release immutability. Inspect live
refs and state before any subsequent development; RC6 does not need republishing.

---

## Recovery checkpoint — 8 December 2026 (AEDT)

Integrated dev 7e0b6d4 passed both hosted Verify runs and publication
preflight; documentation commit b1a0aea reconciled the product-first README,
release usage table and current guides. Exact 2,893-file source tree and
downloaded full integrated receipt independently acquired/hashed.
[Current review](0.9.0/rc5/RC5-CLOSEOUT-20261208.md) ·
[Retained evidence](0.9.0/rc5/receipts/qualification-7e0b6d4/README.md).
86 work items, 172 inherited IDs, 33 supplemental families, 82 screens,
44 independent guide checks, native/admin variants and both pinned fio
source lanes reviewed. Runtime unchanged. Remaining exact-commit tasks:
register fingerprint/seal, full candidate verification, immutable branch
publication and G10. Inspect live refs/state first; preserve intervening work.
Do not repeat earlier development phases or claim stable G11 completion.

---

Updated 7 December 2026 (AEDT). This file is the live recovery entry point. Read the actual Git state before trusting a remembered chat.

## Resumed RC5 finish — 7 December 2026 (AEDT)

Follow the [continued finishing status](0.9.0/rc5/CONTINUATION-STATUS-20261207.md), actual retained receipts and staged screen map for the integrated workstream checkpoint. Runtime frozen pending exact full captures, final integrated software and actual native/administrator-scope receipts.

Recovered clean `dev` at `692e634`; its exact hosted Verify 47795124296 and publication preflight 47795124342 are now green. The actual downloaded and independently verified [hosted qualification](0.9.0/rc5/receipts/qualification-692e634/README.md) preserves all nine complete 2,128-method interpreter results (zero skips/failures/errors), 12 Linux userspaces, 61 native disposable-file checks, five paired performance cases, exact package verification, and 46 system-scope disposable lifecycle checks. These are historical to that commit. Physical, operator and readiness gates remain independent.

The next finishing pass found typed-input boundaries that could produce inconsistent decimal-conversion or malformed legacy preference errors; the corrected typed registry and full declared choice/parameter matrix passed 68 focused methods (`0ee1ee1`). Further independent work covers remaining screen families, delivery, provider/selector, execution/control, recording, and paired performance. Integrate the verified slices, regenerate captures and repeat exact qualification; do not publish while the gate register remains open.

## RC5 advisory route and selector controls — 7 December 2026 (AEDT)

Preserved and extended the recovered local inventory tests. Actual ordinary
fixture providers demonstrate byte/argument/closed-stdin handling, empty and
exit-failure fallback, timeout settlement and cancellation via SIGINT, TERM and
HUP. The sink-failure control keeps later routes blocked. Human summaries now
show actual provider/origin/per-route deadline, settled failure reasons, and
explicit none; advisory output still gives no target authority. The selector
records a fresh snapshot generation and source of each choice; stale/hidden or
unbounded numeric row input cannot select a target. The 119-method focused
inventory/selector/launcher/fixture/UI suite passed without skips; see
`docs/0.9.0/rc5/receipts/m2-inventory-selection-20261207.json`. Final delivered
route and actual screen-capture acceptance remain to be performed.

## RC5 observed capability owner — 7 December 2026 (AEDT)

The existing read-only availability/version/feature probes now belong to
`disktest_core/capabilities.py`, not the pure procedure planner. The same
material decisions and independent dispatch/effect validators remain; the
new typed capability event distinguishes missing, present, reported and
unverified tools, advertised or unknown engine states, and proposed backend
selection. It never declares an engine usable before actual operation evidence.
No additional native queries or physical operations are introduced. Tests and
consumers now use the true owner. The affected 284-method catalog passed 282,
with two local missing-native-fio skips; see the capability-owner receipt.
Final native/hosted, capture, runtime evidence and release acceptance remain open.

## RC5 recovery and canonical selection owners — 7 December 2026 (AEDT)

Recovered the generated capture commit `4862751` (parent `2cc806c`) onto
`dev` with an expected-head update. The exact source verifier passed 1,451
checks; startup artifacts contain 82 sessions, 197 images and 611 prompts,
plus six native control sessions. The preceding hosted Verify failed because
its checked-in gallery bound a different runtime; all 12 userspaces passed,
Python 3.12 native checks (61) and the paired performance gate passed, and
final evidence assembly was skipped. The new settings/runtime bytes below
require fresh captures at freeze. No release gate is sealed by this recovery.

The canonical procedure context now has four disjoint field owners (28
procedure choices, 13 target expectations, three observed capability fields,
21 reviewed scope/authority fields). The same 65-field immutable operation
view is retained; presentation and descriptive selection origins are
invocation-only. CLI, preference, launcher-derived, current editor and
restored selection origins use one data-only field registry. Same-value
explicit choices are visible; rejected/Back edits do not alter selections or
approval. Restoring current selections preserves the established output/log
scope and stricter requirements, removes stale classification review, and
never adopts authority. Exact Boolean types are checked at the canonical
boundary. Six generated regression methods cover all 24 typed fields and
Boolean controls, origin precedence, edit and recovery boundaries. The
198-method affected suite passed with no failures/skips after a harness
mistake (relative XDG_STATE_HOME) was corrected; that failed attempt remains
recorded. See `docs/0.9.0/rc5/receipts/m1-selection-origins-20261207.json`.
Continue capability ownership and M2–M5; regenerate and qualify exact final
source, do not reuse the now-historical gallery binding.

## Measured startup performance correction — 7 December 2026 (AEDT)

The frozen 8279dcc suite passed 2,087 methods (zero failures/errors, 14
native-fio prerequisites skipped), all 43 synthetic CLI scenarios and all
11 stream/observation stress cases. The hosted capture at c2511b6 passed
and locally verified 1,455 checks, 82 startup sessions/197 images/611
prompts, six native safe-control sessions/14 images. These artifacts
remain bound to 8279dcc's runtime.

The first enforced paired RC4 comparison **failed**: plan-only startup
median wall 0.200626 s -> 0.242406 s (+20.8%, +41.8 ms), exceeding the
unchanged 15%/25 ms bounds. Profile inspection identified cold authored
module loading as avoidable work; nonexecuting routes now defer loading
the workload executor and external-provider custody until their actual
entry boundaries. Missing executor source refuses before workload start.
67 focused methods passed; the next alternating 100-process/5-case
profile on the changed runtime passed all original budgets, with
plan-only 0.170164 s -> 0.163296 s. This is software overhead only.
Retain both runs; regenerate source-bound captures and rerun integrated
qualification on the changed runtime.

## Actor, stage, capture and managed lifecycle checkpoint — 7 December 2026 (AEDT)

The common status projection retains native progress and known individual
local, advisory, firmware and recording observations. A separate firmware
state cannot be confused with suspended userspace; the journal owner and
written/synchronized sequences remain visible. There is one terminal row and
event per reached stage, with conditional/dependency skips explicitly
unattempted. No fresh probes were added for the status view. Blocked-writer
and complete capture coverage still need acceptance.

Four actual synthetic PTY review/editor journeys passed (13 images, 56
prompts); an initial nested JSON default and inherited work-order label
were corrected before regeneration. The semantic verifier checks actual
prompt offsets, viewport/transcript markers and source binding. The 82-ID
screen map has 36 representative states, 57 frame bindings and five closed
contracts. It explicitly reports all remaining states; publication requires
zero open screen contracts, not an inflated image count.

Selected launcher schema now follows selected source. The actual immutable
RC4 -> working RC5 ordinary-user lifecycle passed on a disposable prefix:
install, upgrade, repeat, status, template, rollback, selected downgrade,
re-upgrade and removal with unrelated file retention. The hosted
administrator-owned prefix exercise has been added, not yet run here.
The prior 8a8d739 full suite passed 2,081 methods with 14 native-fio skips,
zero failures/errors. The current final-source suite/capture/matrix must run.

## Exact reviewed part classification — 7 December 2026 (AEDT)

Trusted policy now optionally carries exact independently referenced site
part equivalence records. A match only offers a classification review for an
audited, recorded part/order on the current target epoch. The preview shows
unchanged measured indicators and the actual resulting proposal. Default-No
and exact serial/reference decide classification only; previous work-order
and Start approval are invalidated. Actual site limits and all hard guards
hold independently. No real part mappings, stored authority or generic force
switch are provided. Six focused lifecycle/schema tests (included in a
135-method broader passing run) exercised synthetic matching, decline,
changed identity/part/policy/session, protected targets and removal of review.

The previous frozen 35b2ecc source passed 2,075 methods with zero failures
or errors and 14 native-fio prerequisite skips. Its source-bound suite receipt
is retained; new classification/actor/UI changes require their own freeze.

## Structured SCSI capacity diagnostics — 7 December 2026 (AEDT)

The optional diagnostic now uses READ CAPACITY(16) in read-only mode and
parses supported sg_readcap C-locale human reports. Capture retains raw
bytes; exact count/length/LBA, physical exponent and PI fields are separate
from Linux geometry. Contradictions hold active work; unavailable text
parsing is an explicit optional gap. No new surface reader, formatting or
PI verification is introduced; zero Linux capacity remains a hold.

The 8610a5d frozen suite ran 2,070 methods with eight errors (all injected
invalid Config cases where isinstance referenced a mocked constructor) and
14 native-fio skips. Validation now checks the actual dataclass and narrow
view rather than the Config constructor name. The 94-method affected
capacity/temperature/plan/diagnostic suite passed, as did all 43 CLI
scenarios. Preserve the failing full receipt and rerun on final bytes.

## Narrow procedure context and portable preferences — 7 December 2026 (AEDT)

Config's operation snapshot no longer inherits the entire 88-field mutable
invocation: ProcedureContext owns 63 required material/capability/approval
fields; the 25 invocation-only presentation, inventory, log/report and
preference fields stay outside. Independent effect and approval validators
remain intact. Config template emits valid schema-2 JSON with no target,
old approval or inherited provider hint; unset logging remains version-derived.
Config reports include kind, units, materiality, origin and default strategy.

The frozen 93149e7 suite ran 2,067 methods: two failures, two errors and 14
native-fio prerequisite skips. The four nonpasses came from obsolete menu
indices/field-count expectations after preservation and strict-engine additions.
All 175 affected methods passed after the corrections, including new narrowed
view and actual template/validate CLI regressions. Retain the original failing
receipt; rerun exact-final-source validation, not a retroactive PASS.

## Common advisory inventory — 7 December 2026 (AEDT)

The common engine now owns Auto Adaptive LSBLK → stock lsblk → bounded kernel
metadata, explicit modes including custom/none, literal JSON argv and the
Startup inventory editor. The installed launcher passes a configured ordinary
provider hint; the explicit legacy shell route shares the same pidfd/subreaper
owner. External code is never launched with engine root authority; direct root
without an ordinary account falls back. Raw stdout/stderr are captured in
canonical events (bounded 256 KiB, explicit incompleteness), and unresolved
custody blocks the next route/target work. 141 focused methods passed, then the
20-method inventory/config catalog passed after final provider-origin
refinement; see `docs/0.9.0/rc5/receipts/m2-inventory-20261207.json`.
Remaining source-bound capture/delivery, cancellation/evidence and selector
acceptance must be completed; no physical claims.

## Generic preservation and read-engine selection — 7 December 2026 (AEDT)

A single reviewed Preserve data action and `--preserve-data` now close the
voluntary generic nonmutating-scope implementation. It retains the prior
ordinary requirements, separately leaves specialist transfer obligations intact,
and invalidates approval on changing the selection. Preferred vs strict full-read
engine choice now shares one plan/command resolver; strict may not substitute a
runtime engine or select an unobserved named engine. The exact legacy stderr-only
initialization signature is narrowed; the synthetic async failure now supplies
structured zero-I/O evidence. The selection-only recovery extension accepts only
the new restrictive choices from known RC5/stable producers; old default records
still read unchanged. No prior authority or coverage is imported.

205 focused regression methods (204 passed, one native-fio prerequisite skip)
and all 43 CLI scenarios passed after correcting two earlier synthetic closure
failures. See `docs/0.9.0/rc5/receipts/m1-preservation-backend-20261207.json`.
Reclassification, canonical metadata/ownership, provider custody, all-actor
status and final captured/hosted acceptance remain open.

## Recovery execution — 7 December 2026 (AEDT)

Recovered verified capture branch 44178ac onto dev at f72473d, without runtime changes. Actual paused and continuing-worker frames were inspected; the source verifier passed 1,332 checks. The PTY fixture now publishes a complete counter file atomically and publishes its initial sample before readiness; the first eight repetitions exposed an additional fixture timing race (23 passed, one failed): the test answered before the new prompt reset. The tests and capture harness now wait for the new prompt after its refresh announcement. Ten repetitions then passed all 30 methods; the 81-method control catalog passed 79 with two native-fio prerequisite skips. This addresses the observed empty-counter race without changing runtime semantics. The fixture is a control-gallery generator input: the recovered capture remains evidence of the earlier exact tree, and both galleries must be regenerated at final freeze. Continue M1–M5 and exact-source validation. Read actual Git state before proceeding.

## Planning recovery freeze — 7 December 2026 (AEDT)

Read the [recovery design overlay](0.9.0/rc5/RECOVERY-DESIGN-20261207.md) and its [intake receipt](0.9.0/rc5/receipts/recovery-design-20261207.json). No runtime, test, gate seal or publication change in this planning commit. The inspected parent was `55be28f`; both hosted Verify runs failed, with a diagnosed PTY fixture counter read race (3.13) and runtime-source receipt binding failure. All twelve userspaces passed; release evidence assembly was skipped. The replacement capture branch successfully produced `44178ac` but is not integrated. Review its images, manifest hashes and diff before bringing it forward; do not weaken verifier. Reproduce and repair the fixture race, then resume the ordered M1–M5 design, not another speculative rewrite. The [supplemental fixture design](0.9.0/rc5/RECOVERY-FIXTURE-DESIGN.csv) is proposed coverage, not executed evidence. RC4 and stable 0.8.5 remain immutable.

## Truthful continuation details and settled discard order — 7 December 2026

The [narrow presentation follow-up](0.9.0/rc5/receipts/runner-control-presentation-20261207.json)
is implemented and independently reviewed. Only a previously observed suspension
gets resume wording; continuing work retains its attempt, and an exited leader
still awaits owned-activity/output settlement. The human panel shows the existing
attempt ID and known log path. None/buffered states remain explicit. No signals,
guards, new probes, custody, pause accounting or dispatch behavior changed.
The focused run passed 113 of 115 methods with two missing-native-fio skips;
independent eight status and ten selected existing controls passed without skips.
Freeze these source/tests/tools, regenerate both galleries and run the integrated
matrix. The preceding `120d3a1` captures remain source-specific evidence.

The [deallocation decision](0.9.0/rc5/receipts/discard-order-decision-20261207.json)
now deliberately retains explicitly selected final SSD discard, off by default,
after required samples/read/applicable cleanup and before final observations and
assessment. This preserves the tested logical state and requested ending-state
semantics. The earlier preparation-stage proposal is not implemented. Independent
review confirmed this is permitted by the adopted conditional scope; six relevant
existing controls passed in the retained `4a884f3` suite. No operation changed,
and editor/physical/other conditional acceptance remains open.

## Integrated regression pass and inspected capture source — 7 December 2026

The validation correction is on dev at `4a884f3`. The
[retained local software checkpoint](0.9.0/rc5/receipts/software-checkpoint-4a884f3.json)
records 2,049 executed methods: 2,035 passed, fourteen native-fio prerequisite
skips, no failures/errors and unchanged inputs; 43 CLI scenarios and eleven
stream/observation stress cases passed. The physical checklist map covers
19 cases/190 checks through 65 executed software methods; zero physical checks
were performed. These are original receipts, not final hosted qualification.

Hosted capture run `47719205594` succeeded. Artifact-only commit `120d3a1`,
parent `4a884f3`, was independently checked and fast-forwarded to dev. The
canonical gallery has 78 sessions/184 images/555 prompts; the separate native
control gallery has six sessions/fourteen images and current runtime binding.
Independent source verification passed 1,336 checks. Eighteen selected PNGs were
visually inspected. Their corresponding boundary-worker transcript exposed the
unconditional resume sentence despite zero observed pause time; correct that
presentation and show the existing attempt ID/log destination, then regenerate
and qualify the changed runtime. Keep this earlier gallery's source identity.

The [screen implementation/evidence map](0.9.0/rc5/SCREEN-COVERAGE-STATUS.md)
now accounts for every S01–S82 state, all 22 settings and 14 operations. It gives
finite missing variants and owners; it does not close those acceptance rows.
The planning checker includes that map and the current gallery guide. Broad
M1–M5 and publication gates remain open; no stable or candidate publication
occurred. Read live Git state before continuing this checkpoint.

## Actual versioned package rehearsal and integrated follow-up — 7 December 2026

At frozen source `40cd378`, actual isolated RC5/0.9.0/1.0.0 packages passed
[710 audit checks](0.9.0/rc5/receipts/stable-rehearsal-20261207.json): twelve
byte-reproducible distribution artifacts, real packaged entrypoints and recovery
producers/readers, explicit/default logging, offline wheel/sdist lifecycle and
ordinary-user managed upgrade/rollback/downgrade/uninstall. The intentional
later-shell-edit conflict remains rollback-pending and preserves that edit.
Independent review rehashed all twelve artifacts and 512 command streams.
The [retained bundle](https://github.com/Julesc013/disktest/blob/7404865745692b8fdfa843cf026d56844852dd09/docs/0.9.0/rc5/receipts/stable-rehearsal-20261207.zip) preserves
all three attempts: two harness-fixture failures remain failed. No runtime
source was changed, no real device was accessed and no release was published.
This does not establish system installation, every shell, final gallery or full
stable-source qualification. The published VERSION remains `0.9.0-rc.5`.

The local integrated suite executed 2,047 methods: 2,031 passed, two stale
assertions failed and fourteen native-fio prerequisites were unavailable.
Hosted Python 3.12 confirmed the same two failures without skips; all twelve
userspace lanes passed their separate scopes. Original failed receipts remain
retained. The [assertion correction](0.9.0/rc5/receipts/integration-selftest-expectations-20261207.json)
records 41 passing affected methods and 32 independent methods. Explicit request
origin is now checked as material, absent optional tests still permit PASS and
explicit unavailable tests require HOLD without preventing useful permitted work.
No runtime contract was weakened. Repeat the complete integrated catalog after
this test-only correction. The first hosted current-gallery attempt failed because its generic eight-second
result wait ended while dd was still progressing within the thirty-second Runner
deadline. The [capture-only correction](0.9.0/rc5/receipts/capture-timeout-20261207.json)
retains that failed excerpt and permits forty seconds after the final decision,
without changing product deadlines or outcome checks. Seven capture and twenty
verifier methods pass in both implementation and independent review. The
replacement complete run and actual visual inspection remain required.

## Supplemental control-gallery gate and capture freeze — 7 December 2026

The full-catalog expectation correction is committed at `54adcd3`. A separate
standard-library-only gallery verifier now checks the six declared native-control
sessions and fourteen frames: exact runtime/generator binding, bounded safe
artifacts, raw/printable results, ordered debug events, native byte streams,
same-worker custody, observed suspension/continuation, final file outcomes and
frame-specific semantic witnesses in both viewport and exact raw prefix.
Rehashed blank/wrong-state frames and contradictory progress/status reject.

[Focused gate evidence](0.9.0/rc5/receipts/control-gallery-gate-20261207.json)
records 28 implementation methods and 25 parent-review methods, all passing.
The existing capture workflow now generates and verifies both galleries on its
dedicated capture branch. Current RC5 requires its new complete source-bound
control gallery; future versions may preserve it as explicitly historical.
Pixel rendering is not independently re-executed by the verifier, and the full
82-state mapping remains open. Freeze runtime/tests/tools, generate the current
captures, inspect them, fast-forward their reviewed commit to dev and run final
integrated source/CLI/package checks. Stable rehearsal remains nonpublishing.

## Integrated-catalog expectation correction — 7 December 2026

The explicit-request correction is committed at `a3b40ca`. Hosted Verify on
`c8c48ea` executed 2,018 methods: 2,013 passed and five methods failed through
seven assertion/subtest entries; no errors or skips. The original downloaded
3.12 [artifact](https://github.com/Julesc013/disktest/blob/7404865745692b8fdfa843cf026d56844852dd09/docs/0.9.0/rc5/receipts/integration-c8c48ea-failed.zip) is preserved
with its GitHub-reported SHA256. The 3.14 log showed the same failures. They
asserted superseded blanket EMC/Sun inventory-only treatment and the earlier
heartbeat phrase, rather than the corrected preservation/read/status contract.

The [correction receipt](0.9.0/rc5/receipts/integration-expectations-20261207.json)
records 161 passing affected methods and an independent 161-method review.
New assertions retain baseline/read/post caps, no mutations, prohibited-geometry
and explicit inventory holds, unmet selected obligations and typed running
observations before terminal results. No runtime gate was changed. The old
failed report stays failed; the next complete source run is still required.

## Explicit self-test request increment — 7 December 2026

Documentation reconciliation is committed at `e82a92f`. The self-test selection
now carries a narrow current origin: default, invocation, editor or restored.
Explicit requested results remain required when unsupported, prohibited or
individually disabled. Same-value editor selection creates a request and revokes
stale approval; Back preserves the original state. Recovery discloses adoption
as a new current request because the earlier origin is unavailable. The frozen
saved-record schema and preference allowlist are unchanged, and no old authority
or evidence is imported. Global none removes only the global request.

[Focused evidence](0.9.0/rc5/receipts/selftest-request-20261207.json) records
323 passing affected methods, 43 CLI scenarios and an independent 96-method plus
15-control review. Broad M1 ownership remains open. The subsequent full-catalog
expectation correction retains its original failed hosted artifact; after that
and the separate gallery verifier land, the runtime can be captured and tested
as one integrated source. No physical or release acceptance is implied.

## Current documentation reconciliation — 7 December 2026

The preceding stable-settings/trigger increment is committed at `c8c48ea`.
Current README, workshop/support/settings/recovery/diagnostic guides, changelog,
release draft, TODO, completion registers and adaptive decisions now describe
implemented specialist local reads, observed control status, native-count
validation and prepared stable mappings. Historical receipts remain bound to
original source. [Planning validation](0.9.0/rc5/receipts/completion-plan-followup-20261207.json)
checks all 86 remaining-action rows, 82 screen rows, 172 inherited mappings and
current local links; it makes no implementation or release acceptance claim.

The explicit self-test provenance follow-up is under independent review, and the
separate control-gallery verifier is being implemented. Once those files freeze,
regenerate both galleries and run integrated source/CLI/package qualification.
The native status panel is not the full all-actor panel; raw READ CAPACITY(16),
reviewed reclassification and the other registered M1–M5 obligations remain open.
The publication-readiness register stays unsealed. No candidate tag, stable
merge, physical test or intended-system acceptance occurred.

## Stable settings and publication-trigger correction — 7 December 2026

Observed native progress and control status are committed at `fa8f277`. Stable
`0.9.0` and `1.0.0` now have explicit producer/reader compatibility entries using
the frozen settings schema. RC5 still rejects those future producers; unknown
versions and unsupported downgrades remain rejected. Restored choices confer no
old approval, authority, backend or coverage credit. The main-only publication
workflow now watches `disktest_core/version.py`, the actual version owner, and
still depends on reusable validation of the exact selected commit.

[Focused evidence](0.9.0/rc5/receipts/stable-settings-workflow-20261207.json)
records 61 implementation methods and independent recovery/logging/workflow
checks, including fifty established-sink combinations. These tests patch the
current implementation version; they do not qualify actual stable packages or
historical binaries. Authored VERSION remains RC5. Stable package rehearsal,
physical/operator acceptance and publication remain explicit future gates.

## Runner status and control-capture increment — 7 December 2026

Specialist local reads are committed at `c44cbe3`. Heartbeats now retain the
latest provisional native byte count, actual worker state and distinct freshness,
active-no-progress and deadline facts. Ctrl+C displays the already observed
worker/task census and evidence-writer state. Repeated Ctrl+C applies the same
fresh observation before rendering; only an observed suspended worker is called
paused. Buffered evidence explicitly says no file is open, and completed work
without byte counts no longer says still active.

[Focused evidence](0.9.0/rc5/receipts/runner-status-20261207.json) records 118
methods with two explicit native-fio prerequisite skips, independent review and
six actual disposable-fixture PTY sessions producing fourteen images. These
exercise 8 MiB regular files and a continuing Python worker, never a disk device.
A separate source-bound control gallery must be regenerated after runtime freeze.
The broader simultaneous-actor panel during blocked local I/O and journal RPC
waits remains open; firmware quiescence and final coverage are not inferred.

## Specialist local-read increment — 7 December 2026

The capacity consistency correction is committed at `527661d`. Built-in EMC,
Sun and 3PAR preservation now caps local operations to baseline, full logical
read and post-checks. Ordinary identity, activity, geometry and other hard gates
still apply. Firmware-test starts, writes, discard and detach remain blocked.
Only separately sourced intended-system acceptance notices can be deferred:
exact local completion reports `TRANSFER — LOCAL CHECKS COMPLETED`, exit 4;
other missing obligations or faults retain their stronger disposition.

[Focused evidence](0.9.0/rc5/receipts/specialist-local-read-20261207.json)
records 334 passing implementation methods and 43 CLI cases, plus independent
168-method and 18-control reviews. The cap and intended-system obligations are
material approval inputs. Explicit short-test selection still needs origin
handling because its value equals the release default; explicit enabled steps
and site requirements already remain obligations. That bounded follow-up is
under investigation. No reclassification override or physical test is implied.

## Native-capacity consistency increment — 7 December 2026

The adaptive procedure plan is committed at `d71151a`. A closed-fake regression
then reproduced contradictory SMART block counts being ignored by initial
geometry reconciliation and fresh binding. The following increment validates
present native counts against exact positive logical data length and byte
capacity from the same observation, with the existing signed-64-bit bound.
Absent optional counts remain allowed; PI bytes are not added to data capacity.
The same check now applies to original/current ATA and SCSI recovery observations.

[Focused evidence](0.9.0/rc5/receipts/native-capacity-consistency-20261207.json)
records 132 passing methods, including twelve new methods, and an independent
103-method overlapping status/capacity review. Malformed/inconsistent counts
cannot authorize work, while valid ordinary and PI-separated observations remain
eligible. No device was accessed; no sg_readcap parser or new geometry backend
was added. Final integrated qualification is still pending the remaining runtime
and capture increments. The preceding plan entry remains a source-specific log.

## Current adaptive-procedure decisions — 7 December 2026

The [consolidated decisions](0.9.0/rc5/ADAPTIVE-PROCEDURE-DECISIONS.md) now
define generic versus specialist handling, useful permitted reads, PI/geometry
investigation, scoped reclassification, the complete procedure, bounded recovery,
display/logging, Ctrl+C status and RC5/stable/1.0 boundaries. The TODO and
completion/FIO registers retain their actual partial and external-open status.
HP/HPE restoration at `d500212` and validation repair at `a57718b` are already
committed. Do not restart them from historical entries below.

The next runtime increments are the explicit specialist baseline/read/post cap
with no false intended-system PASS, retained-progress/same-observation control
status, and a reproduced SMART block-count consistency defect. Independent
review and focused tests are in progress; inspect status and later entries for
their actual landed state. Once runtime stops changing, regenerate canonical
and control captures, run the complete exact-source suite/CLI/package gates and
read the actual hosted results. No readiness gate is sealed and no RC5/main
publication is implied by this plan or its focused predecessors.

## HP/HPE restoration increment — 7 December 2026

The CI repair is committed at `a57718b7f877b13b50faa729422ec851edb47109`.
The following policy increment removes the erroneous HP/HPE full-zero planner
and execution veto while preserving the default full read and all ordinary
independent gates. Observed 3PAR/3PARdata tokens and recorded 3PAR systems now
retain specialist preservation, including mixed HP/HPE branding; unrelated
substring controls remain generic. This slice still uses the existing specialist
information-only route. A separately reviewed useful-read cap is the next slice.

The final focused catalog ran **234 methods**, zero failures/errors/skips, in
12.635 seconds on Python 3.12.16. Three actual synthetic PTY sessions produced
five images and fourteen prompt frames: ordinary HPE and required-HPE full write
exited 0; 3PAR correctly exited 4 for the current specialist route. The full-write
regression checks exact persisted synthetic bytes and independent comparison,
including a final 512-byte tail. These are software observations, not drive tests.
The canonical gallery and full suite must be regenerated after the pending
runner status and specialist-read increments stop changing runtime bytes.

## Current implementation follow-up — 7 December 2026

The owner has reiterated that ordinary HP/HPE disks are generic: full read is
the efficient default, while selected/required HDD full zero is permitted by
the ordinary independent gates. Explicit 3PAR identity is specialist evidence.
The next policy/progress increments are being implemented and must retain
fresh target authority, exact coverage and truthful worker custody.

Hosted Verify [47662870474](https://github.com/Julesc013/disktest/actions/runs/47662870474)
on `76f34f6ab391e6c97e4d8344f871325b85eac233` **failed**. Python 3.8–3.13
completed the 1,963-method suite but extracted-package verification found
missing `TODO.md` links. Python 3.14–3.16 reached a deep-JSON regression: their
decoders accept the fixture's nesting rather than raising the older interpreter's
recursion error. Twelve userspace lanes and publication preflight passed their
separate scopes; release assembly was skipped. This is not candidate qualification.

The CI correction adds the public TODO to the source archive and sets an explicit
64-container JSON nesting limit with quote/escape-aware counting, retaining
strict decoding and the 1 MiB byte bound. Forty focused readiness/packaging
methods pass on Python 3.12.16; an independent review repeated them and checked
malformed, quoted and depth-boundary inputs. Actual newest-interpreter and whole
extracted-package qualification remains pending the subsequent exact-source CI.
The release-readiness register remains open; no release or stable merge occurred.

## Historical planning closeout checkpoint — 7 December 2026

**HP/HPE correction:** the owner had already clarified the workshop contract
on 4 December; the older no-write interpretation was superseded before 0.8.5.
The current RC5 brand-only full-zero hold is an implementation regression,
not an external permission blocker. The
[policy reconciliation](0.9.0/rc5/POLICY-RECONCILIATION.md) records the public
sources, remaining code/test work and physical boundaries. Historical entries
below retain their original mistaken assessment; this correction supersedes it.

Read the [finite completion plan](0.9.0/rc5/COMPLETION-PLAN.md),
[TODO](../TODO.md), [86-row remaining-action register](0.9.0/rc5/completion-register.csv),
[test plan](0.9.0/rc5/TEST-PLAN.md) and [stable acceptance](0.9.0/STABLE-ACCEPTANCE.md).
F01–F04/F19, target layout/pagination, default logging/config, bounded stock/kernel
inventory and the first retained-observation improvement are implemented. They
must not be restarted from the old intake instructions below.

Exact preceding software baseline: dev `8f0cf6da9f4a52ce1d08f90a270a924baef3242e`,
runtime tree `739987880816e8fd652a59c488f542714b17f1c5710313b0a57ba95f816e8410`.
The [retained evidence](0.9.0/rc5/receipts/qualification-8f0cf6d/INDEX.json) includes
its full hosted attachment: 1,924 methods on each of eight stable Python lanes
plus preview, zero failures/errors/skips, 43 CLI scenarios per lane, 61 native
regular-file checks and twelve userspaces. These are valid observations of
that source, not closure of every charter requirement or physical acceptance.

Installer status was independently reviewed, corrected and committed at
`5bf5fdda3199b03e6c2b30906b8da6126f6810e5`; 41 installer and six delivery methods
pass. The completion plan and retained evidence were committed at
`f573349556a5f5e7f29b50cf2dfb1ac6b6127993`. The following guard increment adds
an all-open input-bound publication decision: 85 focused readiness and existing
publication methods pass, including the independently reviewed historical-version,
file-opening race, growing-JSON and deep-JSON corrections. Its
[focused receipt](0.9.0/rc5/receipts/release-readiness-20261207.json) identifies
the tested bytes. It does not add stable recovery readers or finish the remaining
runtime contracts. Inspect actual HEAD/status and that commit's full CI receipts;
a checkpoint cannot contain its own eventual SHA or future whole-source results.

The guard increment is now `2b5c679b853fe92f36bc4aefe761465017041ac5`.
Its [retained local suite](0.9.0/rc5/receipts/closeout-suite-2b5c679-summary.json)
ran 1,963 methods in 146.896 seconds with zero failures/errors and eight declared
libaio prerequisite skips; all inputs stayed unchanged. The following policy
reconciliation changes documentation and the blank physical template, so this
receipt is not relabelled as final-source qualification. Inspect the eventual
policy-correction commit's hosted CI separately.

**Still open:** M1 canonical selections/capabilities/migrations; M2 common
Adaptive/custom custody; M3 execution/event/backend closure; M4 registered
screen and inherited requirement coverage; M5 remaining delivery/system/guest
acceptance; final exact-source M6 qualification; M7 immutable RC5 publication.
Stable also needs M8 actual physical/operator/company evidence, stable/1.0
reader and dry-build readiness, and correction of the stable version-owner
workflow trigger. The current Config/effective copy and execution decomposition
remain explicit engineering work, not known false-positive test failures.

**Next implementation:** start M1 with the HP/HPE contract regression, narrow
settings/capability ownership and explicit migration regressions; provision M5
isolated guests in parallel. Full-read defaults and actual restrictive policies
remain binding; restoring an eligible selected HDD zero must pass ordinary
target/effect/approval/custody checks. No RC5 tag/release branch or main merge is authorized by a
software CI pass alone. All physical template checks remain not_run.

## Historical implementation entry — 6 December 2026

See [RC5 implementation checkpoint](0.9.0/rc5/IMPLEMENTATION-STATUS.md) for each
new commit's exact baseline, findings, tested outcomes and next action. This
checkpoint supersedes the planning-only state; published RC4 evidence remains historical.

## Historical checkpoint — synthetic fixture and replay follow-up, 6 December 2026

Starting dev was `99d202ca47d7d163e482a17b60789e41398acf86`. [FIXTURE-MATRIX.md](0.9.0/rc5/FIXTURE-MATRIX.md) records 57 newly generated closed-fake discovery cases, 14 enforced fio controls and one intentionally open F19 acceptance fixture; 11 further acceptance items extend the existing plan. The 43 existing CLI scenarios passed in this session. The old standalone historical replay had a removed `dc` import; it now runs without PYTHONPATH configuration, checks 22 conditional projections, five captured-response replays and three conditional text assessments, and records complete runtime-source binding. No physical disks, package installs or runtime application source were touched.

[Source-bound fixture validation](0.9.0/rc5/receipts/fixture-checkpoint.json) records 1,878 offline methods run with no failures or errors and 13 fio-dependent skips on Python 3.12.16, with complete compressed suite/CLI/replay receipts. These results apply to their recorded bytes and host, not to a future RC5 candidate or hardware.

The existing operator review gives a generic erase warning. A fake unmounted partition without a known signature can still be eligible after the ordinary gates; a target-specific detected-partition warning remains an RC5 acceptance item, not an established feature. Keep the active/system/unknown hard holds. F19 remains open; its standalone acceptance audit intentionally exits nonzero. HP/HPE policy scope remains unresolved. The 0.9 software release and historical physical/operator G5 gates remain open.

The latest observed pre-checkpoint CI [run 47622802218](https://github.com/Julesc013/disktest/actions/runs/47622802218) failed at the stale source-bound gallery check after seven Linux userspace jobs passed. This checkpoint changes test/tool scope, so the earlier planning-only validation receipt is historical; do not rewrite it as a pass for this tree. Inspect the actual new head and Actions run when recovering. Next: start F01–F04 under WP01, then F19 and the remaining ledger, preserving the new controls and source-bound receipts.

## Historical checkpoint — fio/backend investigation amendment, 6 December 2026

The [fio and capability strategy](0.9.0/rc5/FIO-AND-CAPABILITY-STRATEGY.md), [24 backend acceptance items](0.9.0/rc5/fio-capabilities.csv), and [artifact/test context](0.9.0/rc5/receipts/fio-assets-and-test-context.json) are part of the active RC5 design. This amendment adds no production runtime change or RC5 release.

[Verify run 47612053885](https://github.com/Julesc013/disktest/actions/runs/47612053885) completed for planning commit `be47a64`: the three full suite/CLI stages and seven Linux userspaces passed, while each source/package verification failed and assembly was skipped. The 3.12 log confirms the known stale-gallery runtime-binding assertion. No passing release gate is implied.

Actual published RC4 and intake dev both reproduce F19: an explicitly selected io_uring initialization rejection yields a diagnostic prefix followed by zero-I/O JSON, which the fallback classifier does not admit. A separate same-byte re-framing control and psync regular-file read pass; automatic DiskTest fallback was not exercised or claimed. Both exact sources passed 11 scoped ordinary-file probe controls with a verified upstream fio snapshot. Local full native harness stopped before workload because `mke2fs` is missing; the snapshot was built without libaio, so four native async tests skipped. Earlier published RC4 actual libaio evidence is distinct. All five attached Debian packages and the Windows installer matched their official expected digests; no system package was installed.

**Unresolved safety-policy discrepancy:** earlier project context says HP disks “no dd write”; RC4 allows a deliberately selected/admitted HDD full-zero dd stage. Confirm authoritative scope and take the stricter interpretation pending clarification. This does not establish permission for other writes.

**Next:** retain F01–F04 as the first coding slice, then F19 with complete strict negative safety controls, then the rest of the documented per-operation capability design. The earlier planning receipt records its own prior checkpoint; use [extended validation](0.9.0/rc5/receipts/FIO-PLANNING-VALIDATION.json) for this amendment. Hardware and operator gates remain open.

## Historical checkpoint — RC5 foundation planning, 6 December 2026

**Phase complete: planning and source/evidence investigation only.** [Open the RC5 dossier](0.9.0/rc5/README.md) · [Audit report](0.9.0/rc5/REPORT.md) · [Design](0.9.0/rc5/DESIGN.md) · [Work packages and gates](0.9.0/rc5/PLAN.md) · [Fresh-session handoff](0.9.0/rc5/IMPLEMENTATION-HANDOFF.md).

Exact intake dev was `324454c77b0be0d1901df554eae7e67ac5da4fac` (tree `0682ce65a8204b00ebc3cf8ae166b3bf2943d2d0`, authored runtime SHA-256 tree `f2b8f2b749fc37b0b39f7a64aaf60661df042263eed5e18dbf6be0aac6130ff8`), containing the postpublication command lifecycle fix `6e165a40fce00bacbceb692f8640660899826933`. Planning commits leave those runtime bytes unchanged. Inspect the actual dev refs and commit log on recovery; do not infer a source identity from this document's date. Published RC4 and latest stable v0.8.5 are unchanged at intake. No RC5 runtime version or release is created by these documents.

New exact-intake evidence is in [INTAKE.json](0.9.0/rc5/receipts/INTAKE.json):

- 40 actual synthetic display × file-level outcome runs preserve exit results, but eight debug display runs with a file miss an event sequence (journal.open); early machine validation, mutable output representation and doctor JSON/report behavior are also demonstrably inconsistent. Fix F01–F04 first.
- 43/43 current-dev synthetic CLI scenarios and 75 focused test methods pass (overlapping catalog); Debian CPython 3.13.5 exploratory full suite had 1,874 methods, one missing-ensurepip environment error and 13 fio-dependent skips. It is not a green full interpreter gate.
- Seven current-dev gallery journeys (16 images, 41 prompts) have expected exits; a real nested settings capture label selects the initial log prompt instead. Three representative verified PNGs are retained as intake evidence, not the complete current release gallery.
- Verified six actual downloaded RC3/RC4 package hashes, then passed 78 disposable ordinary-user lifecycle checks (source/pyz, managed installation/update/rollback/removal, portable relocation, wheel/venv and exact sdist rebuild).
- The intake [hosted dev Verify run](https://github.com/Julesc013/disktest/actions/runs/47533490577) passed its three interpreter offline/CLI stages and all seven named userspaces; all three source/package checks failed because the RC4 gallery is stale for the changed runtime. Local reproduction confirms the exact runtime-binding error. Do not waive it or replace the canonical gallery with the small intake subset.

The 51 [RC5 work items](0.9.0/rc5/work-items.csv), 82 [screen/state entries](0.9.0/rc5/screens.csv) and 172 [inherited requirement/finding/decision mappings](0.9.0/rc5/traceability.csv) define the next implementation. R5-G0 is the planning gate; R5-G1–R5-G10 are the distinct implementation/candidate qualification/publication gates; the historical external G5 remains part of R5-G11 for stable. No source line count or successful simulation closes physical and unassisted operator gates. Linux native 0.9/1.0, Debian first, broader named distros, actual all-minor Python qualification, safe target-free non-Linux exploration and automatic bounded startup listing are active RC5 direction. Preserve the byte-exact companion, existing safety/coverage contracts and explicit choices.

**Next coding action:** verify actual remote dev, start distinct RC5 development version/reader migrations, add independent red controls for F01–F04 and correct the event/machine-output owner before broad refactoring. Continue in detailed coherent commits through the plan and generate the full current-source capture and package/compatibility matrix before publishing a new immutable candidate; do not merge to main for an early stable release.

## Historical checkpoint — RC 4 published; postpublication fix is on `dev`

RC 4 was published as an immutable prerelease from commit `ab611498f3c0c3a3e660eca3ac373bc44a391170` (tree `e12c6ea34178b0be5bbcc413da8ce5cbb8d5854d`). The exact-source software matrix passed on Python 3.8.18, 3.12.16 and 3.15.2; all seven named Linux userspace lanes passed. The source decomposition, typed findings/results, canonical request and logging contracts, target-selection holds, indexed evidence, shared material parameter projection, delivery formats and requirement map are in the candidate. RC 3 remains the immutable performance/comparison baseline. See the [RC4 residual audit and plan](0.9.0/rc4/REPORT-AND-PLAN.md), [publication verification](0.9.0/rc4/PUBLICATION-VERIFICATION.md), [RC4 operator notes](RELEASE_0.9.0-rc.4.md), and [current qualification status](0.9.0/QUALIFICATION-STATUS.md).

The public RC4 `VALIDATION.json` records 1,871 methods per actual interpreter with zero failures/errors/skips, 43 synthetic CLI scenarios, 4,833 package checks per interpreter, 61 native regular-file checks, the paired RC3 performance gate and seven Linux userspaces. All six checksum-listed public assets passed `sha256sum -c SHA256SUMS`; the source archive's extracted-package verifier passed 4,829 local checks.

RC4 is **not** stable 0.9.0; GitHub latest stable remains v0.8.5. Postpublication code review found duplicated command-start and completion presentation in verbose/debug output. The correction is in local source commit `9e76123740c31b073ab707c156e7e2000402b1c5` and mirrored on GitHub `dev` at `6e165a40fce00bacbceb692f8640660899826933` with identical source tree `645cb687113b05928d6e371f8e4c9e64d5673303`; it keeps exact argument/status data in one structured lifecycle event and renders one human projection. The exact patched source ran 1,874 local methods with zero failures/errors, 13 fio-dependent skips and a byte-stability check; full candidate matrix, new version/build, package receipts and refreshed gallery are still required. The detailed [postpublication report](0.9.0/rc4/PUBLICATION-VERIFICATION.md) and [suite receipt](0.9.0/receipts/dev-command-lifecycle-followup.json) identify its scope. RC4 remains immutable.

The remaining release gates include the authorized workshop evidence: named expendable drives and controllers/firmware, actual physical outcomes and unassisted operator tasks; booted SystemRescue and security-policy qualification also remain outside the userspace tests. After G5, qualify a distinct stable source. The 1.0 verbose-default rule is implemented, but no 1.0 package has been released or qualified. Windows, macOS, BSD and other Unix ports remain 2.0 investigations.

The exact code correction is in local commit `9e76123740c31b073ab707c156e7e2000402b1c5` and mirrored GitHub commit `6e165a40fce00bacbceb692f8640660899826933` (identical source tree `645cb687113b05928d6e371f8e4c9e64d5673303`). This checkpoint and the publication report are a documentation-only follow-up after that commit. The public RC4 tag and assets remain unchanged. A future candidate must have its own immutable version and full qualification.

## RC 3 release checkpoint — 5 December 2026

**DiskTest 0.9.0 RC 3 is published and independently verified.** The release branch and tag identify `d1015f08dddd9c60c0c54335c12881382d926b56`. All seven public downloads matched their expected digests. A fresh exact-source build reproduced every distribution format. The latest stable release is **v0.8.5**. The remaining qualification concerns physical benches, booted rescue media and unassisted operators. [Publication report](0.9.0/RC3-PUBLICATION-VERIFICATION.md) · [Independent verification receipt](0.9.0/rc3/receipts/publication-verification.json)

For recovery, inspect the dev and candidate heads, Actions jobs, the release tag and the release’s public assets. Never infer publication from a branch, tag or draft alone. [RC 3 release evidence](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.3) · [Implemented scope and residuals](0.9.0/rc3/IMPLEMENTATION-WORK.md) · [Operator changes](RELEASE_0.9.0-rc.3.md)

## Archived RC3 amendment 02 — 5 December 2026

The latest direction changes the earlier follow-up: Linux-only through 0.9/1.0;
non-Linux ports become 2.0 investigation; log selection is
none/concise/normal/verbose/debug and defaults on (debug 0.9, verbose 1.0);
Python 3.8 is preferred when safe/practical; source/portable/user/system use and
target-selection warnings need deeper design. Read the
[active amendment](0.9.0/rc3/amendment-02/README.md),
[integrated report](0.9.0/rc3/amendment-02/AMENDMENT.md),
[implementation plan](0.9.0/rc3/amendment-02/PLAN.md) and
[fresh-chat handoff](0.9.0/rc3/amendment-02/HANDOFF.md). Investigation/design and
the active plan are complete; this turn contains documentation/dev commits,
not runtime implementation. Starting dev/remote is
`0cefc93d0e34281c8881c023d78790d67ad118c3`; runtime remains published RC2.
The charter remote commit is `6a8a1cd643805cb75c0aa1ecd2d7ef0b472e1fa7`;
audits are `3e401c8bd3ad58f553a5157b52be169345047d2d`, and report/plan integration
is `b70f99d92dfe321ad0dbf7d2f57319f337b6e7a6`. The final validation checkpoint
follows it. Inspect the actual remote ref and
[documentation receipt](0.9.0/rc3/amendment-02/VALIDATION.json) when resuming.
The next development action is **A-WP-00/A-WP-01**: integrated contracts and
small protected-journal/privileged-entry proofs, plus reproduced-defect repairs
with independent regressions. No new runtime/distro/hardware pass or release is
claimed. Do not resume the old Windows/opt-in-log programme.

## Completed RC3 first follow-up — 5 December 2026

Historical direction for this completed first follow-up authorized necessary breaking changes and requested a second report
and plan covering a four-mode output proposal, complete independent human/machine
logs, CLI/interface redesign, other Linux distributions, mandatory Windows 10
support as a target, desirable Windows 7, Intel macOS and BSD feasibility. Read
[the follow-up entry point](0.9.0/rc3/followup/README.md),
[decisions](0.9.0/rc3/followup/DECISIONS.md),
[historical plan](0.9.0/rc3/followup/PLAN.md) and
[historical handoff](0.9.0/rc3/followup/HANDOFF.md). Report/design/plan and independent
documentation/source checks are complete; the
[receipt](0.9.0/rc3/followup/VALIDATION.json) records their exact scope/hashes.
The known report-integration remote commit is
`e254676b0b76d236ef9315340a68b646c4cafe79`; this final checkpoint follows it.
Inspect actual local/remote HEAD and status when resuming.
No runtime port or refactor has begun. The follow-up supersedes old output names,
retention/build assumptions and ordering, while original measured evidence stays
unchanged. Its former next action was F00/F01; the active amendment above now
starts A-WP-00/A-WP-01 and supersedes the conflicting product scope.

## Completed first RC3 architecture review — 5 December 2026

The owner requested a comprehensive review and RC3 design/implementation plan
covering data definitions, reuse, decomposition, exceptions/callbacks, state,
compatibility, performance, debug visibility, testing and hardening. The audited
baseline is dev `510379f6a7bea72c06e3ef858600e8952b6e4f15`, whose runtime is the
published RC2 source. Follow [the RC3 review package](0.9.0/rc3/README.md) and
[its recovery checkpoint](0.9.0/rc3/WORK.md) for current review ownership,
evidence and the next concrete action. The review package now contains the full
report, 22-item findings register, nine architecture decisions, fourteen work
packages and explicit validation gates, with reproduced synthetic measurements.
RC3 runtime changes are proposed, not implemented; the runtime remains RC2.
Independent final documentation/source/receipt validation passed after two
specific citation/dispatch-contract corrections. The next implementation action
was RC3-WP-01; amendment 02 now starts A-WP-00/A-WP-01. The RC2 publication record below
remains the immutable delivered baseline.

## Current RC2 publication checkpoint — 4 December 2026

**DiskTest 0.9.0 RC 2 is published and independently verified.** The requested short prompts, complete nonduplicated choices, related output fixes, current guides and full regenerated captures are delivered. The immutable tag `v0.9.0-rc.2` and candidate branch identify commit `78ca6ece36e40464babc7e9bd76958fb7a380866`; runtime SHA-256 is `13d0681c807627d29d5c6b451ff1ba04b4b43f02c069164e7301db27922b4feb`. All three actual Python 3.8/3.12/3.15 CI jobs passed, and fresh public downloads matched an independent build. The release includes 27 detailed preparation commits; a subsequent documentation checkpoint records publication verification.

Read [RC2-WORK.md](0.9.0/RC2-WORK.md) and [RC2 publication verification](0.9.0/RC2-PUBLICATION-VERIFICATION.md) first. This supersedes the RC1-only source and next action below. Stable 0.8.5, RC1 and the companion assets remain unchanged. The requested RC2 work is complete; G5 physical-device/controller and unassisted-operator qualification remain open before distinct stable 0.9.0 promotion. Preserve the RC2 tag/assets; later runtime changes require a new candidate and fresh evidence.

## RC1 publication checkpoint

- Stage: **0.9.0-rc.1 is published and its public downloads are independently verified**. The candidate workflow completed successfully at 17:49:43 AEDT on 4 December 2026. The independent Adaptive LSBLK distribution was published at 17:43:57 AEDT. See the [publication verification report](0.9.0/PUBLICATION-VERIFICATION.md) and [machine-readable receipt](0.9.0/receipts/publication-verification.json).
- Published source: both products use commit `257e718aa019cae839d88c14adf098da449c8e70`, tree `ca0db26deec018fd2236ea23132e4496171a7b1a`. The original documentation/plan commit is `dc0117619f7166b33929b17ec4bb6906f1b13c5a`; the published candidate contains 55 commits after 0.8.5. New documentation-only recovery commits continue on `dev`; inspect actual remote refs before treating a local commit as durable.
- Candidate runtime: **0.9.0-rc.1**, SHA-256 `ce840803ca88d1757f99c7f19de1782fc64bf2d0396de3d81032a0d0a5d61d42`. The [published ZIP](https://github.com/Julesc013/disktest/releases/download/v0.9.0-rc.1/DiskTest-0.9.0-rc.1-python.zip) has SHA-256 `ecdcf02fdf6260d3d593833d70988aa80c25083ff066c446942f3564bf4c6366`.
- Baseline/stable: `main` and latest stable remain at 0.8.5, commit `bb5dda89f516231fb27edff3dd56f7c3e63a52c2`, runtime SHA-256 `61a7d7aa81a37c7b22acb08caec9528f7530038594e5dc3457b4ea46d7151109`. No stable 0.9.0 promotion has occurred.
- Authority: the repository owner requested the initial plan commit on dev, full 0.9 implementation with frequent detailed commits, testing, polish, merge and release when the applicable specification gates pass. Routine steps within that scope do not need repeated confirmation. No physical target has been identified for this session.
- Plan: [R3 master specification](0.9.0/planning/DiskTest-0.9.0-Master-Specification.md), [work packages](0.9.0/planning/R3-WORK-PACKAGES.md), [129 requirements](0.9.0/planning/requirements.csv), and [current requirement/evidence map](0.9.0/REQUIREMENT-STATUS.md).
- Published verification: the [VALIDATION.json attachment](https://github.com/Julesc013/disktest/releases/download/v0.9.0-rc.1/VALIDATION.json) records 1,755 passing methods and 43 passing CLI scenarios on each actual CPython 3.8.18, 3.12.16 and 3.15.2 interpreter, with zero suite failures/errors/skips and unchanged inputs. It also records 61 native disposable-file checks and 3,821 extracted-package checks per interpreter. Public-download verification independently reproduced the exact ZIP and passed a fresh 3,821-check extracted-package run, verifying 674 payload files. The companion's separate receipt records 120/120 methods and exact original ZIP/30-member preservation. Historical local and failed receipts retain their original source and scope.
- Release routes: `release/disktest-0.9.0-rc.1` / `v0.9.0-rc.1` and `release/adaptive-lsblk-2.0.0` / `adaptive-lsblk-v2.0.0` retain the published source. Both publishers used `make_latest=false`; the latest-release endpoint was checked after publication. Do not update these tags/assets to fold in later documentation.
- Next action: **G5 named physical-media/controller and unassisted operator qualification** using the published candidate and retained procedure. Record actual observations, resolve demonstrated defects on dev, and only then prepare and validate a distinct stable 0.9.0 source for the main publication route. Software implementation, candidate CI, packaging and public-asset verification are complete for this release; no synthetic result can close G5.

## Recovery procedure

1. Read AGENTS.md, CONTRIBUTING.md, this checkpoint and the applicable R3 work packages.
2. Inspect git status, branch, HEAD, recent commits, remotes and current remote refs. Preserve uncommitted or intervening work. Never reset to this historical baseline merely because it is recorded here.
3. Compare the requirement status and named acceptance receipts with actual source hashes. Historical passes do not validate changed code.
4. Inspect outstanding worktrees and commits before duplicating work. Integrate reviewed commits in dependency order.
5. Continue the next unfinished increment. Record its source, tests, failures/skips, exact gate state and next action in a new coherent commit.
6. Before merge/publication, validate the exact committed candidate and resulting source, package contents and product routing. Missing physical/operator evidence remains explicit.

A checkpoint cannot truthfully contain its own eventual commit SHA. Record its parent/current source identity and use Git history or an external receipt to bind the containing commit.

## Work-package status

"Publication-source checks passed" below refers to exact release commit `257e718` and the verified public validation attachments. Later documentation commits do not change that identity. Historical local runs remain in their original receipts; G5 is still separate.

| Increment | Status | Evidence / next boundary |
| --- | --- | --- |
| R3-01 | regression corpus passed at publication source | Complete 1,755-method source-bound suite passed on all three interpreters; historical red receipts and positive/disqualifying witnesses remain preserved. |
| R3-02 | implemented; publication-source checks passed | Mixed-cause admission and cause-specific closure retain original faults and reject uncertain effects. |
| R3-03 | implemented; publication-source checks passed | Explicit fio thread jobs, finite process admission, measured submission pause and native custody passed with the actual native-tool prerequisite. The published native-file harness passed 61 checks. |
| R3-04 | implemented; publication-source checks passed | Typed guard IPC, exactly-one terminal accounting, worker-task custody, retained leader identity and exceptional terminal-finalization controls passed. |
| R3-05 | implemented; publication-source checks passed | Captured command/target/time identity, immutable observations, truthful cache replay and recovery links passed. |
| R3-06 | implemented; publication-source checks passed | Optional routes share Auto/Ask/Stop admission and bounded allowance, including the SCSI historical-counter negative control. |
| R3-07 | implemented; publication-source checks passed | Strict owned-source completion, exact coverage, ordered persistence and finding closure passed after the exceptional-finalization and captured-fixture repairs. |
| R3-08 | implemented and mapped; publication-source checks passed | Common procedure, policy, acceptance and effective settings are mapped in the live 129-row requirement register. |
| R3-09 | implemented and scoped; publication-source checks passed | Exact command/adapter/tool contracts remain; every conditional extension has an explicit retained, disabled or measured disposition. |
| R3-10 | implemented; publication-source checks passed | Bounded remedies and diagnostic rereads retain execution witnesses, admission, original faults and zero qualification credit. |
| R3-11 | implemented; publication-source checks passed | Identity/custody/session controls and exact-current/0.8.5 settings migration passed; unsupported versions cannot restore authority or coverage. |
| R3-12 | implemented; publication-source checks passed | Optional canonical report export, separate delivery failures and final assessment projection passed in the complete current suite. |
| R3-13 | implemented; publication-source checks and gallery passed | Real keyboard/line and interrupt controls, terminal restoration and active-observer paths passed; the current gallery retains exact source/generator identities. |
| R3-14 | implemented; publication-source checks and gallery passed | Exact command semantics, settings dependencies, target-session lifecycle, readable output and result-first presentation passed. |
| R3-15 | implemented; publication-source checks passed | Launcher trust, pidfd custody, Bash/Zsh forwarding and interactive shell adoption passed. |
| R3-16 | implemented; publication-source checks passed | Independent installation transactions, permission/path edit conflicts, rollback and external ownership controls passed. |
| R3-17 | independently qualified and published | Companion qualification passed 120 methods at exact `257e718`; public archives independently rebuilt and all 30 original members/original ZIP verified byte-exact. |
| R3-18 | publication-source software qualification passed | Full 1,755-method suite and 43 CLI scenarios on each actual 3.8/3.12/3.15 interpreter, 61 native-file checks, source-bound gallery, paired profile and 3,821 package checks per interpreter are retained in the published receipt. |
| R3-19 | software mapping and final evidence recorded; G5 open | All 129 dispositions and historical receipts retained; final public attachments and independent checks bind completed software. Named hardware and unassisted operator work remains unperformed. |
| R3-20 | candidate and companion published and independently verified | Public tags, source, archive bytes, checksums, receipts and latest-product routing agree. Main/stable promotion remains pending G5 and a separately validated stable source. |

## Gates

G0 intake and G1–G4 software gates are complete for published candidate `257e718`. The final attachment records actual CPython 3.8.18/3.12.16/3.15.2 execution, native disposable-file checks, current capture provenance, independent product qualification and extracted packages. The earlier 1,124-check source-tree verifier is still only a local preparation record; the final packages and the fresh downloaded package each passed 3,821 checks.

**G5 is open and unperformed:** no authorized named hardware or unassisted operator qualification occurred. **Candidate G6 is complete:** both public products were independently downloaded, their archives reproduced from exact source, receipts and checksums validated, and tags/latest routing confirmed. The [publication report](0.9.0/PUBLICATION-VERIFICATION.md) records exact identities and scope. Stable 0.9.0 has not been merged or released. [Qualification status](0.9.0/QUALIFICATION-STATUS.md) records the remaining boundary; earlier checkpoints below retain their original dates, identities and failures.

## Commit discipline

Explain the concrete problem, behavior changed, relevant boundary, exact checks and known limitations. Keep ordinary prose in natural paragraphs. Preserve deliberate red regression checkpoints as explicitly unreleasable. Do not change test expectations to hide an uncorrected defect, remove a required gate or present mocks as physical evidence.

## Integrated checkpoints

The first source-bound mixed-fault regression commit was prepared from docs commit dc0117619f7166b33929b17ec4bb6906f1b13c5a. Its focused receipt is retained with the tests. It intentionally fails corrected-behavior expectations and must not be released. Production runtime hash remains the baseline hash. Local preparation commit fd54e4d3742421cc0d7f5423d1953824f5c86758 is integrated here with this root checkpoint.

Isolated work streams: evidence/recovery, runtime/process control and UI. UI changes may develop independently, but broader UI/autonomy integration waits for G1. Root owns launcher/installer/publication and shared requirement progress. Preserve outstanding worktree commits before resuming or recreating work.

The native/process/terminal-accounting R3-01 corpus is integrated from local preparation commit 5f437ad2ecaee3f9fc851ef94bac9d31b6c7af06: six methods failed with 11 assertions/subtests, zero errors/skips. Callback invocation is witnessed; production source remains unchanged. See RUNTIME-WORK.md for exact commands and limits. Previous remote checkpoint: 8edffc357c71aa3561c283407c90072c78691d88.

Independent companion foundation: copied the original archive and all 30 members without modification; outer metadata explicitly distinguishes distribution 2.0.0 and runtime 2.0. Four integrity tests cover changed ZIP/member/version, missing/extra members and symlinks. Command: python3 -B -m unittest discover -s companions/tests -v (CPython 3.12.16). Current runtime gates remain red; no companion release was published.

R3-02 integrated from 4b7f246000134c3d3710006f0834e531ba33828a. It preserves all material original causes, uses a shared compatibility guard, binds failed command/finding identity and closes only the supported cause after exact evidence. Source-bound focused validation: 102 passed, zero errors/skips; root separately ran tests/test_remedies_09.py after integration. Runtime SHA-256: 01b92609469b4f750cfe9b38e75f0bbedde54d8a6e4ba316fec3b550163c5888. Ask/budget/provenance and native worker/typed-stop changes remain unfinished. Previous remote checkpoint: be3d2a69e981232524bb470c879710b00592c098.

R3-03 integrated from c39f104e24cfdad0638385b22bf302a72d8df0b9. All code-owned fio workloads now use an explicit validated thread job and require native capability evidence. Unsupported production process contracts are rejected before launch; synthetic subprocess test contracts are declared only in tests. Native pinned-descriptor O_DIRECT read/compare/sample verification and measured pause/resume were exercised. Runtime preparation reports 375 affected methods and 15 focused methods plus four capability subcases passed. New libaio-enabled native qualification is being completed separately. Combined runtime SHA-256: 44f765716d9ad48b463b4c862c734748a0378da6cb9ba54f3163d4f7111f305e. R3-04 remains red and G1 is still open. Previous remote checkpoint: 1ae06436b25030d3c694b65a8629aa1c4bb89ad6.

Launcher foundation: twelve focused methods pass under Python 3.12.16, including actual detached closed-pipe child timeout/natural-completion, literal argv/stdin/status and elevated-provider refusal. A failed initial experiment revealed the optional proc children interface was absent; the implementation now uses kernel waitpid state for completion with bounded PPID observations for signals. This is a local process guarantee, not service/remote activity containment. Shell hooks, adoption and real cancellation input remain the next integration boundary.

Canonical assessment interface integrated from 1a9019b9092fd74f1190b1d58806ad00ec7f3c11: immutable disposition and exit_code, one saved final assessment, explicit legacy fixture adapter. Friendly heading changes cannot alter an executed result. The source-bound preparation ran 33 assessment/runtime tests without failures/skips. This is an integration interface extraction; remaining R3-07 evidence validation is still open.

R3-04 integrated from fedaf19844d8d1cb8a62e16121b7ba37081f9cf0. Typed target/observer causes survive local-I/O workers; exceptional output/cleanup paths retain terminal status, timing and causes after supported tasks settle. Thread-aware process observation and retained waitable leader identity prevent premature completion and PID reuse. Preparation: final 20 focused and 21 local-I/O methods passed; an obsolete older PTY expectation was corrected to assert the typed failure and attached result. The combined G1 run is next and no whole-suite green claim is made.

Recovery controller foundation integrated from 4e12c9cedfef33fc5629500c044a52a11dddbd15. Auto/Ask/Stop and zero/exhausted allowance apply to both demonstrated fallback routes; reservations distinguish prelaunch refusal from attempted native work. Recovery decisions/debits are explicit outcome events. Thirty-one focused methods passed in preparation. Remaining discovery and other recovery routes are still being integrated, with no scope reclassification to evade the optional budget.

Capture-finalization correction integrated from 1827b683118036e861d54ede8e60d6971284c5eb: actual native exit 7, bounded raw bytes and exactly one terminal record survive a final decoding exception. Observation identity integrated from 4dd857d5a5fe409e311233e053cd9bcbe62fd0ad. Native qualification/frozen reviewed delta integrated from 41e9e654c4ad5dbd37337815db470277bdfb624a. Root reran all 33 *_090.py methods with the selected real libaio fio build: passed, no errors/skips, 12.578 seconds. These exercise disposable files, not physical devices.

First complete combined run at remote 0a8ab9d6a70782a44150c9038ddf9b0e849f4777: 1,581 methods, 1,578 passed / 3 failed, 9 failure entries, zero errors/skips, unchanged source/test/fixture inputs. The retained summary identifies every failed method and exact source hashes. Two failures expected a display status before the now-required provenance event; the third contained seven subcases omitting the reviewed fio --thread=1 delta. Specific corrections are now integrated; historical frozen fixture bytes remain unchanged. This old failing receipt is not relabelled green. G1 is held open for the subsequently found active-observer stop-propagation defect.

G1 checkpoint at remote 46c221091dc1e89c891c93ffa68a98cf641ab37f: all named mixed-cause, closure, process custody, observer-control, typed-stop and terminal-accounting methods passed with actual libaio native controls. The complete source-bound run executed 1,619 methods: 1,618 passed / one failed, zero errors/skips, unchanged inputs, 129.041 seconds recorded end-to-end. The only failure is readable transcript density (301 lines versus the inherited less-than-300 limit); this remains a G3 issue, not a whole-suite green claim. Source SHA-256 98f06d4a17e7e2e068c8956b81b62863fb0d476c08a7f5c7e3868a7d00f9aded. See receipts/core-g1-summary.json. New core changes still require regression checks.

Installer transaction/product commits are published. Twenty-two installer and seven optional companion tests pass, including exact frozen installed members/archive, independent uninstall/rollback and real Bash/Zsh literal noninteractive forwarding. Launcher review found lexical-symlink elevated trust and numeric PID signal races; fixes and actual interactive adoption/cancellation are assigned to the runtime stream. No hardware or operator qualification was performed.

UI integration from 386b4d9/f82fea7/0b9a905/eeb15c9/70fd1e9/a58d8dd and all-route recovery from 6f321acc4a61bfb3ff408862f2f9384b8297091a is complete. The one overlapping Runner insertion was resolved by retaining both observation_control and choose_pause_action; neither control path was discarded. Root validation: all five actual native active-observer methods pass (5.769 seconds), all 40 UI methods pass (9.377 seconds), no errors/skips. Optional report export and strict completion provenance remain active separate increments. The complete final suite/CI/capture/package gates have not yet been rerun on this source.

Candidate identity is now 0.9.0-rc.1, with release notes and explicit qualification status. Hardware/operator G5 has not been performed, so the intended deliverable after G1–G4 pass is a software prerelease retaining the stable latest release. The next integrated run (1,689 methods) retained 16 failing assertions/subtests and one error across ten methods, no skips, unchanged inputs; its interrupted SCSI cache regression is under correction and UI/fixture repairs are separately tested. Optional report export is integrated and all 16 report methods pass on an actual CPython 3.8.20 build (5.875 seconds); final source/matrix qualification remains pending.

Integrated report export, explicit candidate/product publication, exact 0.8.5 profiling, compact readable output and launcher lexical-link/pidfd fixes. Actual Python 3.8.20 path in this workspace is review/runtime-python38/install/bin/python3.8; recorded interpreter hash ba84d383e752bbdd0bf6021e7f654a60d82730d84fd6b7d1209b6d7cf675d173. Runtime preparation reports 27 launcher +22 installer +9 actual PTY methods (each shell method uses Bash and Zsh) passed on both 3.8.20 and 3.12.16. Hook/adoption commit b86e32c01e62d13fd04cb17a949de1c4757ea726 is integrated. Permission-only rollback conflict handling is the next installer correction; strict completion/provenance and known-settings migration remain active core work.

UI integration repair260258c is integrated: 198 focused methods passed in preparation, retaining exact default-No consent/signal boundaries and truthful read versus comparison facts. The earlier failed 1,689-method source-bound integration summary is preserved with all ten nonpassing methods; it is not a current candidate pass. Final source-bound captures, full matrix, CLI/native/profile/package receipts and publication remain pending.

## Interrupted-session recovery, 4 December 2026

The new integration checkout is `/workspace/scratch/5a88f8bffca5/disktest`. The previous worktrees remain intact under `/workspace/scratch/1bb0f35b12b0/`. Fresh remote inspection found dev at 36a5e2dbfc8b2ce83bfd8880b9635af77c365214. Its complete Git tree equals the previous local candidate-identity commit 0f4df38; the three subsequent unpublished commits were replayed onto that actual remote ancestry, preserving their changes. The outstanding installer correction 1567015 was integrated as 7f9641a. Root reran all 30 installer methods and nine interactive shell methods (each exercises Bash and Zsh) successfully under Python 3.12.16, with no skips.

The evidence worktree's uncommitted strict-completion patch and red receipt were recovered rather than recreated. Its 508-method receipt reports 491 passed, nine failed and eight error methods with no skips. It is being repaired in that isolated worktree, including explicit supported-version migration. The four surviving capture-generator edits are being completed separately. Documentation audit is producing a live requirement-to-implementation/evidence map while preserving the original planning inventory.

Git reads work directly; direct push lacks a configured Git credential in this environment. The authorized GitHub connector remains available for exact-tree commits with expected-head updates. Never treat a local commit as remotely durable until the remote ref and tree are verified. Existing helper receipts remain outside the repository, and the old worktrees are not reset or deleted.


The completed strict-core repair from 5b933d4 was integrated at 034c1ca. Both actual Python 3.8.20 and 3.12.16 ran 558 focused methods successfully at the preparation source. The first combined root run then executed 1,753 methods at runtime SHA-256 7f7218c163b38cc2e4ea0304969c7e34a566a2b1e47d025387917662458ceaf3: 1,718 passed, five failed, 17 error methods and 13 skips, unchanged inputs. See INTEGRATION-WORK.md and its exact-manifest failed receipt. The principal runtime regression is exceptional terminal annotation before capture; its isolated repair is undergoing actual native checks. Remaining fixture updates preserve their original behavioral assertions. Historical text assessments now explicitly use a pure, nonexecuting fixture and cannot supply live completion authority.

The final native test environment must set `DISKTEST_NATIVE_TOOL_ROOT=/workspace/scratch/1bb0f35b12b0/review/fresh/runtime/native_aio_tools`; ordinary PATH is deliberately ignored by native test discovery's trusted tool lookup. Missing native tools in the first run explain its skips and do not qualify those cases. The real Python 3.8 executable is `/workspace/scratch/1bb0f35b12b0/review/runtime-python38/install/bin/python3.8`. CI separately installs its native prerequisites and runs 3.8/3.12/3.15.

Capture tooling now covers real keyboard and line modes, narrow root/nested questions, 60/80/100-column 24-row review frames, light/no-colour modes and immutable baseline controls. The Ctrl+C witness uses actual PTY line-discipline delivery and atomic signal waiting under default/ignored/blocked inherited states. The final 65-session gallery must be regenerated from the final integrated runtime; preparation images are not copied into final qualification.

## Post-publication recovery, 4 December 2026

A further recovery checked remote `dev` at `257e718` and found that the candidate and companion workflows had completed after the prior transcript stopped. Both products were already published, so no release was repeated. The new checkout is `/workspace/scratch/c636b71a5387/disktest`; earlier worktrees remain preserved. The public downloads passed exact-source independent rebuild/receipt checks, and the downloaded DiskTest package passed fresh synthetic verification. The current gallery guide was corrected to match its already-published 0.9 captures; runtime, generators, images, tags and release assets were unchanged. The persistent entry points are this checkpoint and the committed publication receipts, not any transient workspace path.

### RC5 lifecycle and recording hardening (7 December 2026)

At parent `a6e9c6c`, fix the previously unmatched command-start outcomes:
prelaunch refusal/skip, failed start delivery, failed process creation and
later observation/stream errors. Terminal delivery and raw finalization are
attempted independently, with the first failure retained. IDs are monotonic;
active custody is not an unbounded command-history cache. External inventory
uses the same terminal ownership rule. Native range usability evidence remains
scoped, and synthetic observations never qualify physical I/O. Actual pending
log-writer operation/age is distinguished from local and firmware actors.
Recording changes only at settled boundaries; a failed close or unresolved
actor holds continuation. Segment opening/closing and retained sequence scope
are explicit. The integrated regression run executed 330 methods (323 pass,
7 native prerequisites skipped; no failures/errors). See the
[receipt](0.9.0/rc5/receipts/m3-event-command-segments-20261207.json).
This is not the final-source release qualification; gallery, delivery and
full event/operation/screen acceptance remain open.

### RC5 full local regression and actual journal UX correction

The full detached `a8ba653` run passed 2,102 of 2,116 executed methods,
with 14 specifically native-fio prerequisite skips, zero failures/errors,
and unchanged source, tests and fixtures. Preserve the complete
[suite receipt](https://github.com/Julesc013/disktest/blob/7404865745692b8fdfa843cf026d56844852dd09/docs/0.9.0/rc5/receipts/suite-a8ba653.json.gz) and
[summary / subsequent correction](0.9.0/rc5/receipts/m4-recording-ui-20261207.json).
The actual synthetic PTY collision journey exposed the inappropriate generic
"Change drive" action during log setup. Replace it with explicit destination,
no-file and cancel actions; show human-readable retained-scope boundaries;
record explicit log selections without reopening an unchanged segment. Two
corrected PTY journeys (14 frames, 32 prompts) and 111 affected test methods
pass. The exact-source final full run must include these newer runtime bytes.

### RC5 actual prompt variant captures

The new prompt-frame selector binds explicit occurrences, answered values and
preceding actions so a generic repeated label cannot stand for a later
decision. Added actual selector/reselection, typed edit/retry, SSD discard,
thermal, display, recording-segment/conflict and report journeys; retain the
real generated log segments and reports and verify report consistency and
delivery conflict separately from the drive result. All current cases reached
their actual final dispositions in the initial expanded run. The historical
baseline inherited a current-only prompt selector, which correctly failed;
the pinned historical case now explicitly uses only its own original frames.
Final regeneration and register verification remain separate.

### RC5 exact-source finishing checkpoint — 7 December 2026

The verified hosted capture at `31850ed`, generated from `d329d76` in
workflow 47789771831, retains 92 startup/interaction sessions, 283 images,
779 prompts, six native regular-file controls and 59 actual non-workload,
fixture-provider and disposable delivery sessions. The locally independent
verifier passed 1,977 checks. All 82 registered screens have a representative
binding, 24 have closed scoped contracts and 58 remain explicit. The new
traceability columns carry all 172 inherited rows to current owners, statuses
and evidence pointers; that is not executed-method acceptance.

At the same runtime, the 40 actual display/log combinations and seven edge
routes passed the independent [finishing audit](0.9.0/rc5/receipts/m6-finishing-audit-20261207.json).
The original concurrent 2,122-method suite had one Bash preflight timeout and
14 native prerequisite skips; the isolated rerun had 2,108 passes, 14 skips.
The original failure has not been reproduced and its cause is not proven.
The revised fixture proves foreground process and session identity, normal
VINTR/SIGINT delivery, an actual caught/re-raised KeyboardInterrupt, termination
of the owned fixture and absence of provider/engine launch. One hundred
repetitions of the final witness passed both shells without increasing the
five-second settlement bound.

Hosted Verify 47789357235 passed all nine interpreter regression/CLI steps
(and the Python 3.12 native/performance steps) but failed current source gallery
binding; UBI8/9/10 also independently failed an obsolete qualification-harness
reference to the extracted capability owner. The current harness uses that
owner; the new actual 32 MiB disposable-file missing-tool control passes.
Regenerate and repeat all mandatory exact-source lanes.

Retain all three local paired wall/RSS receipts: the first exceeded the
restricted OEM budget; the second, after removing generated methods on the
structural context owners, exceeded the HDD budget; the third, after an
ASCII-cell fast path, exceeded the restricted OEM budget. Neither the fixed
budgets nor the samples were changed. The optimized formatting matches 5,000
deterministic old/new inputs (15,000 exact width/clip/wrap assertions); 100
affected tests passed. The source changed so the published earlier captures,
matrix and eleven passing stream/ledger stress cases remain historical until
the new source is recaptured/requalified. Local performance remains open.
No release tag or main/stable update is authorized by these receipts alone.

### Final revised runtime and generated evidence — still HOLD

The actual revised runtime source `07a9cda` is bound by successful hosted
capture `dc8fff3` (workflow 47792479121), fully verified locally with the
unchanged final suite receipt: 1,981 checks. The
[final local qualification](0.9.0/rc5/receipts/final-local-qualification-20261207.json)
records 2,124 ordinary and instrumented methods (2,110 pass, 14 native-fio
prerequisite skips each), all 43 CLI, 40 mode combinations plus seven edge
routes and eleven stress cases. All 268 Python files parse under 3.8 grammar
and compile on local 3.12; 715 of 774 runtime named functions were witnessed
in the parent process (not branch/child coverage). All 82 screen IDs map to
actual evidence, 213 bindings; 34 contracts closed and 48 remain. Retain the
unchanged failing local performance gate and prior failed attempts. The
release guard remains open; stable/main remains unchanged.

### Source archive delivery bound correction

Exact `9235fe9` source formats reproduced twice and the extracted source
passed 8,930 checks, but the expanded stored ZIP exceeded the old 64 MiB
general input-file bound. Retain the actual refusal and corrected 46-check
ordinary-user lifecycle against that same archive. Use a dedicated 96 MiB
source acquisition limit while preserving the independent 64 MiB member
and ordinary-file, 128 MiB expanded and 4,096-entry bounds and exact
identity/ownership checks. The deterministic builder enforces matching
budgets before writing the source package. Route captures now exercise the
actual delivered ZIP. Current schema-3 suite method witnesses are checked
as strictly as schema 2. See
[archive correction](0.9.0/rc5/receipts/source-archive-bound-20261207.json).
No release is authorized by this correction alone.

The corrected acquisition/support source `b720c1a` and hosted ZIP-based
capture `c14b82a` (47794607544) pass 1,983 independent source checks against
the complete revised local suite (2,128 methods, 2,114 passes, 14 native
prerequisite skips, zero failures/errors). The
[latest support qualification](0.9.0/rc5/receipts/final-support-qualification-20261207.json)
retains exact support/fixture/test input hashes. Runtime and previously
verified PTY/native captures are unchanged. All 59 real route cases passed.
The readiness guard continues to reject the unsealed fingerprint and the
screen guard continues to reject 48 outstanding contracts.

### RC7 — workshop procedure and text evidence checkpoint, 9 December 2026

The SAS same-hour shifted-history regression was reproduced and corrected. The recovery controller now separates distinct applicable alternatives from the configured repeat count. Default native inventory and reviewed identity-based journal paths are implemented. A single shared text projection replaces routine native dumps, separate screen/file wording and repeated result footers. Text-only acceptance includes original bytes, five-level matrices, replayed terminal cells, control and delivery catalogs; unclosed screen coverage prevents release.

The intermediate device-free scenario capture at runtime commit `288c074c81a52efa78f048eb2fcc9ea604f48231` passed 275/275 invocations and 129/129 startup journeys (408 viewports, 1,182 prompts). A later regression found the previous epoch on a new journal's first message. Release the old target inside its original journal boundary, then begin the blank new epoch, and rerun evidence against that revised runtime. The unused separate command excerpt and duplicate footer paths were retired. Local and hosted release gates must still bind the final source. Neither these tests nor qualified software establish physical/controller success.
