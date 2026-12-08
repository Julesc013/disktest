# RC5 and stable 0.9 test plan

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

Updated 7 December 2026 (AEDT). This is an execution and acceptance plan, not a new passing receipt.
The audited implementation baseline is `8f0cf6da9f4a52ce1d08f90a270a924baef3242e`; later commits require the invalidation review below.
Use [the completion plan](COMPLETION-PLAN.md), [current completion register](completion-register.csv), [TODO](../../../TODO.md), and [stable acceptance](../STABLE-ACCEPTANCE.md) together.
Historical and current results remain attributed to their actual source, inputs and host; never relabel an old run as execution of a new commit.

## 1. Finite coverage and evidence contract

| Register | Required reconciliation |
| --- | --- |
| [51 work items](work-items.csv) | Every R5-001–051 has an implementation disposition, owner, remaining acceptance and release gate. |
| [24 fio items](fio-capabilities.csv) | Every FIO-01–24 maps to tests/evidence or an explicit conditional/external disposition; unchanged writers are a valid reviewed decision. |
| [11 fixture items](FIXTURE-MATRIX.md#rc5-additions-to-the-acceptance-ledger) | Every FIX-01–11 maps to named positive, negative and unknown/incomplete cases within its stated scope. |
| [82 screens](screens.csv) | Every S01–S82 maps to a reachable state, semantic assertion and appropriate actual capture, or a documented unresolved requirement. |
| [172 inherited entries](traceability.csv) | Preserve each prior ID and requirement; identify its current owner and executed method IDs, including negative controls and external limits. |

These sets overlap; their 340 register entries are not 340 independent tests, and row counts are not a completion percentage.
Choose cases by distinct parser, authority, custody, effect, delivery and platform boundaries. Do not promise every Cartesian product of hardware, modes and faults.
For each acceptance record retain source commit and full runtime binding, test/tool/fixture hashes, exact command, interpreter, OS/kernel/architecture, actual tool identities, outcome and raw evidence location.
Record whether execution was synthetic, captured-response replay, regular-file native, container userspace, booted guest or physical hardware. Unknown is not pass.
Mandatory software suites permit no failed, errored, skipped or expected-failure method/subtest; documented reduced userspace capabilities are separate from that rule.

## 2. Focused checks while implementing

Run the smallest affected family plus an independent positive and failure boundary after each coherent change; commit the implementation and its evidence references.
Do not run every interpreter/distro/gallery after a wording edit. Run the full frozen matrix after the required implementation slices and captures are ready.
The table names existing test files under `tests/`; add missing assertions to the appropriate owner rather than creating a second release suite.

| Change slice / work IDs | Existing focused families | Required additional closure |
| --- | --- | --- |
| Baseline and receipts: R5-001,038–039,044 | `test_validation_receipts_083.py`, `test_rc5_validation_lanes.py`, `test_rc4_contracts.py` | Reconcile all register IDs with actual executed method IDs and reject stale/wrong/duplicate/missing inputs. |
| First M1 regression: R5-FIO-24 / inherited DT090-013 | `test_unified_085.py`, `test_rc5_selection.py`, `test_capabilities_05.py`, `test_one_procedure.py`, `test_admission_08.py` | Restore already accepted HP/HPE full-read default and gated selected/required HDD zero; correct the brand-only HOLD oracle, retain independent authority/restriction negatives, reconcile mock buffers/catalog/captures per [policy reconciliation](POLICY-RECONCILIATION.md). |
| Events/logs: R5-002–009 | `test_rc5_event_routes.py`, `test_output_rc3.py`, `test_logging_05.py`, `test_logging_07.py`, `test_logging_policy_rc3.py` | Typed producer/schema inventory, complete projection equality, stream closure and all live segment transitions. |
| Request/settings/host: R5-010–014 | `test_settings_083.py`, `test_rc4_contracts.py`, `test_rc5_config_recording.py`, `test_recovery_085.py` | Narrow ownership, defaults/origins/material fingerprints, config template/discovery and explicit stable migration pairs. |
| Inventory/selection: R5-015–018 | `test_rc5_startup_inventory.py`, `test_rc5_selection.py`, `test_launcher_090.py`, `test_rc5_fixture_matrix.py` | Common Adaptive/custom custody, literal argv/trust/stream handling, shared budget and complete selector states. |
| Runtime/backend/evidence: R5-019–023 | `test_runtime_090.py`, `test_native_runtime_090.py`, `test_rc5_fio.py`, `test_remedies_09.py`, `test_recovery_09.py`, `test_capabilities_05.py`, `test_rc4_contracts.py` | Normalized native/simulation lifecycle, phase owners, broad-catch/finalizer inventory and all fio dispositions. |
| UX/control/results: R5-024–028 | `test_ui_09.py`, `test_interrupt_085.py`, `test_settings_083.py`, `test_terminal_capture_083.py` | Stable screen IDs, setting origins/defaults, inventory editor, missing result/delivery journeys and capture mapping. |
| Delivery: R5-029–033 | `test_delivery_rc3.py`, `test_install_090.py`, `test_launcher_090.py` | Actual user/custom/system scope lifecycle, relocation, conflicts, modified/unrelated file preservation; native packages conditional. |
| Platform: R5-034–037 | `test_rc5_validation_lanes.py`, `test_runtime_090.py`, `test_delivery_rc3.py` | Exact interpreter/userspace receipts; booted guest and non-Linux surface-specific dispositions. |
| Performance/docs: R5-040–043 | `test_output_rc3.py`, `test_terminal_capture_083.py`, `test_performance_tooling_083.py` | Same-work performance, bounded stress, final gallery and executable documentation examples. |
| Freeze/publication: R5-045–046 | `test_current_publication_083.py`, release-receipt tests and release-readiness controls | Exact frozen source/asset/receipt agreement and unclosed-gate rejection before publication. |
| Stable/conditional: R5-047–051 | Migration/default tests plus [stable acceptance](../STABLE-ACCEPTANCE.md) | Authorized hardware/operator results; isolated 1.0 dry build; no unqualified new operations/ports. |

Example focused execution, from the repository root:

```sh
python3 -B -m unittest discover -s tests -p 'test_rc5_event_routes.py' -v
python3 -B -m unittest discover -s tests -p 'test_rc5_startup_inventory.py' -v
python3 -B -m unittest discover -s tests -p 'test_rc5_fio.py' -v
python3 -B -m unittest discover -s tests -p 'test_install_090.py' -v
```

Native-focused files require their declared utilities; a missing-prerequisite skip remains open until that control executes on a qualified lane.
Use safe helper processes, synthetic devices and owned temporary files. No routine test may discover or exercise an arbitrary real target.

## 3. One final frozen software matrix

The executable lane policy is [`tools/validation_lanes.py`](../../../tools/validation_lanes.py); CI is [`.github/workflows/ci.yml`](../../../.github/workflows/ci.yml).
Record the actually observed versions and immutable image/source identities, not merely requested tags. Update the policy and documentation deliberately when pins change.

| Stable series | Required pinned interpreter |
| --- | --- |
| 3.8 | 3.8.20 |
| 3.9 | 3.9.25 |
| 3.10 | 3.10.22 |
| 3.11 | 3.11.18 |
| 3.12 | 3.12.16 |
| 3.13 | 3.13.18 |
| 3.14 | 3.14.10 |
| 3.15 | 3.15.2 |
| Experimental preview | 3.16.0a2; provisioning selector `3.16.0-alpha.2` |

Each stable lane runs the entire current method catalog, software qualification mapping, 43-case CLI corpus, package build and extracted-package verification.
The preview is separately labelled experimental. CI scheduling permits its job to fail, but current aggregation requires a passed exact preview attempt; a failure needs investigation and an explicit policy change, not silent omission.
CPython 3.8.0 minimum-floor smoke is additional, separately scoped evidence; it does not replace full 3.8.20 execution. Source provisioning must retain the official source identity.

| Userspace lane | Reviewed image/source | Scope |
| --- | --- | --- |
| debian | `debian:13-slim` | Mandatory Debian-first tool/delivery checks |
| debian12 | `debian:12-slim` | Older Debian userspace |
| ubuntu | `ubuntu:24.04` | Ubuntu userspace |
| arch | `archlinux:base` | Rolling userspace, actual digest recorded |
| fedora | `registry.fedoraproject.org/fedora:44` | Fedora userspace |
| rocky | `rockylinux/rockylinux:9` | RHEL-derived userspace |
| rocky10 | `rockylinux/rockylinux:10` | RHEL-derived userspace |
| alpine | `alpine:3.23` | musl/minimal userspace |
| systemrescue | `systemrescue-13.03-amd64.iso` | Hash-verified extracted userspace; reduced fio scope |
| ubi8 | `registry.access.redhat.com/ubi8/ubi:8.10` | Reduced fio/ext4 scope; actual Python 3.9 route |
| ubi9 | `registry.access.redhat.com/ubi9/ubi:latest` | Reduced fio/ext4 scope; actual digest recorded |
| ubi10 | `registry.access.redhat.com/ubi10/ubi:latest` | Reduced fio/ext4 scope; actual digest recorded |

All 12 run their declared delivery/native-file/host checks, not the entire interpreter suite. Reduced-tool absence must be observed and labelled; mandatory remaining controls still execute.
Containers share the host kernel. Extracting SystemRescue into a container does not prove rescue boot, its kernel/drivers, firmware access or physical storage operation. UBI does not certify RHEL.
Root/system installation, boot/SELinux/device-stack behaviour and qualified rescue workflows need named disposable guests. Do not pass host block devices into userspace lanes.
Native aarch64, BSD/macOS/Windows exploration records exact host and surface. A refusal or help/version result is not storage-backend support.

Existing final-run commands below have supported flags. Paths are example receipt destinations; use distinct output directories for each actual interpreter/lane.

```sh
python3 -B tests/run_suite_08.py --report-json evidence/suite-3.12.json
python3 -B tools/qualify_software083.py --suite-report evidence/suite-3.12.json --output-json evidence/qualification-3.12.json
python3 -B tools/validate_cli08.py --output-dir evidence/cli-3.12
python3 -B tests/native_08/run_native_file_checks.py --output-dir evidence/native
python3 -B tools/profile_release083.py --output evidence/performance.json --baseline-ref v0.9.0-rc.4 --repeats 10 --apply-gates
python3 -B tools/stress_events_rc5.py --root . --output evidence/stress-events.json
python3 -B tools/verify_release08.py --root . --suite-report evidence/suite-3.12.json --output evidence/verification-3.12.json
python3 -B tools/build_formats.py --output-dir dist
bash tools/qualify_linux_image.sh debian dist evidence/linux-debian.json
```

CI runs native-file and paired-performance gates in its 3.12 lane. The Linux shell harness provisions images before offline execution; missing network/provisioning is an infrastructure result, not a runtime pass.
Run userspace qualification for every catalogue lane. Do not run the sample Debian line twelve times and label it twelve distributions.
Retain CI's expected artifact layout, then use its actual `assemble_validation.py --evidence-root ... --archive ... --commit ... --workflow-url ... --output ...` command.
Do not supply `--python` to select a convenient subset: if supplied, it must match the entire reviewed stable matrix.
Verify the archive and extracted source independently; all four formats, delivery manifest, validation receipt and checksums must identify the same candidate.

## 4. Cross-layer acceptance and negative controls

**Events/UX (FIO-14,20–21; FIX-08; R5-G1/G5/G9):** execute four display levels × five independent file levels for representative successful and held procedures: 40 baseline cases.
Add distinct early rejection, malformed configuration, helper document, interactive dialogue, cancellation, broken display and failed journal cases; choose further combinations where a different boundary is exercised.
Strict debug stdout is parseable JSONL; doctor/config JSON is exactly one document; human control stays separate. Human/debug complete projections retain identical material semantics and reconstruct exact stdout/stderr bytes once.
Check command start/terminal uniqueness, contiguous offsets, digests, EOF/incomplete closure, target epoch, original cause, stream identity and post-close delivery scope. Summary levels never claim complete raw evidence.
Live segment changes cover unchanged selection, none→recording, recording→none, human↔debug file projection, new destination, Back/cancel, failed old sync and unresolved actor. Earlier omitted history stays unavailable.
Existing `audit_baseline.py` is an investigative intake probe, not the independent final mode gate; convert/reconcile its findings with asserted candidate controls.

The screen-ID mapping is still a concrete gap at the audited baseline: all 82 `screens.csv` rows say planned, and runtime/capture do not consume stable Sxx IDs.
Bind each state to its exact prompt occurrence, target/decision context, semantic assertions and screenshot/buffer hashes; repeated labels must not identify the wrong screen.
Exercise 40/60/80/100/120/160 columns, keyboard/plain/dumb/NO_COLOR, resize, EOF and typeahead on representative layout/control boundaries; assert critical effects, target, warning and safe default at every applicable state.
Capture all required states; do not multiply every screen by every terminal/setting without a distinct risk. Inspect representative rendered images as well as machine assertions.

```sh
python3 -B tools/capture_startup.py --output evidence/gallery --case settings-output
python3 -B tools/capture_startup.py --baseline --output evidence/gallery-complete
python3 -B tools/capture_control_rc5.py --output docs/0.9.0/rc5/control-gallery
```

The control gallery is separate from the canonical startup manifest. Its six
actual disposable-fixture PTY sessions show native dd pause/resume, a paced
read stall and a continuing worker at 80 and 100 columns. Retain raw transcripts,
complete debug events, provisional progress, observed states and final file
identity/outcomes; regenerate after runtime or generator changes. These captures
do not establish block-device, firmware, power-loss or all-actor qualification.

`--case` is development-only; omit it for the complete gallery. The optional baseline is pinned historical 0.8.1, not the RC4 performance baseline.
Review/regenerate the canonical source-bound gallery before the final commit and final verification. A passing subset or screenshot total cannot establish all S01–S82 states.

| Boundary / register coverage | Required positive and negative oracle |
| --- | --- |
| Identity/effect: FIX-01,03,05,07; FIO-09,12 | Correct exact target/range succeeds; alias/reuse/layout/holder/mount/swap/namespace/ownership change blocks a new effect and invalidates stale review. |
| Inventory: R5-015–018; S12–S19,S56 | Adaptive→stock→kernel/custom routes settle before fallback; missing/trust/timeout/SIGINT/TERM/HUP/EOF/sink failure never consumes wizard input or starts work under unknown custody. |
| Fio recovery: FIX-02,04,06; FIO-01–09,14,19 | Genuine zero-I/O initialization rejection permits only the policy-approved identical read range; EIO, mixed causes, partial counts, malformed/truncated data, bad sink or live actor forbid fallback. |
| Writes/barriers: FIO-10–13,16 | Exact approved write, barrier and comparison remain distinct; missing writer/barrier/compare evidence leaves obligations open; no automatic ambiguous mutation replay. |
| Parser/provenance: FIX-04; FIO-14–15 | Fragmentation/non-UTF-8/control bytes remain attributable; duplicate fields, wrong types, stale/wrong-target sources and incomplete final frames cannot manufacture coverage. |
| Actor/finalizer: FIX-05–06; FIO-19 | One terminal observation or unresolved hold; pinned descriptors/lease retained until settlement; callback/cleanup failure preserves original cause and other eligible finalizers. |
| Tools/platform: FIO-03–08,15–18 | Actual missing/invalid/Fiona/BusyBox/unsupported engines have honest state and independent permitted work; no advertised-feature or version-only suitability claim. |
| Assessment/recovery: R5-010–014,022,027; inherited authority IDs | Display, export and exit use the same assessment; restore selections only; altered material settings require fresh review; no report or preference grants authority. |

Native regular-file acceptance currently comprises 61 checks using actual GNU dd, Flexible I/O Tester, mkfs.ext4/mke2fs/e2fsck, wipefs and blkdiscard; preserve the code-owned case identities, not only a count.
Use `--tool-root /absolute/reviewed/package/tree` only for an identified extracted native tool set. Record binary hashes/versions and actual asynchronous initialization outcomes.
Regular files prove command/range/parser behaviour on that host; file alignment, fsync and rejected file discard do not prove physical sectors, device barriers, controller behaviour, hotplug or power-loss durability.
FIO-05/10/11/22 are reviewed alternatives, not instructions to add writers/tools. Keep current defaults unless equivalent-work and authority evidence justify change. FIO-23/24 and FIX-11 retain external evidence obligations.

## 5. Delivery, stable readers and the 1.0 dry build

For FIX-09 exercise actual source ZIP, pyz, wheel and sdist-derived wheel: clean start, offline install, RC4→candidate upgrade, rollback, interrupted recover, downgrade/re-upgrade, relocation, status and uninstall.
Use isolated ordinary-account home/custom prefixes first; separately use disposable root guests for system scope, ownership, shell configuration and interrupted transactions. Preserve edited/unrelated files, logs/preferences and external companion bytes.
Include ambiguous/truncated ownership JSON, missing/truncated payload, unexpected destination, wrong modes/owner, symlink/path replacement and entrypoint omission. Read-only status must not repair or modify anything.
`docs/0.9.0/rc5/audit_delivery.py` accepts only pinned RC3/RC4 intake assets; it cannot certify RC5. Use current delivery tests and candidate-specific actual lifecycle receipts, adding a reusable current harness where coverage is missing.

The actual [local package rehearsal](receipts/stable-rehearsal-20261207.json) at `40cd378` passed 710 audit checks on isolated RC5/0.9.0/1.0.0 builds, including all four formats, real packaged recovery, defaults and ordinary-user lifecycle. Its original receipts retain two failed harness attempts. This closes that bounded rehearsal; it does not close the following final-source, system/guest/shell or stable acceptance requirements.

The audited stable reader defect is corrected at `c8c48ea`: explicit 0.9.0/1.0.0 pairs use the frozen settings semantics, with strict unknown/future/downgrade rejection and unchanged no-authority recovery. The focused tests exercise current code under patched version identifiers; retain them and execute actual separately built stable packages before treating migration as qualified. Preserve `/run/drivecheck` collision coordination.
Build 0.9.0 and later 1.0.0 in isolated disposable checkouts with their declared versions and separately bound receipts; do not rewrite a published RC/tag or reuse its byte identities.
For the 1.0 dry build verify unset logging becomes verbose while explicit CLI/preferences remain unchanged, migration is deliberate, all formats agree and no new native platform/effect is advertised.
`build_formats.py --expect-version VERSION` checks the declared version; it is not a version override. Do not publish the 1.0 rehearsal.
Hardware/OEM/operator requirements and permitted stable claims are defined in [stable acceptance](../STABLE-ACCEPTANCE.md). HP/HPE general workshop policy is already confirmed; the brand-only dd-write regression was corrected at d500212 with focused tests, and must retain exact-source qualification. It is not an external permission blocker. Actual target/effect approval and physical evidence remain separate.

## 6. Invalidation, final evidence and release decision

| Change after a receipt | Required action |
| --- | --- |
| Runtime, effect/authority, event/schema, settings or UI | Rerun affected focused controls; regenerate affected/canonical captures; freeze again and rerun the required final matrix. |
| Tests/fixtures/tools/lane policy | Rerun changed acceptance and dependent evidence; final assemblers must accept exact current input hashes, with no hand-edited receipt. |
| Installer/launcher/build/metadata | Repeat delivery/format/integrity/relocation and relevant user/system scope; rebuild assets and reassemble against current inputs. |
| Documentation/release notes only | Check examples/links/claims and package-source binding; existing runtime results stay historical to their source unless the verifier explicitly accepts unchanged bound inputs. |
| Compiler/interpreter/native binary/image/kernel | Repeat affected environment/capability/native controls and retain new identities; a mutable image tag is insufficient. |
| Physical firmware/controller/geometry/policy/work order | Reassess the affected hardware/authority evidence and fresh target admission; software receipts cannot substitute. |

For FIX-10 final evidence includes full per-method suite records, CLI buffers/expected results, 61 native case details, all declared lane receipts, reproducible artifacts, gallery manifests/buffers/images, paired performance and bounded stress.
Performance uses immutable RC4 `ab611498f3c0c3a3e660eca3ac373bc44a391170`, at least ten paired measured samples and existing absolute-plus-relative gates; report added evidence costs separately, never silently relax thresholds.
Stress retains exact event/raw-byte/closure accounting and 1k/10k/100k observation outcomes; distinguish bounded stream working memory from intentionally retained linear provenance.
Stop optional retesting once the risk or required gate is resolved. A concrete failure, invalidated input or previously uncovered required boundary justifies another run.
CI success remains useful while charter work is open. Publication additionally requires the release-readiness gate and [readiness record](RELEASE-READINESS.json); validate their enforcement and negative controls before claiming closure.
RC5 readiness requires R5-G1–G9; stable also requires G11's physical, operator, company, design and 1.0-readiness components. The publication guard must reject open, stale or mismatched readiness on `--publish` while preserving reviewable nonpublishing validation.
No check count, old receipt, simulated screenshot or passing container can clear an unimplemented requirement or external qualification gate.
