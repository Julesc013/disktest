# DiskTest RC10 resumed engineering and acceptance report

**Decision: integrated development, not released.** Resumed 12 December 2026 AEDT from actual GitHub `dev` `2442c5ee2e928ecab471bfdeae5c36d7b9bc9d9f` (tree `52a9456f39ffe4fb27230add53b5b85d3fa0e0f8`). Runtime identifies `0.9.0-rc.10`; the first frozen qualification input was independently fetched remote commit `e5c2b9b56b61a92d771ba68fcd2b5a6102239c1e`, tree `79a847c82e581b9980a7ac89fb72755abc425a5a`. A genuine applied performance failure on that tree led to a separate acknowledged-transport correction. The corrected, independently fetched source is `0538a0134bbf018cd3d0e83bf7671f068c7e1434`, Git tree `b3f8f5f8a4231870c6d4c7991c50156c3311cb8c`, runtime tree SHA-256 `6fb33538dd4d9f36d0af8f180e4c8bfd330b5f9695f7d39296ac2d35f3421296`. This report is a later documentation checkpoint, not part of either measured tree. A future release seal needs the exact resulting candidate input and fresh source-bound evidence.

**Later exact merged-source supplement:** [qualification checkpoint for c0adea1](FINAL-LOCAL-QUALIFICATION-c0adea1.md) · [all 51 actual synthetic outcomes](SCENARIO-MATRIX-c0adea1.md). The six integration merges and 24 commits are independently counted from actual Git history. The [exact complete hosted run](https://github.com/Julesc013/disktest/actions/runs/48963863405) passed all 23 jobs on c0adea1 and the actual official VALIDATION.json was independently reconstructed byte-for-byte. A later report-only checkpoint does not retroactively qualify new source bytes.

## 1. Executive disposition

RC9's eight observed workshop wizard attempts produced no completed qualifying procedure. RC10 has an extensive integrated corrective implementation; this resumed session repaired further actual qualification, presentation, installed-delivery and incident-admission defects rather than treating the previous work as automatically reliable. All runtime changes were checkpointed on dedicated remote work refs (independent red witnesses before fixes), tested locally, and integrated into `dev` by non-force, expected-parent merges. The final frozen source was fetched back and its exact tree compared. Preserve earlier failed tests and prior published source; a passing test is not proof of physical drive health, company acceptance or release.

The first five integrated slices changed 46 tracked files (1,427 inserted, 136 deleted lines) relative to the recovered dev input, across 18 remote commits including five integration merges. A further work slice preserves the failed applied performance evidence, deterministic red transport test, narrow runtime correction, original local qualification receipts and passing unchanged performance gate. This is a Git diff count, including evidence/docs. Existing earlier RC10 program should be understood through the [integrated checkpoint](IMPLEMENTATION-STATUS-2026-12-12.md), [master specification](POSTMORTEM-AND-PLAN.md), [implementation order](IMPLEMENTATION-AND-DELIVERY.md), [recovery/verdicts](RECOVERY-AND-VERDICTS.md), [presentation/paths](PRESENTATION-AND-PATHS.md), and [all fourteen stage exits](STAGE-RECOVERY-AUDIT.md).

## 2. Verified durable engineering checkpoints

| Work ref | Source-bound evidence | Integrated dev merge |
| --- | --- | --- |
| `work/rc10/resumed-qualification-20261212` | Recovered actual Verify 48948691438: Python 3.9 fixture race and 3.12 S58 semantic binding. Added red witnesses before repairing; 63 focused methods and 423 marker bindings matched the actual prior captures. Health statement on actual health view, paused bytes not accepted coverage; real control prompt orders fixture completion. [Receipt](receipts/w7-hosted-2442c5e-failure-review.md). | [0e36055](https://github.com/Julesc013/disktest/commit/0e3605568ee444b0354cf2089469c90d188f37ce) |
| `work/rc10/correction-display-20261212` | Four red methods, seven assertion failures, then 104/104 focused pass. Inclusive reviewed parent, aligned eligible subset, excluded short tail, one attempt per incident and total ceiling; exact correcting/verified block and broad diagnosis window distinct, pause uses cached actual scope. Current operator docs reconciled. [Red](receipts/w6-correction-scope-red-20261212.md) · [green](receipts/w6-correction-scope-green-20261212.md). | [3aa88d4](https://github.com/Julesc013/disktest/commit/3aa88d479944505c8848582007f8ab1a176fa8db) |
| `work/rc10/installed-journey-20261212` | Maintenance-only assembly rejected. 38 focused methods, eight actual concurrent isolated CLI jobs (6 PASS, one interrupted, one FAIL-drive), independently hashed records. Actual source-package ordinary-account installed journey 145/145 named checks; recovered, interrupted, settings-only review/decline and independently reviewed restart. Missing, stale and borrowed credit receipts refused. [Red](receipts/w7-installed-job-journey-red-20261212.md) · [green](receipts/w7-installed-job-journey-green-20261212.md). | [2e06ec5](https://github.com/Julesc013/disktest/commit/2e06ec560a2621110df4ab8b9b7d4ff1a2a12030) |
| `work/rc10/screen-qualification-20261212` | Red current route catalog missing nine identities; added actual correction, repair/reinstall/reset preview/apply and installed job inspection/decline routes. Intermediate actual 275/275 transcript cases, 131 startup sessions, 19 control sessions, 147 routes, 82/82 representative software screen contracts, 434 real frame bindings. [Green](receipts/w7-current-screen-routes-green-20261212.md). | [3a49297](https://github.com/Julesc013/disktest/commit/3a492970502dc7263590b3f1e5ab70eaa1b4afca) |
| `work/rc10/field-read-admission-20261212` | 14 TB reported geometry synthetic witness, first thirteen 16 GiB extents exactly 208 GiB, fourteenth 92 MiB attempted no credit. Wrong-endpoint diagnostic could previously initiate five extra rereads; downstream proof properly rejected. Exact owned dd or structured terminal fio generic errno now required; positive 512/4Kn exact remainder retained. 130/130 focused methods. [Red](receipts/w5b-field-read-admission-red-20261212.md) · [green](receipts/w5b-field-read-admission-green-20261212.md). | [e5c2b9b](https://github.com/Julesc013/disktest/commit/e5c2b9b56b61a92d771ba68fcd2b5a6102239c1e) |

| `work/rc10/performance-20261212` | Actual failed local and hosted profiles; independent RED readiness witness. Same 1,183 writer acknowledgements, 48.1% fewer selector calls; 206/208 focused pass (two native skips), new applied 100-process gate passed all five cases; full corrected local requalification. [Red](receipts/w7-local-profiles/e5c2b9b-review.md) · [mechanism](receipts/w7-local-profiles/transport-ready-wait-green.md) · [applied](receipts/w7-local-profiles/1bcc26b-applied-review.md). | [Source work tip](https://github.com/Julesc013/disktest/commit/0538a0134bbf018cd3d0e83bf7671f068c7e1434); integrate this report/receipt checkpoint next. |

These counts are overlapping targeted suites and not additive measures of independent test coverage. The initial failed hosted input, exact downloaded artifact digest and skipped downstream steps are retained in the first receipt. The two older generated native-error fixtures were corrected to represent the owned endpoint and complete terminal errno; their original behavioral assertions remain. Never lower a safety/completion validator to make a test pass.

## 3. Source-bound qualification and performance

### First frozen integrated source — e5c2b9b

The [full local machine-receipt archive](receipts/w7-qualification-e5c2b9b-local.zip) retains the original complete suite, CLI, software mapping, screen, install, source and extracted package reports and an independently verified hash index (199,046 bytes; SHA-256 `89e4602d9cbe9e5375ed4e85087a1ac01a1e0244c74a3a8b1ff4a3dd691b6249`). All reports refer to the exact tested source and runtime hash `8151e9713cec8c3face4d1aed8f0d51bc02d8e20449dbed1b7ffce0b3c5b80a8`. No physical drive was used.

| Check | Actual local result |
| --- | --- |
| Offline suite, Python 3.12.16 | **2,472 run: 2,458 pass, 14 native-fio skips, 0 failures/errors**; every runtime/test/fixture input unchanged. |
| CLI / software checklist | **51/51** actual synthetic CLI cases; 190 physical checklist items mapped to 65 executed software tests, zero physical results. |
| Terminal evidence | **275/275** transcripts; 131 startup sessions/418 viewports/1,239 prompts; 19 control sessions/44 viewports; 147 route cases/210 viewports; **82/82 screen contracts, 434 semantic bindings**. |
| Four-format distribution | Two independent builds had identical five checksums; source ZIP 123,034,693 bytes, 3,064 members, all CRCs pass; 11,183,035 bytes below acquisition ceiling. SHA-256 `011d2aa6261e8ebc98a1c901fb8e3e64cdb0e260d72ab0e161d77b702f65875e`. |
| Source/installed | Source verifier 35 checks; extracted ZIP verifier 12,288 checks; actual ordinary-account lifecycle **145/145**, UID 1000, zero physical operations, real system default prefix untouched. |
| Dedicated native harness | Blocked: `FileNotFoundError: fio` (local Debian 13 ordinary user, no fio/SMART/sg/ext tool or sudo); no native-file gate credited locally. |
| Applied local paired profile | Failed on SSD-default: 0.522842 → 0.608195 s, +16.325%/+85.354 ms; four other wall cases and all RSS criteria passed. Preserve [full failed receipt](receipts/w7-local-profiles/e5c2b9b-failed.json). |

### Correction and new applied profile

A separate [deterministic RED witness](receipts/w7-local-profiles/e5c2b9b-review.md) with the actual private regular-file writer exposed redundant writable readiness waits. The [small nonblocking-frame transport correction](receipts/w7-local-profiles/transport-ready-wait-green.md) sends once after the existing signal/deadline checks and waits for read readiness if complete, otherwise retains ordinary partial-send handling. No reduced worker acknowledgements, verification, changed sync, effect authority or safety gates. **208 focused methods run (206 passed, 2 fio skips, no failures/errors)**. SSD exploratory cProfile retained 1,183 actual acknowledged worker requests while selector calls fell from 2,461 to 1,277 (−48.1%).

The [new, independent applied profile](receipts/w7-local-profiles/1bcc26b-applied-review.md) on the corrected runtime passed **all five cases / 100 measured fresh processes**, retaining original data in [1bcc26b-passed.json](receipts/w7-local-profiles/1bcc26b-passed.json). Same immutable RC9 baseline, same joint relative and absolute wall/RSS criteria.

| Synthetic workflow | RC9 median wall (s) | Corrected RC10 median wall (s) | Change |
| --- | ---: | ---: | ---: |
| HDD-default | 0.518391 | 0.576490 | +11.21% |
| SSD-default | 0.585379 | 0.562480 | −3.91% |
| Restricted OEM | 0.338262 | 0.288475 | −14.72% |
| Encrypted read | 0.390726 | 0.393716 | +0.77% |
| Plan startup | 0.264475 | 0.225303 | −14.81% |

The raw profile independently verifies against the fetched corrected work runtime. SSD RSS rose 2,864 KiB (+10.06%), below the joint absolute/relative rejection criterion. Host load and baseline medians differ between attempts; the deterministic selector count rather than the entire timing difference is attributable to the code change. No discarded failures or changed budget, and no hardware throughput claim.

### Exact corrected readability measurement

Re-ran `tools/measure_rc10_normal.py` on independently extracted immutable RC9 and fetched corrected source `0538a01`, the same 13 scenarios and unchanged exits. Normal prose 14,275 → 13,845 words (−3.01%); final summary 4,917 → 3,961 words (−19.44%). The three explicitly defined redundant classes—replayed COMPLETE stage titles (410), repeated primary Why (92), repeated unchanged-zero tokens (141)—fell 643 → 0 (−100%). The engineering 25% redundant-word objective is demonstrated **for those measured classes**; this is not a 25% total-word reduction, a complete semantic duplicate classification or unassisted operator comprehension. Raw per-scenario counts retained with corrected source receipts.

### Corrected exact work source and hosted disposition

The exact fetched corrected work commit `0538a0134bbf018cd3d0e83bf7671f068c7e1434` was kept unchanged throughout the final local suite, CLI, capture, release build, installed workflow and readability checks. The [original source-bound local receipt archive](receipts/w7-qualification-0538a01-local.zip) contains 15 reports and hash-verified INDEX, 199,849 bytes, SHA-256 `5f660a7a30e37e20d7ca9fe3adc2e8789eddc7df88d60252199bd431858a0576`.

| Check | Actual corrected-source local result |
| --- | --- |
| Full suite, Python 3.12.16 | **2,474 methods run: 2,460 passed, 14 native-fio skips, zero failures/errors**. 248.609 s, all runtime/test/fixture inputs unchanged. |
| Actual CLI / qualification | **51/51** synthetic scenarios, 190 physical checklist items mapped to 65 executed software tests; zero physical tests. |
| Real terminal harnesses | **275/275** transcript invocations, 131 startup sessions/418 viewports/1,239 prompts, 19 control sessions/44 viewports, 147 routes/210 viewports. Independent verifier: **82/82 representative software contracts, 434 semantic frame bindings**, physical/operator flags false. |
| Actual four-format build | Two independent builds with identical checksums, verified ZIP CRCs; source ZIP **123,583,997 bytes**, 3,070 members, 122,865,151 expanded bytes; 10,633,731 bytes below 128 MiB ceiling. SHA-256 `59313f87811699f5b1032e59b5bd5d32d31cc369b725205e4ce55069a80ca646`; exact manifest commit, tree and runtime bound. |
| Source / extracted verification | **35 / 12,312** checks passed; both consumed the actual current suite receipt. Public Markdown formatting checks passed. |
| Actual managed installation | **145/145** isolated ordinary-account lifecycle checks, euid 1000; actual RC4/RC9 transition, repair/reset/rollback/reinstall, doctor, installed recovered/interrupted/decline/fresh-start jobs; zero physical operations, actual system default prefix untouched. |
| Applied paired performance | Independently verified corrected runtime profile, five cases / 100 processes, passing unchanged wall/RSS contract, as above. |
| Native/administrator local | No native fio or sudo; 14 explicitly named skips; do not claim these required lanes locally. |
| Publication guard | Read-only `release_readiness.py --check` exited 1 as expected: missing/stale fingerprint. `--fingerprint` printed current input identity only, no register alteration. |

Exact earlier hosted [Verify 48961675275](https://github.com/Julesc013/disktest/actions/runs/48961675275) **completed failed**, not cancelled or ignored. [Publication preflight 48961675266](https://github.com/Julesc013/disktest/actions/runs/48961675266) passed. We independently downloaded and SHA-256 verified all **21** actual GitHub lane artifact ZIPs and parsed their source bindings, matching the local test/fixture source hashes. [Hosted lane summary](receipts/w7-qualification-e5c2b9b-hosted-summary.json) and [selected original hosted JSON receipts](receipts/w7-qualification-e5c2b9b-hosted-selected.zip) (157,471 bytes, SHA-256 `60cb8dd7e14183b8b633ac1a43655232d13988ab53e72bddef1dc684313261d2`) retain exact reported results and all artifact digests.

All nine interpreter suites, including the previously failing Python 3.9 and the declared 3.16 alpha preview, passed **2,472 methods each with zero errors/failures/skips** and **51/51 CLI cases each**. Twelve named Linux userspace lanes passed their declared runner-kernel/reduced-tool scope (not actual boots or physical systems). The 3.12 actual terminal and independent verification passed all 82/434 bindings; the native regular-file harness passed **67 checks across 68 native command invocations**, no unavailable entries, source/tools unchanged. The actual artifact 16611119802, SHA-256 `f2a7332fa754ea03d38d5db28cf536c4e2771b0613b6d6a63e35377f5b02364c`, contains that result and the full failed profile. HDD median 0.769988 → 0.921245 s (+19.64%); SSD 0.837010 → 1.004012 s (+19.95%); other cases and RSS passed. This independently confirms the narrowly investigated performance issue. The following historical-archive/source/reproducibility/administrator/extracted-package steps in 3.12 and final evidence assembly were skipped; no G7/G8/G9 or system/admin closure inferred.

The final correction was integrated into actual dev `c0adea1386c3f53f4e4842ea15e864b6b9d86fe1`, then independently fetched and fully rerun. The [later exact merged-source qualification supplement](FINAL-LOCAL-QUALIFICATION-c0adea1.md) establishes all 23 hosted jobs passed, all nine 2,474-method / 51-CLI lanes without skips, twelve userspaces, native 67, representative 82/434 and actual isolated administrator 149/149, passing unchanged applied hosted profile (HDD +10.97%, SSD +9.67%). Local exact 2,474 methods/14 unavailable-fio skips and 145 ordinary-user lifecycle also passed. The official hosted validation JSON was independently reassembled byte-for-byte from all 21 verified actual lane ZIPs and exact package. Source-bound evidence is complete for that exact development SHA; subsequent report-only merges produce new Git inputs and require future reviewed seal and final exact candidate validation. This is not release approval or physical/operator acceptance.

## 4. Requirements and bounded dispositions

The rows describe the integrated source and evidence, **not** individual release-gate closure. 'Implemented / bounded' means relevant software controls exist and were exercised; the listed limits still apply. The independent specification is authoritative for exact expected outcomes.

| Requirement | Integrated behavior / evidence | Outstanding |
| --- | --- | --- |
| R10-01 | Canonical typed identity, matched raw/reported relationship, serial/WWN, geometry, epoch and use gates; synthetic matched and refusal controls. | Actual former SATA selection failures on the bench. |
| R10-02 | Mandatory/core versus optional ATA/SAT diagnostic roles; genuine errors and missing required alternate remain limiting; status-4 replay. | Actual narrower core response for affected HPE hardware and independent current health. |
| R10-03 | Separate SCSI readiness and operation-specific activity; unknown ambiguous fixed/descriptor state stays restrictive. | Documented real idle/active/background tests on affected SSDs; no vendor state invented. |
| R10-04 | Exact discovery baseline SMART provenance and truthful diagnostic-only disposition. | Real field rerun/incomplete-health controls in actual environment. |
| R10-05 | Typed ENODATA/EIO and exact native endpoint/errno; grouped kernel/CDB/clock/request evidence; 208 GiB prefix and tail regression. | Original clock/target attribution and real 14 TB controller workload. |
| R10-06 | Prior RC9 reader settlement/worker result custody retained; actual disposable-file control and strict changed/write/unknown actor stops. | HBA/systemd and long real concurrent runs. |
| R10-07 | Independent durable intent/settled/proof history, read-only inspection and settings-only reviewed restart; installed actual synthetic exercises. | Trusted persistent continuation remains intentionally unavailable; more crash-boundary and physical verification. |
| R10-08 | One verified managed intake, staged install/repair/reset/rollback/cleanup, old alias/PATH and active-process controls; actual disposable ordinary account. | Actual workshop deployment and unassisted operation; isolated hosted administrator passed at c0adea1. |
| R10-09 | Default optional recording None; mandatory private Debug and job state; canonical outcome/Why/Next, separate sinks and explicit settings report. | Broader semantic redundancy and actual human comprehension/retention practice; scoped duplicate metric remeasured below. |
| R10-10 | Remote red/green checkpoints, exact SHA, independent qualification route and installer-journey evidence gates. | Gate-specific reviewed seal, physical/owner disposition, actual candidate publication and G10 public verification; c0adea1 automated qualification passed. |
| R10-11 | Exact per-kind ranges, barriers and readback; partial command does not count; discard capability not healthy/sanitize proof. | Physical persistence, controller/cache and actual classes. |
| R10-12 | Named support envelope, identity/epoch rules, fixtures and historical reproducibility. | Actual Debian workshop hardware/adapter/toolchain and affected hotplug conditions. |
| R10-13 | Bounded in-run transient read/compare proof and independent disjoint reads with explicit holes; per-stage fail-closed routes. | Do not generalize ambiguous mutation/metadata/local zero/CRC repair; actual field unattended trial. |
| R10-14 | Typed native source/sense/CDB grouping, candidate request offset distinct from exact proven range; no mixed/foreign recovery borrowing. | Actual correlated timing, multiple events and controller-specific evidence. |
| R10-15 | Conditional ordinary read-stage aligned local correction only with explicit reviewed envelope, independently localized fault and per-effect gates. No brand-only full-zero ban; preserve/3PAR restrictions remain. | Site authority and useful/stable physical behavior; no generic mutation retry. |
| R10-16 | Cause-specific closure, three stable exact checks and required coverage; historical fault retained, adverse media growth remains disqualifying. | No invented site tolerance, physical remap not proved, current policy/owner acceptance. |
| R10-17 | Finite per-region/round/write/time and shared budget, pure replay and full-scan budgets distinct; zero budgets suppress authority. | Measured multi-hour multi-incidence latency and appropriate workshop budgets. |
| R10-18 | Exact planned sample/read/write/persist/compare scopes and current generation; accepted ranges cannot be substituted by failed progress or old CRC. | Physical cache/power-loss evidence, independent extended failure matrix. |
| R10-19 | Fourteen registry operation audit; safe same-effect/temporary barrier retry only where reviewed, uncertain topology/mutations remain HOLD. | Any wider stage-recovery route needs separately proved exact authority and effect; physical stage-specific controls. |
| R10-20 | Semantic focus, precise correction range, cached pause, 82 representative software screen contracts; 25 display/file pairs and history modes. | 25% scoped duplicate reduction objective met for the three defined measured classes only; overall total-text and broader semantic reduction are distinct; unassisted operator trial. |
| R10-21 | Independent operator log, Debug, state, report directories, schema 4 and safe resolver, explicit current mode/destination precedence and ordinary user install. | Actual administrative/site backing and filesystem/topology conditions. |
| R10-22 | Mandatory off-target durable state independent of optional outputs; verified chain and closed report order; eight parallel isolated jobs and real installed review. | Real crash/long-run robustness across hardware, safe persistent continuation not approved. |

## 5. T10 acceptance ledger — all 42 families

'Software' below means specific existing software coverage, not every positive and negative cell independently reviewed. 'Partial' exposes a material unmet portion, including delivery outside the measured environment. No row is declared physical or operator PASS. Preserve the original test design and retained red/green receipts; consult [T10-01–14](POSTMORTEM-AND-PLAN.md) and [T10-15–42](SOURCE-AUDIT-AND-VALIDATION.md).

| Family | Evidence / scope exercised | Unperformed or bounded portion |
| --- | --- | --- |
| T10-01 | Software: canonical intake and negative identity/geometry/use controls. | Physical intake of affected devices. |
| T10-02 | Software: exact original status-4 response classification, synthetic narrower-core positive and strict adverse/missing-source controls. | Actual narrower diagnostic output on affected drives. |
| T10-03 | Partial: fixed/descriptor activity semantics and explicit unknown/supported distinction. | Actual known-active/idle/background operation states on affected protocol/model. |
| T10-04 | Software: inventory-only retained baseline provenance and missing/invalid proof controls. | Actual physical inventory baseline. |
| T10-05 | Software: owned ENODATA/structured fio, grouped CDB/sense/chronology; mixed/native-source negatives. | Original conflicting clock and live device correlation. |
| T10-06 | Software: exact 13 × 16 GiB, partial fourteenth uncredited, 512/4Kn aligned tail and wrong-endpoint unchanged prefix. | Real 208 GiB/14 TB transfer. |
| T10-07 | Partial: actual disposable worker and simulated reader/ownership observations; refusal controls. | Bench HBA/systemd competing observer and sustained physical custody. |
| T10-08 | Partial: inspected/settled historical state, fresh settings-only restart, no borrowed authority/coverage. | Separately trusted persistent continuation deliberately not implemented. |
| T10-09 | Software: exact alignment, byte union, generation/persistence/compare and short/overlap controls. | Physical cache durability. |
| T10-10 | Partial: actual source ZIP installation, Bash/Zsh and aliases, upgrade/rollback, repair/reset and lifecycle; ordinary account and hosted admin as separately reported. | Actual production system/operator; admin status in §3. |
| T10-11 | Software: 51 CLI scenarios with SATA/SAS/NVMe, OEM/specialist, HDD/SSD, logical geometry and access restrictions. | Actual drive classes, PATA/other legacy paths only within documented support. |
| T10-12 | Partial: keyboard startup, Help/Back, quit, cancel, recovered status, review, None/Debug and narrow terminal PTYs. | Unassisted human tasks. |
| T10-13 | Partial: actual newly built archive, current guides and isolated managed lifecycle. | Exact public RC10 download after release, real system/user experience. |
| T10-14 | Partial: RC8/RC9 case-family fixtures and preserved originals/private provenance. | Actual same-hour/update behavior and independent full field replay. |
| T10-15 | Partial: workshop-shape 92 MiB ENODATA; separately independently attributed synthetic CDB and exact medium-window controls. | Original live 14 TB+kernel timeline, actual causal interpretation. |
| T10-16 | Software: three stable exact reads, end-range and fresh health/late proof; original failure retained. | Physical stability and durability. |
| T10-17 | Software: narrow authorized read-stage synthetic localized correction, barriers, independent exact readback and negative custody/address controls. | Actual remap mechanism/cache/stability. |
| T10-18 | Software: HPE full-read, exact approval/correction scope, no full zero, preserve/Stop/Ask/no-write controls. | Site-approved physical localized rewrite. |
| T10-19 | Partial: bounded aligned subranges, explicit holes, address/parent/clock and exact proof controls, 4Kn remainder. | Real multiple asynchronous recovery events. |
| T10-20 | Partial: persistent-hole/FAIL or HOLD and distinct disjoint coverage, shared virtual budgets. | Multi-region sustained physical independent scan. |
| T10-21 | Partial: strict disqualifying growth policy, stable qualified closure where no disqualifying growth. | Owner-approved site exception not supplied or implemented; do not simulate a new allowance as approved. |
| T10-22 | Partial: ATA/SAT, SCSI and NVMe role/current/media-path checks and namespace/identity controls. | Actual protocol/firmware conditions at each boundary. |
| T10-23 | Partial: configured bounds, stable rounds, virtual clock and shared-region/run limits. | Sustained actual clock/parallel resource/latency and field tuning. |
| T10-24 | Software: Auto/Ask/Stop/quit and eight concurrent actual synthetic invocations with separate private job chains and outcomes. | Real unattended overnight workload. |
| T10-25 | Partial: bounded re-audit after incomplete prepare, only proven temporary barrier recovery. | No blind ambiguous GPT/partition/signature reconstruction; physical failure injections. |
| T10-26 | Partial: exact front/tail CRC per-kind sample/parent scope, invalidation and settled replay. | Ambiguous sample mutation remains HOLD; native persistence fault lane. |
| T10-27 | Partial: verified ext4 creation/check and narrow pure temporary barrier; observation not blind recreation. | No generalized automatic ambiguous filesystem recreation; actual fault lane. |
| T10-28 | Partial: parent/child cleanup, fresh topology gates, temporary barrier and conservative HOLD. | No uncertain cleanup replay; real incomplete topology controls. |
| T10-29 | Partial: pure settled zero replay, persisted exact prefix, compare obligation and negative short/failed barrier tests. | No broad zero-remediation write route after ambiguous EIO; actual fault/native cache behavior. |
| T10-30 | Partial: firmware self-test/capability, historical vs current role, unknown remains restrictive. | Known active/idle, actual same-hour device results. |
| T10-31 | Partial: unsupported discard limitations versus mixed cause, post health and detach gates. | Physical deallocation/cleanup/device state. |
| T10-32 | Partial: actual local worker exit/suspend/settlement and simulated foreign writable/reader conditions. | Bench reader and actual native I/O-control qualification as separately reported. |
| T10-33 | Partial: durable independent state, ordered proof, corrupt/incomplete/close-failure controls; installed history and restart. | Every crash/torn IO boundary and trusted cross-process continuation. |
| T10-34 | Software: seven width/view conditions, semantic style, focus, pause, no-color and frame bindings. | User comprehension and actual readability. |
| T10-35 | Partial: 25 level-pair combinations × two history modes, full representative capture; summary compaction measured. | Scoped measured duplicate classes removed; broader semantic redundancy and observed human results remain unqualified. |
| T10-36 | Partial: schema 4, current explicit preference precedence, source/pyz/managed routes and isolated install. | Actual administrator result in §3 and deployment in the workshop. |
| T10-37 | Partial: independent path backing, permissions/revalidation, changed/unavailable and failure controls. | Real approved root-disk/storage topology, operational retention. |
| T10-38 | Software: eight actual concurrent synthetic jobs, isolated histories and failed/interrupt controls; actual installed upgrade/maintenance. | Long physical contention and actual site filesystem failure. |
| T10-39 | Partial: disposable-file native harness and independent synthetic proof tests, local dependency disposition in §3. | Isolated dm-dust/loop clear-on-write lane and sustained native fault injection not performed. |
| T10-40 | Open: actual separately authorized representative controlled pilot. | All physical/parallel/workshop/unassisted operator cells. |
| T10-41 | Partial: exact integrated software evidence in §3, source/assembly/receipt review. | Final reviewed candidate/seal and public asset verification; exact c0adea1 full hosted and independent assembly passed. |
| T10-42 | Partial: measured paired process overhead and previous summary compaction, bounded resource/attempt contracts. | Multi-hour resource/IO/queue/checkpoint/record growth and human readability, physical budgets and the subsequent exact candidate applied performance gate; c0adea1 actual local/hosted gates passed. |

## 6. Procedure and effect audit

The complete [fourteen-operation registry review](STAGE-RECOVERY-AUDIT.md) is retained. The operative safety/acceptance boundaries are:

| Operation | Recovery and verdict boundary |
| --- | --- |
| baseline | Current target-bound inventory/health; no missing evidence credited. |
| short | Own explicit firmware actor, known capability/unsupported limited, require current result; unknown activity holds. |
| prepare | Fresh exact topology, inspect incomplete effects, no blind reconstruction; only independently proved temporary barrier may repeat. |
| front | Exact mapped CRC and both barriers; pure settled local replay, no extra payload on ambiguous evidence. |
| filesystem | Creation and check separate, exact scratch/unmounted topology, observe uncertain state, no blind reformat. |
| teardown | Parent/child refresh and persistence separate; hold unresolved transition. |
| zero | Pure settled interruption from accepted checkpoint under unchanged scope; no direct generic diagnostic mutation retry. |
| compare | Same expected-zero operation, current persisted range and stable proof; pattern mismatch cannot borrow generic read recovery. |
| tail | Parent-relative exact sample and generation; no speculative unapproved retry. |
| read | Owned exact native incident, bounded fresh reads; only narrowly reviewed precise local correction with independently demonstrated scoped failure and verification; all confirmed coverage separate from history. |
| long | Own current autonomous activity, require fresh result; no substitute work while unresolved. |
| discard | Selected actual effect and barriers, pure unsupported limited; no speculative repeat/fallback or sanitize claim. |
| post | Fresh health, unresolved adverse/current limitations and source-bound assessment. |
| remove | All required proof and open findings adjudicated before reviewed detach; no blind repeated detach. |

Operator can refuse, keep data, choose Ask/Stop, reduce bounds or decline fresh Start. An allowed effect is not evidence of completion; incomplete, uncertain or mixed evidence is restrictive. No invented remapped-sector tolerance, arbitrary HP/HPE no-write policy, branch-specific alias exemption, physical-media verdict from raw EIO/ENODATA, or status-zero/EOF-only completion. SCSI background scan does not establish self-test activity or idle; specialist and unsupported geometry/PI remain limited by named procedure and reviews. No device writes were performed in this session; every test used an explicit simulation, synthetic native responses, process/PTY workers or disposable regular files.

## 7. UI, installer, portability, repository hygiene

- The ordinary-account lifecycle tests exercised **installed entry points**, not just Python imports: actual prior RC4 and RC9 source, staged candidate ZIP, installed procedure, upgrade/rollback/reinstall/repair/reset/cleanup, history inspection, explicit decline and new job/epoch; home and installation paths disposable. User/admin distinction is recorded, never infer system privilege success from ordinary install.
- The representative screen replay examines both persistent projected output and live controls, actual semantic anchors and prompt/route identity, not screen count alone. Numeric investigation and corrective intervals are kept distinct from accepted coverage. Private Debug and job journals remain mandatory independent of optional operator records; no made-up logs, copied old coverage or implicit restored authority.
- Independent Adaptive LSBLK companion has no source change relative to RC9. Preserve published RC9 and older assets, prior evidence manifests (including empty streams), and unrelated products.
- At first frozen tree e5c2b9b, `git ls-tree -rl HEAD`: 3,171 tracked blobs, 124,340,989 bytes in aggregate; corrected tested tree 0538a01 has 3,177 tracked blobs / 124,886,607 bytes; no tracked cache/build/temp-name patterns (`__pycache__`, node_modules, venv, dist/build, pyc/bak/tmp, etc.). 136 zero-byte tracked evidence files are retained, not treated automatically as waste. Largest blobs are historical qualification ZIP receipts. No generated new package, raw workshop private input or scratch capture was checked in. Preserve only compact hashed machine-receipt archives and raw performance reports, not the 39.8 MB hosted ZIP or hundreds of megabytes of raw terminal captures. The earlier validated source ZIP was close enough to the 128 MiB acquisition ceiling to require a fresh exact-byte measurement. Deleting historical receipts to reduce size would break provenance; evidence/package separation may be considered separately if acquisition headroom actually becomes a blocker.
- No force updates, branch deletions, destructive cleanup, modifications to published tags, stable or main. Direct git push requires credentials unavailable in the shell; authorized GitHub connector created exact SHA-verified blobs/tree/commits and performed expected-head non-force updates. Local and remote commit metadata may differ for earlier work receipts; exact tree equivalence was verified and final qualification uses the actual fetched SHA.

## 8. Release and remaining work

The active readiness register is [RELEASE-READINESS.json](../rc5/RELEASE-READINESS.json), version 0.9.0-rc.10, source fingerprint unset, **all nine gates open**; no reviewed-seal assertion. G1 event integrity, G2 settings/migration, G3 startup/identity, G4 execution/custody, G5 interface, G6 packaging/lifecycle, G7 actual environments, G8 independent integration/performance, G9 terminal evidence/current docs each need review of exact applicable source, including the observations in §3. G10 is postpublication independent download verification; G11 is separate stable acceptance. Do not bypass through manually tagging or publishing a draft. At directly read frozen refs, `main=367e59f98f16512a678aa194628821c87a4e5681`, previous published RC9 `430bb4ce51f4541e8ce15bb9556d540103385b74`, stable tag v0.8.5 `bb5dda89f516231fb27edff3dd56f7c3e63a52c2`; no `v0.9.0-rc.10` or release-candidate branch. An actual GitHub release-by-tag lookup returned 404; latest stable is v0.8.5. Current RC9 release ID 477582692, body hash, all seven asset IDs/labels/digests/sizes and dates match the retained baseline exactly. Issue [#6](https://github.com/Julesc013/disktest/issues/6), declaring the maintainer’s intended project license, remains open.

| Priority | Concrete unresolved condition and next work |
| --- | --- |
| P0 software | Exact c0adea1 hosted Verify and independently reconstructed assembly passed; conduct gate-specific independent review and current reviewed input/candidate qualification. Any later genuine failure needs a new red/green work ref and requalification. No stale or cancelled CI becomes passing evidence. |
| P0 safety/field | With separate per-target owner authority, controlled expendable physical hardware pilot across previous fault shapes, independent known-healthy controls, SCSI documented activity, HPE read/correction, 512/4Kn, SAS/ATA/SAT/NVMe and specialist/protected paths, long simultaneous workloads. Retain actual controller/kernel/toolchain/package and private logs; no live physical work authorized or possible in this environment. |
| P0 fault lane | Actual isolated native fault and guarded clear-on-write/persistent-error tests, including dm-dust where available under independently granted disposable guest authority. Do not weaken device admission for convenience. |
| P0 verdict/policy | Seek documented company-approved tolerated remap/defect growth (if any) and intended local overwrite envelope. Until then strict existing adverse-growth criteria and preserve/explicit modes are authoritative. Resolve licensing/redistribution issue #6 with the owner before the applicable publication decision; no new legal claim. |
| P0 effect/custody | Retain conservative HOLD for ambiguous mutations/metadata/autonomous activity, no trusted cross-process continuation. Any wider automated stage repair needs exact scoped effect authority, settled source, current topology and independent proof, separate negative controls. |
| P1 installation/UX | Actual administrator and target operator acceptance (as distinct from any hosted administrator checks), real target OS/tools, unassisted install/upgrade/doctor/review/run, measured comprehension and broader semantic redundancy beyond the measured three-class target. |
| P1 performance | Applied paired RC9 process-profile disposition plus multi-hour physical latency/memory/disk/IO/queue/settlement, record growth and concurrency measurements. Do not waive an exceeded measured budget. |
| P0 publication | W8 controlled trial/disposition; W9 review current G1–G9 and seal fingerprint in separate exact-input commit, exact full Verify plus preflight; owner decision for distinctly labelled limited experimental prerelease only if software gates pass and field omissions visibly disclosed. No silent downgrade. Candidate workflow owns tag/assets; verify G10 fresh public downloads. W10 only after G11 evidence, no stable promotion now. |

All resumed implementation slices and the additional performance correction have recoverable remote checkpoints; the exact final integration is stated in §3 and the updated work checkpoint. Report changes create a later source identity. This concludes the bounded remotely recoverable engineering and qualification work recorded here, not a claim that the complete 22-requirement / 42-family physical-acceptance program or RC10 release is done.
