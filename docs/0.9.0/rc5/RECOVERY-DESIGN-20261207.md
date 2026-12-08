# RC5 recovery design review — 7 December 2026 (AEDT)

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

**Decision:** planning checkpoint only. Do not publish, merge main, seal release readiness, operate a physical drive, or restart already completed corrections. Stable 0.9 is the intended 1.0-quality foundation, not an automatic consequence of RC5. The existing [completion plan](COMPLETION-PLAN.md), [86-row register](completion-register.csv), [adaptive procedure decisions](ADAPTIVE-PROCEDURE-DECISIONS.md), [test plan](TEST-PLAN.md), [screen map](SCREEN-COVERAGE-STATUS.md), and [stable acceptance protocol](../STABLE-ACCEPTANCE.md) remain authoritative. This is a prioritized recovery and design overlay, not a competing backlog.

## 1. Exact intake and revised verdict

Repository inspection at 17:15 AEDT on 7 December:
- dev: `55be28fde24ede04796ac47a7b14cb325bec7f92`; main: `bb5dda89f516231fb27edff3dd56f7c3e63a52c2`.
- Latest stable: [v0.8.5](https://github.com/Julesc013/disktest/releases/tag/v0.8.5); latest published candidate: [v0.9.0-rc.4](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.4). RC5 version exists on dev, not as a published release.
- [120d3a1 Verify](https://github.com/Julesc013/disktest/actions/runs/47719895705) passed on its own source. It is not a pass on 55be28f.
- [47720718720](https://github.com/Julesc013/disktest/actions/runs/47720718720) failed: eight Python jobs failed public-source/package verification, Python 3.13.18 failed its offline suite. Twelve Linux userspaces passed; complete release evidence skipped.
- [47720723786](https://github.com/Julesc013/disktest/actions/runs/47720723786) failed: all nine Python jobs failed public-source/package verification. All twelve userspaces passed, complete release evidence skipped.
- [Publication preflight](https://github.com/Julesc013/disktest/actions/runs/47720718740) passed; it is not release authorization.
- [Replacement gallery run](https://github.com/Julesc013/disktest/actions/runs/47720785851) passed and committed captures at [44178ac](https://github.com/Julesc013/disktest/commit/44178ac4cb9e893eaa15c0e3cde083b37407cf38), one commit ahead of 55be28f on capture/disktest-rc5-55be28fde24e, not integrated into dev. Its two manifests report a common runtime tree digest, 78 startup cases and six control cases. A successful generator/verification run is not visual inspection or complete screen-map coverage.
- The readiness register still has nine open gates and a null input fingerprint. Original local handoff reports 2,051 methods, zero errors/failures, fourteen native-fio prerequisite skips; 43 CLI and eleven stress cases passed. Those local claims are carried from the handoff, not rerun in this planning session.
- Register snapshot: 1 intake-recorded, 9 implemented-focused, 59 implemented-partial, 5 planned, 6 conditional, 6 external-open. These are overlapping acceptance rows, NOT a percent-complete metric. Do not equate this with 59 defects or features.

### P0: two newly diagnosed recovery blockers

| Observation | Diagnosis and next change | Acceptance |
|---|---|---|
| [3.13 job, first run](https://github.com/Julesc013/disktest/actions/runs/47720718720/job/146307568581) | The actual failing method is test_boundary_control_reports_continuing_worker_without_claiming_pause, tests/test_rc5_pause_status.py:66; int(session.counter.read_text()) read an empty string. The shared fake worker in tests/test_runner_07.py repeatedly writes the counter using Path.write_text. Inference: truncate/write/read interleaving, not established runtime failure. | Publish complete counter snapshots atomically in the fixture (same-directory temp and replace); observe a valid initial sample under a bounded wait. Preserve assertions for genuine progress while controls open, no false suspension, exact attempt, lock ownership, pause accounting and terminal result. Repeat across loaded interpreter lanes. No arbitrary sleeps, catch-and-pass, weakened assertion or runtime change to mask a test race. |
| [3.12 job, second run](https://github.com/Julesc013/disktest/actions/runs/47720723786/job/146307604358) | AssertionError: Receipt does not bind the complete current runtime source tree. All nine jobs reached this failed verification stage on the second run. The separate capture run passed on the intended runtime; inspect actual manifest/frames and compare branch diff before integrating. | Validate every source-bound receipt and both galleries against the actual prospective tree; regenerate any invalidated inputs, keep source and generator identity checks intact. Distinguish capture-only commit from runtime change. Rerun relevant source/package checks and then freeze only after M1–M5. |

Do not keep cycling expensive full CI after each small change. First repair and repeatedly exercise the fixture, review the available capture commit, then validate the affected contracts. Neither known failure is a reason to relax the package verifier. The previous failing logs remain evidence. See [machine-readable intake](receipts/recovery-design-20261207.json).

## 2. What has actually converged

| Contract | State | Required remaining work |
|---|---|---|
| Ordinary HP/HPE HDD | Corrected runtime, common procedure defaults full read; selected/required zero remains ordinary gated work | Final exact-source qualification; not wholly read-only |
| EMC/DGC, Sun, 3PAR | Corrected runtime caps preservation to baseline/read/post, no writes/test starts/detach; intended-system acceptance outstanding | Reviewed classification/editor and physical evidence |
| Geometry | Contradictory SMART block counts rejected; native observations retained | Structured READ CAPACITY(16) interpretation including PI and capacity provenance; bounded unavailable/zero-capacity classification |
| Explicit self-test obligation | Corrected request origin and missing-requirement result; optional default may be skipped | M1 unify selection/origin and recovery coverage |
| Progress/control | Retained last measured progress, truthful observed suspension/continuing/leader-exited state, attempt/log identity | All-actor status, stale/repeated interruption and UI acceptance, P0 fixture race |
| F01–F04/F19 | Focused fixes already landed; F19 strict diagnostic+JSON parser visible | Broader capture and backend contract; don't reimplement the same fixes |
| Logging | Shared event stream, display and file rendering; 0.9 debug, 1.0 verbose defaults | Complete event producer inventory, sink transition and semantic parity acceptance |
| Startup | Actual auto path selects stock for interactive human wizard without target, otherwise none; stock/kernel/none present | Adaptive/custom common supervision, settings editor, provider trust, consistency across launches |
| Delivery | Four formats and installer; actual prior 710-check three-version ordinary-user rehearsal | System/guest/shell/interrupt cases and distinct frozen-source rehearsal |
| Stable readers/workflow | Explicit stable version pairs and version-owner path filter fixed | Public-contract freeze, exact-source release verification and G11 |
| UI coverage | All 82 states, 22 settings, 14 operations mapped; 172 inherited requirement mappings exist | Executed semantic coverage, not just case/PNG counts |
| Physical/operator | Not run | Named bench, controller/firmware and authorized targets, actual pilot |

## 3. Target architecture: fewer owners, not fewer safeguards

Observed from the immutable tree: 49 Python files under disktest_core, 1,100,448 bytes in those files. The Config dataclass now has 85 declared fields. EffectiveOperationSettings still inherits/copies Config. execution_flow.py is 130,080 bytes, command_runner.py 89,009, disk_health.py 76,626, terminal_ui.py 62,480, linux_discovery.py 59,208 and operator_review.py 59,192. These are sizing indicators, not a measurement of quality or semantic duplication.

Design roles (names illustrative, extend existing owners rather than making a parallel framework):

| Owner | Inputs and outputs | Constraint |
|---|---|---|
| settings / cli_schema / requests | Definitions, parsed explicit selections, preference origins, defaults; validated request | No live authority, no discovered facts; one metadata source for CLI/menu/help/config/recovery |
| linux_discovery / disk_health | Native observations, normalized target and capability facts including source and epoch | Contradictions remain facts; not authorization |
| policy_rules / plan_model / admission | Eligibility, unmet requirements, approved effect/range proposal, immutable plan binding | Review and independent boundary check remain separate; changing material plan revokes approval |
| execution_flow / recovery_control | Explicit phase transitions and bounded independent continuation | No duplicate backend planner; no inherited coverage or outstanding-worker authority |
| command_runner / process_supervision | Attempt lifecycle, output custody, observed actor state and settlement | One attempt ID; terminal or unresolved outcome; no replacement until settled |
| events / journal / log_backing | Immutable event and raw stream records, protected independent sinks | No duplicated lifecycle or silent history reconstruction |
| terminal_ui / operator_review / reporting | Projections and operator decisions | No separate procedure logic; do not infer PASS from screen words |

M1 migration: inventory every Config consumer before splitting. Introduce narrow immutable/request/observed/plan/approval views at existing boundaries. Move one field group at a time, preserving independent validators and explicit preferences. Retire the compatibility view only after all consumers are migrated. Remove obsolete aliases only after proving no supported external reader or actual consumer uses them. Retain intentionally independent effect/completion checks, historical receipts and cross-version locks. Do not move everything into a data-driven executable policy language.

M3 migration: keep Runner as coordinator, extract lifecycle, status snapshot and presentation responsibilities in tested slices; split execution phase functions only where one owner retains custody, cleanup and result. Use indexed evidence and bounded live projections. Distinguish capture size from retained requested evidence. Do not iterate complete histories for every status tick. Measure wall time, peak RSS, journal bytes, event count and exact reconstruction; preserve earlier paired budgets. Avoid a wholesale second rewrite or line-count objective.

## 4. Procedure contract and classification

A binary generic/specialist handling decision is useful, but not sufficient as a full taxonomy. Independently record observed identity/classification, local data-path capability, requested work-order effects, ownership/use, geometry/PI/security, and proven health/evidence. Unknown is not generic by default. A read-capable specialist is not a locally qualified generic disk. A generic disk can be technically blocked or actively owned.

| Handling | Default allowed procedure after independent gates | Result boundary |
|---|---|---|
| Ordinary non-HP HDD | Applicable common procedure; current admitted full-zero default, separate readback only if selected/required | Write/persistence is not read or compare |
| HP/HPE ordinary HDD | Same applicable common procedure, full logical read default; explicitly selected/required zero ordinary gated | Common metadata/sample operations can write |
| Generic SSD | Applicable samples, full logical read, cleanup; optional final discard off by default | Discard != zero, comparison or sanitization |
| Generic preservation selection | Proposed one-action plan: observation/read/post only; no mutation, test start or detach | Keep unmet original obligations visible |
| Specialist EMC/DGC, Sun, 3PAR | Existing preserved baseline/read/post cap when local geometry/path established; no writes | Intended-system handoff, never local full acceptance |
| Uncertain geometry/PI/identity, 0 B, incompatible format | Inventory and bounded nonmutating evidence; qualified read only if all necessary facts establish usable range | Missing or conflicting capacity is not zero-length success |
| Active/system/unknown use, unresolved ownership | Hard hold for workload; explain diagnosis and escalation | No repeated confirmation or brand preference bypass |

Reclassification must preserve the measured identity and original restrictions, review independent part evidence and target-specific authorization, regenerate/review the new plan, and bind only to that session and exact target. It must not be a globally remembered exception or a way to disregard active use, unsafe geometry, PI/security, or unresolved worker/evidence state. Restricting effects never erases required evidence. Preserve all original observations; an uncertain override is a hold. See adaptive decisions for detailed workflow and permitted scope.

Geometry design: treat logical data bytes, physical bytes, protection information, kernel-reported size, native last LBA/block count and sector-size source as distinct. Add a structured READ CAPACITY(16) parser for completeness/contradictions and optional PI fields, no format changes. Reject impossible arithmetic and unsupported/unknown host geometry; never infer 512 B from a rejected native format. Scope supported block sizes to actual backend and tested host constraints, not arbitrary powers of two. Maintain received formats; no reinterpretation of protected native blocks as normal data.

## 5. Fio and graceful degradation

Current code owns read selection in plan_model/command_builders and execution_flow.dd_read; the latter dispatches both fio and dd despite its historical name. Rename only when migration improves clarity. Current full read calls that path, not a dedicated fio-only reader. F19 parser accepts one recognized init diagnostic followed by strict complete JSON; it also retains an older recognized stderr-only path. Audit that older path against the same pre-transfer/custody evidence contract rather than silently treating absence of counters as equivalent to exact structured zero I/O. Preserve valid qualified compatibility, reject uncertain transfer.

| Operation | Preferred direction for RC5 | Explicitly not equivalent |
|---|---|---|
| Full logical SSD read | Existing qualified fio route, dd as independently qualified equivalent if available in planning | Buffered read vs direct evidence |
| Full logical HDD/preservation read | Retain existing default (dd) for RC5; fio as qualified alternative; evaluate fio-first on representative bench and budget | Different range, effects, exact read count |
| Front/tail write and compare | fio verified sample | Bare dd write/read without comparison |
| Whole zero write | Existing dd writer + barriers | fio read; discard |
| Whole zero comparison | Existing fio compare contract when requested/required | A successful full read alone |
| Health/self-test, capacity/PI, flush | smartctl, nvme-cli, sg3_utils and applicable ATA tools for their distinct protocol contracts | A host read cannot substitute for a required firmware test or barrier |
| Discovery/layout | lsblk, kernel, udev, existing partition utilities | Advisory listing is not authorization |

Define backend choices as automatic, preferred (record eligible alternative), strict (no substitution). Engine and tool advertisement is not usable host capability. Require original effect, range, alignment, directness, persistence/compare obligations, exact completion and provenance. If capability rejected before work, use only eligible settled alternatives through ordinary revalidation. Mixed failures, uncertain partial operations, unresolved workers, genuine media/transport errors, missing identity evidence and unavailable safety prerequisites are not compatibility successes. Keep original failure with scoped resolution or unmet requirement. No generic arbitrary command fallback; new tools must earn their own contract. Fio-first HDD preference, new zero writer, ddrescue workflows and benchmark extensions remain conditional, not blockers.

## 6. UX, recording and delivery decisions

| Display / file level | Contract |
|---|---|
| None (file only) | No activity file; do not claim a retained transcript |
| Concise | Essential decision, target, effects, progress, limits and conclusion; compact nonduplicated human projection |
| Normal | Default human workflow, explanations, outcome and key evidence; summary |
| Verbose | Complete human-readable transcript within capture/session/segment contract; exact arguments, reversible native bytes and decisions |
| Debug | Complete structured JSONL capture within same contract; stdout machine stream remains valid from early failure to terminal event |

Operational logging default Debug in 0.9, Verbose in 1.0, explicit choices win. Pure help/version side-effect-free. Inspect helper, doctor, config and simulation invocation treatment explicitly: preserve machine-document stdout and declare whether record requested or applicable; do not claim every invocation has a file. Define complete material event types, ID/sequence/target/attempt relationships and raw stream offsets/termination; compare verbose reconstruction and debug against canonical events (not raw line counts). Machine-document helpers must emit only their promised document or documented error channel. Test the 4 × 5 level combinations for terminal/nonterminal, explicit path, invalid invocation, interrupted work and sink failures. Segment changes do not reconstruct omitted past; record exact bounds and state. Full evidence cannot be silently truncated to meet memory goals; report limits and stop safely where audit custody fails.

Target screen: no default device path. Show whole-disk identity, current capacity, media, protocol, active-use and layout separately. A detected inactive partition needs explicit effects disclosure, not blanket hard refusal. Active/system/unknown ownership remains a hard workload hold. Preview actual effective plan and unmet work, defaults/selection origins, estimated time only if evidence supports it, exact commands on demand. Back 0 with normal safe navigation; deliberate default-No for changed effects/quit; repeated Ctrl+C refreshes controls. Show attempt/target, all known native/local/firmware/journal actors, last measured progress, age, elapsed/deadline, current observed state and recording destination, not invented hardware quiescence. Distinguish a stopped process from in-flight controller work.

Inventory: complete auto Adaptive → stock → kernel, explicit none/custom and provider preference, configurable 5 seconds per route, at most three tries and separate bounded settlement. Do not run untrusted custom executables under elevation; preserve literal arguments, closed stdin and qualified common process custody. Advisory only. No human prelude on machine stdout, help/version or explicit noninteractive target routes except explicitly requested compatible mode. Preserve standalone Adaptive LSBLK unchanged.

Delivery: source folder launcher, executable Python zipapp, wheel, sdist (same Python application, not independently compiled native binary); managed user default, system/custom/portable with preview, clear command/PATH and interpreter/native prerequisites; offline relocation and installation status. Test real artifact bytes, undo/failure paths, preservation of unrelated edits, wheel venvs, shell Bash/Zsh, isolated system guest. Debian 12/13 mandatory; retain actual nine interpreter and twelve userspace lane declarations. Booted SystemRescue and actual RHEL/SELinux, non-x86 hardware and native BSD/macOS are limited/conditional claims, not implied by named container lanes. Linux full operations through 1.0; Windows/macOS/BSD native backends 2.0 investigations. No native deb/rpm/repository promise without lifecycle proof.

## 7. Fixtures and evidence expansion

Existing source-bound matrix and simulator are not replaced: 57 fabricated discovery cases and 28 fio rejection cases in the current matrix (historical intake was 15 fio cases), 43 CLI scenarios, sanitized historical projections/replays. Review current cases and add only uncovered equivalence classes. The supplemental [fixture design](RECOVERY-FIXTURE-DESIGN.csv) is a set of proposed coverage obligations, not passing fixtures. Build synthetic sys/proc snapshots, captured sanitized tool responses and deterministic fake processes through existing test seams; disposable regular files for native effect/range controls. No real devices, customer work orders or serials in fixtures. Separate observation, allowed operations, required operations, actual evidence, disposition and lifecycle outcomes. Each positive control has a near-negative sibling (one fact inverted). Prefer single-axis then selected cross-axis cases and seeded deterministic generated arithmetic/parser boundaries; not a combinatorial explosion. Retain named minimized regression when a generated case fails. Physical template stays not_run until an actual approved observation.

## 8. Implementation order and finish criteria

1. P0 (above): repair fixture publication/read race, inspect capture branch and its source binding, preserve logs. Focused repeat/negative control; capture import or regeneration as appropriate. Update exact recovery checkpoint.
2. M1: canonical settings and origins; split authority/views; explicit capability selection; reviewed preservation/reclassification and READ CAPACITY(16) evidence. Prove no change to accepted HP/HPE/specialist/effect semantics, no silent missing obligation. Preserve completed migration and package rehearsal, repeat on final bytes.
3. M2: shared inventory provider lifecycle, safe preference and UI, late target/layout warning and revalidation. Test settled/unsettled timeout, malformed result, explicit none/custom, machine streams and real helper process control.
4. M3: finish attempt and all-actor event/status, journal transition, exact capture, backend capability and evidence contract. Add focused regression and independent effect checks, then paired profile/stress. Do not reimplement F01–F04 or F19.
5. M4: turn existing screen map into executable associations (screen ID, setting/step, case, actual frame, semantic predicate, source/generator hash). Reconcile 172 inherited requirement dispositions; inspect narrow/plain and actual state transitions. Tutorial supports self-explanatory flow, not replacement for it.
6. M5: actual four-format lifecycle and remaining system/shell/guest qualification, declare reduced environments honestly. Use existing scripts and actual supported interpreters; no direct disk tests here.
7. M6: freeze candidate, generate actual required captures, run complete declared matrix with exact inputs and no missing required tests, review all G1–G9. Review tracked-input fingerprint and gate evidence, seal only with actual review; qualify final commit. If a change invalidates a gate rerun affected checks, never weaken checker.
8. M7: immutable RC5 prerelease from exact candidate branch, seven assets, download checksums/rebuild and safe extracted smoke tests. Keep RC4 and 0.8.5 intact. A real-machine pilot can evaluate the candidate but not presume stable or universal device support.
9. M8: before stable 0.9, named actual physical/controller/firmware/rescue and independent operator acceptance, completed public contracts and separate exact stable source/migrations/lifecycle, G11. Another immutable RC is justified if significant defects emerge. 1.0 then separately repeats qualification with Verbose default, preserving explicit selections; avoid major rewrite unless evidence demonstrates a fundamental failure.

Closure is register-linked acceptance, not feature count, line count, a green single CI run, or an arbitrary date. Unknown/missing evidence remains visible. No physical or operator approvals asserted in this review. The repository was accessed via GitHub reads; no local full checkout or executable suite was available here; direct git access did not succeed. No runtime/test modifications were made by this planning overlay.
