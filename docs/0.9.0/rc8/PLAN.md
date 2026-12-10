# RC8 — consolidated requirements, field corrections and release engineering

Recovered owner direction, 9–10 December 2026 AEDT. The original unpublished RC8 transcript and logging work was incorporated into RC7 before publication. This plan restores the remaining requirements and preserves that implemented behavior. It is a development specification, not an attestation that RC8 exists, has passed tests, or is authorized for publication.

## Immutable baseline and release boundary

- The published RC7 evaluation baseline is tag `v0.9.0-rc.7`, commit `002ef53ffe07167a6334713125ac702bafb2b03f`, on `release/disktest-0.9.0-rc.7`. Do not change its source, branch, tag, asset bytes, names, display labels, release notes or metadata. Preserve earlier releases including standalone Adaptive LSBLK 2.0.0. All subsequent changes belong to RC8 on dev.
- RC7 was published using a separate owner-directed evaluation workflow because the inherited qualification process had not completed. Package build, checksum validation and portable version checks passed; full qualification and independent physical/operator acceptance were not established. The latest completed dev verification before publication failed performance profiling and did not reach the corrected managed lifecycle check. Do not relabel failed, skipped or unexecuted tests.
- Dev is for development and prereleases; main is for stable releases only. RC8 is not authorized for release. No additional RC7 functionality is to be merged back into the published snapshot. Reconcile only the actual differences between the unpublished RC8 work and RC7; do not repeat the overhaul merely because its original version was RC8.
- Scope: Linux through 0.9 and 1.0, including supported interpreter/userspace and rescue environments within their tested bounds. Windows, macOS and BSD are later work, not RC8 requirements.

## R8-01 — Release identity, labels and distribution

Release title: `DiskTest 0.9.0 RC 8`. Tag: `v0.9.0-rc.8`. Prerelease, not the stable latest release. No duplicate release-title heading in the body. Use natural Markdown paragraphs, not terminal hard wraps.

| Actual asset filename | GitHub display label |
| --- | --- |
| DiskTest-0.9.0-rc.8-python.zip | DiskTest 0.9.0 RC 8 (installable) |
| DiskTest-0.9.0-rc.8.pyz | DiskTest 0.9.0 RC 8 (portable) |
| disktest-0.9.0rc8-py3-none-any.whl | DiskTest 0.9.0 RC 8 (wheel) |
| disktest-0.9.0rc8.tar.gz | DiskTest 0.9.0 RC 8 (source) |
| DELIVERY_MANIFEST.json | DiskTest 0.9.0 RC 8 (manifest) |
| SHA256SUMS | DiskTest 0.9.0 RC 8 (checksums) |
| VALIDATION.json | DiskTest 0.9.0 RC 8 (validation) |

These are display labels, not names to give the actual files. Preserve extensions, packaging conventions and valid distribution names. Use (source), not (source distribution). Do not attach a purported passing validation receipt unless actual evidence supports it. RC7 has six assets, all with empty labels, and no completed validation attachment. Leave that release alone.

The standard `tools/publish_release.py` already constructs the title and seven label roles for the transcript-era releases. The special RC7 publication-only workflow did not use that logic. Reuse a single publication metadata authority for all future authorized RCs; test the exact title, tag, asset set, role labels, file names, byte sizes, digests, checksum contents and actual download/installation paths. Independent public verification must assert labels and title rather than merely collecting them. Add negative tests for missing/swapped labels, renamed extensions, missing receipts, stale commits and misleading qualification claims. Preserve earlier releases as they actually were; do not retrofit their labels or pretend RC7 has seven assets.

Release notes: brief change summary, clear comparison table of installable/portable/wheel/source use, actual commands and examples, installation and operational side effects, benefits and trade-offs, supported scope, measured results and open limitations. Version-neutral product README; detailed current roadmap, operator guide, installation instructions and contributor guidance consistent with the shipped code. No internal RC diary in the README.

## R8-02 — Operator-oriented transcript hierarchy (retained from the original RC8 plan)

| Mode | Permanent screen/file content |
| --- | --- |
| None | No routine output; indispensable interactive safety controls remain available on the control terminal. No operator file if recording is None; mandatory private Debug remains. |
| Concise | RC7 Normal's procedure timeline: identity, safety, reviewed plan, each stage and progress, findings, verified coverage, Result / Why / Next. No routine executed-command echo. |
| Normal | Concise plus actual commands and the directly observed results relevant to disk diagnostics. State-changing actions, principal I/O and persistence barriers are visible on attempted launch and retain failures, not just successes. Selected successful disk reports retain native text or decoded result fields. Repetitive polling, host/tool discovery and non-material compatibility failures do not flood this mode. Required findings, unresolved work, and safety warnings are never hidden. |
| Verbose | Every attempted native command and human-readable observed result, including ancillary queries, failures, polling and additional disk diagnostic context. Structured data becomes labelled rows, not JSON envelopes, base64, internal event dumps, repetitive provenance or implementation chatter. Explicit truncation or non-text/invalid response notices refer to Debug. |
| Debug | Complete chronological JSONL events, exact argv and native byte chunks, stream closure/hash, input, provenance, internal decisions and custody. This is the byte-exact engineering record; it is not a human-readable command transcript. |

## Design

A single ordered EventStream owns command lifecycle and raw evidence. A bounded semantic transcript projection streams complete native text lines once in Verbose and assembles structured native streams into bounded results before choosing the human representation; both the terminal and journal consume the same projected text. The terminal alone applies semantic color, bold/dim weight, width and transient progress/control rendering. Equal-level plain unattended human output and recording must remain byte-identical. Append history retains every live progress observation; display history retains the actual settled terminal lines. All files append only; the mandatory internal Debug is always complete. The complete Debug stream must independently replay to the same human projection. A display policy cannot change command admission, native parsing, coverage or verdict.

The command selection rule is driven by code-owned effect and purpose, not a textual guess at whether a command was successful. Normal includes state-changing attempts, principal transfers and barriers; selected disk reports become visible on completed relevant observations, with material failures retained. Recovered optional probes remain accessible in Verbose and Debug. SMART uses the native text embedded in its already captured JSON; fio uses the observed job statistics and visibly distinguishes progress from final results. Generic structured results get labelled fields and tabular/record rows. Unknown/malformed or truncated data is explicitly identified, never portrayed as successful evidence. Suppress duplicate journal path/footer prose while retaining the independently verified post-close acknowledgement.

Retain the previously approved color-preserving output, not a new appearance overhaul. Normal commands are dim/gray, material errors and safety warnings visible. Remove gratuitous stdout: prefixes, repeated synthetic markers (retain clear synthetic identification), duplicate target/result/path footers, unnecessary internal counters and implementation jargon. Concise includes intermediate progress, not only the beginning and end. Meaningful labels survive no-color, redirected input and ordinary line mode. Human logs contain no terminal escapes. Do not impose a universal hard 100-column cap on the terminal; adapt to real width and preserve complete identifiers/commands. Test 40/60/80/100/120 columns, larger widths, resize, long identifiers, tree layout, ANSI/color/no-color, keyboard and line-mode controls. Public Markdown is one logical paragraph per physical line. Retain separate raw Debug evidence and selectable-text color console previews generated from actual captures, not invented examples.

## R8-03 — Logging and operator controls

- Normal screen and Verbose human log are defaults; None/Concise/Normal/Verbose/Debug selectable independently. Human log None must not disable the mandatory private Debug journal for operational invocations. The default private location is the existing state directory (normally the verified home under .local/state/disktest/logs; applicable XDG state rules preserved).
- Human log default is the verified invoking operator home, even when elevated. Name `~/ORDER_BRAND_MODEL_SERIAL.log.txt` with the existing order_ref field (ordinary work orders such as QO plus six digits), confirmed brand, model and serial; retain exact original identity internally, safely encode filename components, handle missing identity and repeat runs without clobbering. Preserve unique filenames for parallel drives and separate target-change segments. No arbitrary internal number as the primary name.
- Default append history retains intermediate progress. Optional display history retains settled logical screen lines, not a rewritten log file. Private Debug always retains the full ordered event stream. Use common rendering/projection and independently selected destinations, not duplicated procedure/formatting logic.
- Preserve collision-safe creation, verified owner and permissions, safe backing volume, bounded startup prelude, close/failure handling, independently owned sessions and meaningful evidence on interruption. Configuration-only helpers should not access drives or load unnecessary runtime dependencies.
- Keep one meaningful affirmative approval per consequential admissible change, default No for consequential binary prompts, distinct Quit confirmation, Enter-to-continue for optional pauses, no repeated authorization for already approved equivalent actions. Review materially changed scope. Preserve Ctrl+C, cancel/skip/quit distinction and no premature conclusion that firmware or lower-layer workers have settled.

RC7 source contains these mechanisms (events.py, journal_setup.py, settings.py, models.py); their presence does not establish every edge case. Verify against RC7 and actual field feedback rather than rewriting them unnecessarily.

## R8-04 — Native inventory and independent products

Use the installed trusted util-linux lsblk directly for the advisory table, with explicit relevant columns chosen for 40/60/80/100/120-column thresholds. Use the richest fitting profile, native supported-column negotiation and bounded fallback; verify long models/serials, trees, mountpoints, narrow/resized and redirected terminals, and avoid redundant inventory dumps. Proposed recovered profiles:

| Width | Columns |
| --- | --- |
| 40 | NAME SIZE RO MOUNTPOINT |
| 60 | NAME SIZE SERIAL RO MOUNTPOINT |
| 80 | NAME SIZE MODEL SERIAL RO MOUNTPOINT |
| 100 | NAME SIZE TYPE MODEL SERIAL TRAN RO MOUNTPOINT |
| 120+ | NAME SIZE TYPE MODEL SERIAL TRAN RO LOG-SEC PHY-SEC MOUNTPOINTS |

Prefer identifying the disk and its current use; optional columns may be removed in a declared order to fit and complete details must be accessible at selection. Inventory is advisory only; authoritative target identity, capacity, current use, holders and geometry are independently bound before effects. Start inventory, help and available read-only/plan operations unprivileged; only elevate when required, and never silently waive a required check.

RC7 uses native Auto and retains explicit legacy Adaptive/custom-provider paths. Finish separation of Adaptive LSBLK from DiskTest packaging, installer, launcher, tests, docs and repo runtime dependencies where safe. Inventory old installer ownership before deletion. Do not uninstall, upgrade, alter, or remove the separately installed standalone Adaptive LSBLK 2.0.0 or operator aliases/configuration; preserve its published release and historical records.

## R8-05 — Preserve procedure, recovery and verdict contracts

- Generic versus specialist is an evidence-based distinction. HP/HPE ordinary drives are generic, with full logical read by default rather than a categorical write ban; applicable sample/layout writes and explicitly reviewed full zeroing remain ordinary capabilities. Ordinary SSD/NVMe uses the applicable read-centered procedure; no unnecessary full-device writes. Specialist EMC/3PAR/Sun retains strict write restrictions and safe read/information routes; a historical storage-system association alone is not dispositive. Respect actual endpoint, active use, ownership, sector/protection format and work order independently.
- RC7 later geometry direction permits supported ordinary logical lengths divisible by 512 only with verified capacity, alignment, PI/protection, endpoint and backend support; do not silently format or convert specialized disks. Unsupported combinations retain safe information/STOP. Preserve no automatic PI/encryption/format changes.
- Keep evidence-driven question-scoped recovery: zero, one, two or many admissible alternatives; no arbitrary two-distinct-action cap. Distinguish retries of an identical command from different useful alternatives. Reuse settled observations first, track observation state, deadlines and explicit Auto/Ask/Stop policy; don't repeat work that cannot resolve the missing fact. Fresh target/custody/effect checks always apply.
- Preserve exact accepted checkpoint coverage and bounded replay within one approved invocation (up to 1 GiB read/compare and 64 MiB deterministic zero-write overlap where applicable). No double counted coverage, unproved in-flight credit, cross-process write authority or automatic destructive resume. Settings recovery restores selections only and requires fresh approval. Skip, Quit, replaced target, outstanding actor, mixed faults and failed persistence barriers remain distinct.
- Preserve fast SCSI short-test freshness by ordered history insertion/rotation, including same-hour duplicates; idle alone, unchanged full history, wrong-kind entries and ambiguous results do not establish completion. Preserve original errors during fallback and targeted diagnosis; stop further writes once fault is confirmed. Differentiate media, path, controller, compatibility and access causes; no false PASS or false device FAIL from unrelated or mixed evidence.
- One derived public verdict: PASS, FAIL, STOP or HOLD. No TRANSFER verdict; STOP may retain permitted diagnostics/reads and routes the operator. HOLD is genuinely unresolved evidence after eligible alternatives, with actionable next step. Result / Why / Next and exit status derive from the same assessment. A target-free cancellation/invalid invocation is not a disk verdict. Separate actual host read/write, firmware activity, persistence and coverage; temperature off mode is observation-only, while independently reported firmware faults still matter.

RC7 contains question-scoped recovery, public verdict enum and the relevant procedure architecture. Retain these requirements and verify field behavior; prioritize actual defects over another architectural rewrite.

## R8-06 — Testing and field evidence

- First reconcile every known field report, original workshop corpus and RC7 logs; add anonymized chronological fixtures for safe/unsafe, generic/specialist, passing/failing/STOP/HOLD, multiple geometries and identity/path ambiguity. Keep actual observations, synthetic variants and missing data separate. The earlier Dell same-hour duplicate SCSI case, prior storage-array member vs detached drive, zero-capacity/wrong-target reports, PI and unusual sector cases, mixed I/O and access failures, and split NVMe coverage remain useful cases.
- Preserve exact-scope tests for all supported interpreter/userland lanes, CLI scenarios, native disposable regular-file tests, firmware actor/cancellation/custody, package builds and installed/portable/wheel/source delivery. Check administrator and ordinary-user isolated lifecycle: install, upgrade, status, config template, rollback, downgrade, idempotent reinstall, uninstall and ownership preservation.
- Complete the current managed-lifecycle test and extracted-package qualification; RC7's schema-3 assertion correction was committed but the subsequent Verify run failed earlier at performance profiling. Retain earlier failures and actual execution evidence. Do not fabricate screen coverage, physical qualification or gate approvals.
- Retain real console/log/PTY capture and independent Debug replay. Cross-test all 25 combinations of display/optional-log modes, append/display history, actual bytes and terminal-cell behavior, structured/malformed/native responses, optional and material failed commands, startup, selection, changed target and final results.
- Eight independently owned targets: concurrent first-run/log creation, aliases for same device, shared controller failure, isolated cancellations/exit status, actual coverage, active firmware actors and unique journals. Physical bench concurrency, controllers, firmware, persistence, booted rescue systems and operator/work-order acceptance remain separate from simulation. Use a supervised disposable-media rehearsal before valuable or destructive workloads. Record real outcomes and next actions; a disk that legitimately fails can validate the software.

## R8-07 — Efficiency and maintainability

Collect wall time, CPU time, peak RSS, native command counts/repeated work, journal/retained state size and available I/O metrics alongside existing correctness/edge-case tests. Compare equivalent operations with frozen RC7. Use controlled repeat benchmarks where needed for noise and attribution, rather than repeatedly running a single synthetic startup budget. RC7's measured 0.221 s restricted-OEM regression against RC4 was a specific accepted finding; later hosted profiling also failed. It is not evidence of physical throughput loss. Preserve raw results and do not carry forward the RC7-specific exception as RC8 policy.

Investigate repeated encoding/decoding and IPC, repeated observation processing/defensive copies, module loading, formatting, journal buffering and observation-ledger growth; inspect execution_flow.py and command_runner.py ownership and unnecessary repeated investigation. Reduce redundant work and code only where behavior and maintainability improve. Merely splitting files, deleting tests, weakening safety checks, losing evidence or imposing arbitrary line-count/performance targets is not progress. Prefer demonstrated field/correctness defects and avoid unnecessary whole-disk I/O. Keep journal durability and valid containment/cancellation intact. Set hard limits only against a defined operational need; do not block RC8 for a trivial noisy benchmark without assessed impact.

## R8-08 — Simplify validation and publication without falsifying evidence

Use one source of truth for requirements, test outcomes, release metadata and qualification evidence. Reuse automated receipts for actual automated gates; retain explicit review for what cannot be established automatically. Remove redundant manually reconstructed registers, re-running unrelated checks and obsolete golden-text coupling where equivalent coverage is preserved. Keep historical evidence separate, retain independent review of safety and scope, and never mark missing evidence passed. Preserve exact-source packaging/checksums, public download verification, asset labels and correct versioning. Document which conditions are mandatory for a field candidate versus stable acceptance. Do not silently reuse the emergency RC7 publication workflow as the ordinary path. No RC8 release without explicit authorization.

## Execution order and open status

1. Preserve RC7 as the field baseline; reconcile RC8 requirements and actual implementation before changing functionality.
2. Address real field defects and remaining failed/incomplete tests; add regression evidence before repair.
3. Consolidate presentation, native inventory, source ownership, documentation and release engineering with measured evidence. Do not reinvent approved RC7 behavior.
4. Integrate efficiency measurement into tests, investigate demonstrated bottlenecks and validate changes against RC7.
5. Rehearse exact release package, labels and actual downloads with honest qualification; review real color console previews and logs. Wait for explicit owner authorization before RC8 publication.
6. Stable 0.9 only after applicable physical/operator/company/design acceptance and integration into main; 1.0 is a mature Linux foundation. Later platforms are outside this candidate.

## Recovered sources

- Original RC7 workshop plan dated 9 December 2026 (including asset label contract, native inventory profiles, procedure/recovery and historical corpus).
- Original RC8 operator-oriented transcript plan (preserved above), RC7 plan and procedure ownership: [PLAN](../rc7/PLAN.md), [TEXT-AND-PROCEDURE](../rc7/TEXT-AND-PROCEDURE.md), [PERFORMANCE-SCOPE](../rc7/PERFORMANCE-SCOPE.md).
- Owner directions 9–10 December on mode hierarchy, terminal styling, log defaults/name/history, merging prior RC8 into RC7, freezing RC7, deferring all further work, and integrated correctness/performance testing.
- [RC7 public release](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.7), [publication workflow](https://github.com/Julesc013/disktest/actions/runs/48452005504), [preceding Verify run](https://github.com/Julesc013/disktest/actions/runs/48449520162).

The recovered discussion and plan are not a complete verbatim export of the earlier chat. Implementation status must be checked against the current source and executed evidence, not inferred from this plan or prior assistant claims.
