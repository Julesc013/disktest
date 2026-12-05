# RC3 amendment 02 implementation and qualification plan

**Date:** 5 December 2026 AEDT. **Status:** planned, not implemented. This is the
active sequence for a fresh development chat. Read [AMENDMENT.md](AMENDMENT.md)
and [HANDOFF.md](HANDOFF.md) first. The latest owner direction is Linux-only
through 1.0, default-on five-way log selection, coherent source/portable/installed
use and a preference to retain Python 3.8. Earlier Windows and opt-in-log work
packages are historical. Original source findings remain open obligations.

## 1. Delivery rules and dependencies

Use one staged programme on dev, with a detailed commit at each reviewed contract,
defect fix or migrated owner. Do not mix a source move, behavior change and new
platform claim in one unreviewable commit. Delete the superseded implementation
when its consumers migrate; temporary adapters need a named consumer and removal
gate. A smaller file count or a larger diff is not an acceptance criterion.

Preserve actual custody, target identity, independent effect validation, exact
coverage, cause-specific finding closure, deliberate approval and guarded cleanup.
One definition should own a fact; an independent validator should still check a
proposed effect. Data may describe settings, closed operation alternatives,
required evidence and presentation. It must not contain arbitrary shell commands,
Python expressions, callbacks selected by user text or executable policy actions.

Start A-WP-00 and A-WP-01 together. A-WP-02 establishes owners for A-WP-03 through
A-WP-09. Prove the difficult early-journal and privileged-entry boundaries before
large extraction. A-WP-09 qualifies named environments; A-WP-10 integrates failure
and resource evidence; A-WP-11 freezes operator
material against the actual candidate; A-WP-12 publishes only its qualified exact
source. A-WP-13 maintains the result and keeps stable promotion distinct.

Work-package exits cover the applicable, owner-controlled subset of each cited
gate. For example, 03 proves capture/sink mechanics before 04 supplies log-choice
integration; 07/08 prove route/runtime/package behavior before 09 supplies named
distro evidence. Complete cross-package gates close in 10 and the final 12
preflight. A reference to a shared gate does not create a circular dependency.

No estimate of completion date or person-hours is asserted. Real host access,
backing-topology proofs and the portable-worker prototype determine the remaining
work. Missing hardware or an unqualified artifact is an open gate, not a passing
simulation. Do not execute a physical-disk procedure without a specified approved
expendable target and procedure.

## 2. Work packages

### A-WP-00 — Freeze contracts and prove difficult boundaries

**Owner:** integration, with logging/bootstrap/target owners. **Input:** actual
dev state, this amendment and the source-bound original findings.

Record the output/event schema, CLI request and exit-status mapping, log-level
resolution, saved-settings semantics, target epoch, support vocabulary and one
version authority. Inventory producers, launch paths, imports, resources,
operation implementations, compatibility consumers and installer-owned files.
Decide the supported Python floor using an actual 3.8 proof, not syntax preference.
Assign reference-host calibration of original P01–P06 provisional budgets to the
performance owner in 00/01. Freeze adopted limits and the noise/repetition rule
before candidate judgment; draft numeric targets are not established guarantees.

Build small disposable proofs for: protected early logging before selection;
fresh target/backing disjointness including inspection; ordinary and elevated
source/pyz worker entry; a wheel's trusted import path if elevated use is offered;
and the existing single-thread controller/guarded-writer lifecycle after extraction.
Resolve Btrfs/overlay backing through evidence, or expose a precise unavailable
destination. Do not weaken a filesystem allowlist to make a prototype run.

**Exit:** each decision has one owner, evidence, accepted behavior and explicit
failure behavior. Proof code is not a shipped support claim. **Commit units:**
schema/request contract; log/backing proof; bootstrap/package proof and disposition.

### A-WP-01 — Fix reproduced defects with independent regressions

**Owner:** configuration, control and performance owners. May proceed beside 00.

Turn existing scalar/settings-aliasing, internal-exception, finalizer, diagnostic,
parser/wrapper and checksum witnesses into corrected-behavior assertions with
positive controls. Fix scalar parity, nested mutable ownership, stale HPE
explanation, typed internal faults, independent eligible finalizers, incremental
JSON framing, linear wrapping and exact nested checksum membership in small
coherent changes. Preserve the primary error and all secondary cleanup failures.

Use existing measured semantic/work-count inputs. Do not assert a new helper
against itself, broaden timing tests without a concrete risk or promote a sample
measurement into a whole-session bound. Actual worker custody still controls
resource release after an exception. **Exit:** reproduced failures corrected,
positive controls valid, related original V/P gates pass. **Commits:** one defect
family and its meaningful regression per boundary.

### A-WP-02 — Separate ownership and extract ordinary modules

**Owner:** architecture. **Depends on:** 00 contracts and relevant 01 repairs.

Separate immutable selections/effective settings, host/tool snapshots, typed
observations, intended-system policy, target epochs/approvals, dispatch receipts
and live resources. Extend existing SettingSpec/OperationSpec/evidence machinery;
do not build a parallel framework. Prefer small explicit records/functions and
narrow lifecycle interfaces over deep inheritance or generic dependency injection.

Move modules by responsibility, preserving composition in one bootstrap. Replace
message-text control decisions, optional mandatory gates, dynamic attributes and
history-inferred dispatch ownership with typed results and explicit transitions.
Keep expected unavailability, operational failures and internal defects distinct.
Callbacks with a clear observer/lifecycle purpose may remain; remove hidden
authority-changing callbacks. Preserve independent native/local-I/O/firmware
custody models and required legacy lock coordination until a proved migration.

**Exit:** old owners removed after consumers migrate; settings cannot retain
approval/coverage; operation preview and dispatch use the same intended values
and independently validate effects. **Commits:** one owned interface and its
consumer migration, followed by removal of that obsolete path.

### A-WP-03 — Complete capture, events and supervised sinks

**Owner:** execution/output. **Depends on:** 00, 02.

Publish observed native stdout/stderr bytes at every normal, EOF, stop and cleanup
read before decode/sanitization/excerpt retention. Capture exact command arguments
and supplied input with explicit representation rules; record semantic dialogue,
effective choices, approvals, dispatch, evidence, controls, failures and cleanup.
Every observed failure gets an event even if final summaries are bounded.

One immutable event set feeds human and JSONL renderers. Use sequence/session/
target identities, command stream offsets/counts/digests, reversible binary
encoding, explicit close and schema revision. Preserve separate stdout/stderr
order as observed; do not invent a kernel-wide ordering. Menu repaint is not a
second semantic decision; an actually repeated command is a real second event.

Supervise file and terminal sinks with bounded queues/chunks compatible with the
controller's custody design. Separate selected projection, capture coverage,
delivery, synchronization and storage persistence. A blocked/broken required sink
stops new admission while safe control/settlement continues. No silent drop,
hidden raw spool, automatic downgrade or manufactured device failure.

**Exit:** A-G01–A-G04 and retained event/control gates pass. **Commits:** raw
boundary; event families; renderers; writer supervision; remove duplicated bodies.

### A-WP-04 — Integrate default-on logging into the invocation lifecycle

**Owner:** bootstrap/session/logging. **Depends on:** 00, 02, 03.

Implement none/concise/normal/verbose/debug as one choice, independent of display.
Operational wizard/inspect/plan/run defaults debug in 0.9 and verbose in 1.0;
explicit choices win. Apply the exact path/level precedence in the amendment.
Migrate old enable/detail semantics deliberately; missing old path is not an
explicit opt-out. New-schema none persists; changing version never rewrites a
chosen level. Do not append new JSONL to old text-debug files.

Resolve owner/path and prove protected backing before bulk inventory. Create the
private journal, drain the bounded prelude and disclose pretarget writes. Before
admitting each target/log session, freshly prove separation; failed proof holds.
Keep selection errors, retries, cancellation and target summaries in the same
invocation journal, with fresh epochs/authority and settled transition boundaries.
Remove `log.active` as an accidental gate on harmless selection retry.

Use validated user state storage; for verified sudo operators derive private
state from the account database and verify the operator-owned parent. For direct
root with no claimed operator use private root-owned system storage with explicit
access/copy guidance; a malformed/conflicting claimed operator instead stops setup.
Prove first-run directory setup under verified operator authority, never chown
existing directories, and refuse an unexpected owner fallback. Verify actual
operator traversal/readability. Preserve held-directory/no-follow/exclusive-
create/owner/custody checks. Show absolute path, level and persistence;
disclose any retained settings-recovery companion. None creates neither journal
nor automatic companion. Level/destination/none changes finalize the prior scope
explicitly; moving a file cannot undo earlier writes or fill earlier omissions.

Pure helper commands create no application artifacts by default. Device-free
doctor/simulation use this exception unless explicitly logged; help explains it.
Bound the promise to application artifacts, and suppress bytecode writes at the
earliest applicable bootstrap layer. **Exit:** A-G02–A-G06. **Commits:** defaults/
migration; protected setup; retries/epochs; destinations/companions; failure UX.

### A-WP-05 — Unify truthful usage/layout assessment and selection

**Owner:** discovery/assessment/UI. **Depends on:** 02, 04 contracts.

Retain blank initial and Change drive selection. One typed UsageAssessment and
separate LayoutSummary from existing observations drive card, plan, CLI, warnings
and logs. Preserve freshness and independent identity/geometry/effect validators.
Present recognized signatures as signatures, not proof of readable data; absent
signatures never mean empty. Distinguish active, inactive and unknown states.

Preserve mount-namespace, swapfile, md/LVM/crypt, Btrfs/ZFS, loop/overlay, boot,
program and log-backing checks where relevant. Derive running-system roles from
actual dependencies, never sdX names, online flags or an old EFI signature.
Ordinary unmounted partitions need truthful effect warnings, not a blanket hold.
Retain current member/encryption restrictions and narrow reviewed exceptions.

Use physical identity review and evaluated-effect approval as distinct decisions.
Trial one target-bound token only where useful for an eligible destructive plan;
never make repeated yes override active-use/unknown/custody holds. Do not auto-
unmount, deactivate swap, stop arrays or kill consumers. Full-read stress and
firmware self-test start remain active operations. **Exit:** A-G05–A-G07 and
existing admission/approval gates. **Commits:** assessment; presentation reuse;
selection/epoch transitions; operation-specific confirmation and novice trials.

### A-WP-06 — Finish CLI and four display contracts

**Owner:** interface. **Depends on:** 02–05.

Wizard and command verbs construct the same typed request/plan. Implement concise,
normal, verbose and debug; no minimal level. Concise remains a trial with an
explicit information budget, not a mandatory full-screen dependency. Separate
plain/live terminal presentation from level selection. Normal keeps an auditable
screen-buffer summary; verbose emits full human activity; debug is strict JSONL.

Choices appear once in the menu or immediately before the short question, after
relevant details/warnings; question contains only its bracketed default. Retain
all options, warnings, effects and required-evidence limitations. Machine stdout
contains only JSONL; any interactive human control channel is explicit and
validated. Noninteractive input-required outcomes never wait indefinitely.
Specify conflicts, exit codes, stdout/stderr, pipes, widths, color and interruption.

**Exit:** A-G01/A-G06/A-G07/A-G12, retained output gates, operator comparison of
normal/concise on long sessions. **Commits:** request/CLI migration; presentation
projections; prompt/control behavior; remove redundant old rendering paths.

### A-WP-07 — Prove source, pyz and installed bootstrap parity

**Owner:** runtime packaging/security boundary. **Depends on:** early 00 proof, 02.

Keep source-folder execution build-free with thin disktest.py plus ordinary
modules/resources. Build pyz from the same declared source; use one bootstrap,
version identity and closed worker entrypoint. Resolve resources against the
selected release, independent of cwd, without accidentally importing an installed
copy. No runtime extraction/network installer or second flattened implementation.

Plain Python source/pyz examples describe unprivileged use. Elevated portable
execution requires a trusted interpreter isolated with `-I -S` before application
import and administrator-controlled verified source/archive/ancestors, or a
reviewed outer launcher. Later re-exec cannot erase earlier startup-hook execution.
For wheel entrypoints, prove trusted package discovery with site initialization
disabled before advertising privileged support. Prefer managed system install for
the workshop; replace blanket sudo-this-script recovery guidance accordingly.

Test hostile startup hooks with sentinels that must never execute, not merely
final sys.flags. Test relaunch, cancellation, pipe EOF, child inheritance,
unresolved custody, source mutation and wrong/missing resources. **Exit:** A-G08–
A-G10, actual 3.8 execution and unchanged independent Adaptive LSBLK. **Commits:**
bootstrap/import ownership; source/worker route; pyz builder; qualified entrypoints.

### A-WP-08 — Extend installer and standard release artifacts

**Owner:** installer/build. **Depends on:** 07; package proof may run earlier.

Reuse the existing installer, preview/apply, locks, ownership journals and
recover/rollback/uninstall. Keep explicit user/system/portable/custom scopes;
generic user default, recommended system workshop route. Root without explicit
scope must not silently choose the wrong account. Show exact destination,
interpreter, command identity and PATH remedy. Preserve external files, aliases,
other package-manager ownership, independent companion and all session logs.

Publish a complete source ZIP, source/build artifacts and qualified pyz; recommend
a local wheel if parity/lifecycle gates pass. A minimal sdist is labelled apart
from the complete review source. Build from one version/source manifest and test
prerelease ordering in each format. Respect externally managed Python; no sudo
pip, break-system-packages or dependency on newest pipx for the 3.8 route.

Deb/RPM remain conditional additions: dependencies, permissions, install/upgrade/
remove, interrupted lifecycle, config/log preservation and conflicts must pass
before shipping. Do not build an apt/dnf repository or publish to PyPI for this
scope. **Exit:** A-G09–A-G11; reproducibility and exact nested checksums. **Commits:**
payload migration; lifecycle/conflicts; artifact builders; optional native format
only with its own receipts. Individual atomic replacement is not whole-install
transaction atomicity.

### A-WP-09 — Qualify capabilities across Linux environments

**Owner:** Linux backend/qualification. **Depends on:** 00, 02, 07/08 as applicable.

One Linux backend selects code-owned operation alternatives from actual feature,
schema, supervision, transport and policy evidence. Distro identity supplies
reviewed dependency hints, not permission or assumed tool behavior. Verify actual
fio identity, JSON/options, privilege, locale and runtime/native prerequisites.
Use explicit machine columns; the advisory LSBLK view is never admission proof.

Record exact distribution/image date/hash, architecture, kernel, Python, native
tools and filesystem/security context. Cover the matrix below; publish qualified,
available-but-unqualified, unavailable and unverified separately by operation.
Add doctor output for invoked code/interpreter, install trust, features, missing
requirements and log persistence/backing. Do not automatically install tools or
disable SELinux/security settings. **Exit:** A-G10–A-G12 with actual receipts;
unsupported cases give actionable refusals before effects. **Commits:** capability
contracts; each named environment's recipe/fixtures; native qualification receipts.

### A-WP-10 — Integrate hostile conditions and resource/performance gates

**Owner:** validation. **Depends on:** migrated contracts, not mere file moves.

Exercise the critical combinations below with independent witnesses. Combine
property/fixture checks, process-level integration, disposable-file native tests,
actual interpreter/install-image jobs and separately approved hardware/operator
trials. Do not flatten these evidence classes into one pass count. Use exact
candidate hashes and keep source changes during tests invalidating the receipt.

Enforce the adopted P01–P06 budgets using retained semantic/work-count controls
and comparable-host measurements. Validate the receipt's applied/not-configured/
unavailable/pass/fail contract required by QA-01; measurements alone are not a
gate. Test long output, fragmented JSON, many failures,
large histories, tty disappearance, full/slow storage, tmpfs pressure, killed
writers and repeated interrupts. Bounded Python memory alone does not prove a
RAM-backed log is safe. Keep controller response/custody ahead of cosmetic progress.

Use test-specific output quotas, disposable directories and deterministic cleanup;
retain compact receipts/digests, not gratuitous multi-gigabyte logs. **Exit:**
A-G01–A-G15 and all applicable original V/P gates with explicit failures/skips.
**Commits:** each meaningful integration/failure family; consolidated exact-source
qualification receipt after behavior freezes.

### A-WP-11 — Test novice routes and regenerate current operator material

**Owner:** documentation/operator UX. **Depends on:** frozen behavior/artifacts.

Provide one recommended route per task: run extracted source, run pyz, install for
one user, install for the shared tower, inspect prerequisites, choose a drive,
choose logs, recover an interrupted run, upgrade/remove, and share evidence.
Explain prerequisites and privileged route without implying every user install
can be elevated. Display exact executable/version when PATH contains duplicates.

Test a literal-argument wrapper with exit/signal forwarding, configuration and
edited-source examples, paths with spaces, alternate cwd, offline use and missing
resource/tool failures. Edited code has its own provenance, not official-source
qualification. Teach contributors how one setting/operation definition reaches
CLI, UI, validation, preview and tests; do not expose an executable policy DSL.

Regenerate samples/tutorials/images from actual simulator/PTY runs after runtime
and capture code freeze. Keep synthetic hardware clearly labelled; inspect every
mode/width and failure/recovery screen. Handwritten mockups are design examples,
never executed evidence. **Exit:** A-G12–A-G14 and independent unassisted novice
trials with recorded issues. **Commits:** tested quickstarts/examples; real capture
set/manifest; resolved operator findings.

### A-WP-12 — Publish a new immutable RC3 candidate

**Owner:** release. **Depends on:** completed declared gates and exact source.

Inspect current publication workflow before using it. Validate the exact committed
candidate, all shipped formats and actual source branch. Keep published RC2
tags/assets unchanged. Release notes list justified breaks, migration, actual
Linux/operation qualification and remaining physical/operator limits. Public
download bytes must independently match the declared build/provenance.

Do not merge into automatic stable publication just to obtain an RC download.
Do not claim untested optional packages or all Linux variants. **Exit:** A-G15/
A-G16, immutable candidate publication and verified downloads. **Commits:** final
candidate metadata/receipts; publication verification/checkpoint. This amendment
does not execute this package or authorize an unspecified disk test.

### A-WP-13 — Maintain and promote stable separately

**Owner:** maintainers. Keep source/operation/output/settings/packaging schemas and
compatibility decisions reviewable. Update actual distro recipes and lifecycle
status without pretending historical receipts qualify changed images. Close G5
hardware/operator obligations with named evidence before separate stable 0.9.0.
For 1.0 change only the unset default to verbose; preserve explicit choices.
Keep non-Linux work in a 2.0 investigation backlog without dormant RC3 scaffolding.

**Exit:** current maintenance/recovery instructions, open-risk ownership and
separately qualified stable source. **Commits:** maintenance records, explicit
default/migration change, and stable preparation when its own gates pass.

## 3. Acceptance gates and boundary cases

| Gate | Required evidence |
| --- | --- |
| A-G01 Event completeness | Every producer and normal/EOF/stop/cleanup path; exact argv/input and native output reconstruction; events for secondary failures; human/JSONL same complete scope; no duplicate bodies; honest observed ordering |
| A-G02 Log choice | All five choices independent of four display levels; 0.9/1.0 unset defaults; explicit none/level; saved preferences; explicit path precedence/conflict; old ambiguous settings migration; no accidental JSON append |
| A-G03 Projection truth | Concise/normal declare filtered scope, verbose/debug full scope; no hidden full companion/spool; coverage, delivery, synchronization and persistence independently reported; each optional redaction/omission explicit |
| A-G04 Sink/resource failure | Full/slow disk, broken tty/pipe, writer death, partial tail, fsync failure, queue pressure, tmpfs RAM pressure, repeated interrupts, independent cleanup failure; no lost custody or silently resumed work |
| A-G05 Early journal/target epochs | Protected backing before bulk inventory; incomplete topology holds; overlaps include inspect; invalid path/retry/cancel captured; no log.active retry coupling; fresh target identity/approval; destination change discloses earlier writes; user/verified-sudo/direct-root ownership and actual access; first-run directory absence/symlink/race; unsupported Btrfs/overlay/read-only/rescue destinations refuse precisely |
| A-G06 Defaults/artifact footprint | Help/version/catalog/schema and default device-free doctor/simulation create no application artifacts; bytecode policy checked; none creates no automatic companion; operational default visible; no hidden /tmp fallback |
| A-G07 Target facts/authority | Blank initial/new selection; actual root/boot/live dependencies; partition/signature/no-signature wording; mounts/namespaces/swap/member/encryption/unknown distinctions; no name/online/EFI false positive; changed geometry/attachment; no yes override |
| A-G08 Pre-import trust | Hostile .pth/sitecustomize/PYTHONPATH/cwd shadows and mutable ancestors; prove sentinel never executed in claimed elevated route; trusted interpreter/import paths established before imports; no automatic sudo of user code |
| A-G09 Route parity | Source without build, pyz without extraction, installed command; arbitrary cwd/spaces/offline; wrong/missing resources; same request/defaults/results; worker relaunch, cancellation, EOF and custody; exact source provenance |
| A-G10 Runtime/Linux support | Actual Python 3.8 plus supported newer interpreters; named distro images/tool features; non-Linux clear unsupported before Linux-specific work; no current Windows/macOS/BSD gate; container vs native vs hardware distinguished |
| A-G11 Installation/artifacts | User/system/portable/custom preview/apply; root scope; permissions/path conflicts; interrupted install/recover/upgrade/remove; config/log preservation; one prefix owner; prerelease ordering; reproducible wheel/sdist/pyz/source and any shipped deb/rpm |
| A-G12 CLI/terminal/wrappers | Wizard/CLI equivalence; defaults/conflicts/exit codes; noninteractive input-required; redirected output; strict JSONL; explicit control channel; ANSI/control sanitization without corrupting captured bytes; literal wrapper argv/signals/exit codes |
| A-G13 Presentation/operator | Options once after context/warnings, short bracketed-default prompt; concise/normal buffer usefulness; all supported widths/color/plain/live modes; full useful warnings; unassisted novice route evidence |
| A-G14 Material/provenance | Actual generated captures/tutorials/examples tied to frozen source; complete artifact/source inventory; synthetic/physical distinction; edited code identity; no captured commands replayed as authority |
| A-G15 Original correctness/performance | All 22 findings dispositioned with evidence; applicable V01–V16/P01–P06 controls; exact-source suite and independent package verification; failed/skipped gates visible |
| A-G16 Release/maintenance | Exact candidate/public-download identity, immutable RC2, declared support matrix, no accidental stable release, recovery checkpoint and separate physical/operator qualification |

Do not execute the entire Cartesian product blindly. Cover each enum and critical
cross-boundary interaction: default log + bad target; verbose display + concise
file; debug stdout + human prompt channel; root/system install + overlay backing;
pyz + worker cancellation; 3.8 + source/installed package; filtered log + crash;
mounted target + full-read request; changed target + old approval. Add a case only
when it addresses a concrete contract, defect, risk or required gate.

## 4. Linux qualification matrix

Exact versions/images and architectures are selected and recorded during 00/09;
none is newly qualified by this report. Preserve the current real interpreter CI
matrix until a deliberate replacement is proved. Maintained distro Python is
recommended even when application compatibility extends to upstream-EOL 3.8.

| Lane | Environment-specific proof | Evidence boundary |
| --- | --- | --- |
| Debian workshop | Actual HBA/firmware/driver, transports/sectors, topology, log location, system install, native operations | Named expendable hardware and operator procedure; baseline priority |
| Debian/Ubuntu | Named supported releases, Python packaging policy, utilities, source/pyz/user/system setup | Image/process/package and disposable-file results; hardware separately |
| Arch | Dated snapshot/image, rolling native feature changes, dependency hints, custody | Record snapshot; no promise about all future updates |
| Fedora | Named release, SELinux enabled, Btrfs/log backing where used, RPM if shipped | Unknown backing remains blocked; do not disable security to pass |
| RHEL family | Named vendor/derivative release, Python and native tool availability, restricted/minimal profiles | Each advertised derivative needs evidence; family name is not qualification |
| SystemRescue | Named image, offline/root portable use, boot/loop/overlay backing, volatile vs persistent logging | Missing tools/actions explicit; fsync is not reboot persistence |
| Selected minimal Linux | GNU/BusyBox differences, Python modules, musl where claimed, absent udev/journal, kernel facilities | Report unsupported capabilities precisely rather than distro-name guessing |

## 5. Justified breaking changes and migration

| Change | Benefit | Required migration / deletion gate |
| --- | --- | --- |
| Logging on by default; five levels; JSONL debug | Predictable evidence and honest summary/full choice | Settings semantics revision, first-use notice, explicit none retained, documented files/paths; remove old boolean execution branch |
| Typed verb/request CLI and display names | One command/wizard contract and scriptable outcomes | Document old-to-new mapping/conflicts/exit status; finite aliases only with named consumer; do not silently reinterpret unsafe old commands |
| Monolith to ordinary package/thin source launcher | Reusable ownership, readable customization, same core in all formats | Complete source bundle and pyz route, fixed resource/worker discovery, update installer/build/metadata/captures; no maintained duplicate flattened engine |
| Typed settings/evidence/authority and closed schemas | Remove aliasing/prose gates/hidden callback state | Migrate known settings by explicit semantics; never restore approval/coverage; remove each adapter after migrated consumers pass |
| Qualified privileged entry routes | Preserve existing trust protections across new formats | Replace blanket sudo-source advice; documented system route and proof-gated portable/wheel path; actionable refusal for unsafe install chain |
| Unified target/layout warnings and retry lifecycle | Accurate, nonredundant explanation and recoverable default logging | Preserve existing blank selection and admission; regression for mounted/full-read and independent signatures; no generic force bypass |

Keep necessary compatibility: Python 3.8 where proved, independently required
kernel/process alternatives, inter-version lock coordination, deliberate saved-
settings migrations and genuinely used native tool alternatives. Remove dead
internal adapters and release-string policy only after proving no required
consumer remains. Compatibility is evaluated by purpose, not by age or name.

## 6. Carry-forward map and recovery discipline

| Prior work | Active owner |
| --- | --- |
| ARCH-01 / ARCH-02 / ARCH-04 | 01 repairs, 02 ownership, 05/06 truthful rendering |
| ARCH-03 / ARCH-06 | 02 closed contracts, 05 observations, 09 capabilities |
| ARCH-05 / CD-07 | 00 semantics, 02 typed mandatory gates, 06/07/08 deliberate migration |
| CD-01 / CD-04 | 03 complete events, 04 honest projections, 06 display |
| CD-02 / CD-03 | 01 typed faults/finalizers, 03/10 failure controls |
| CD-05 / CD-06 | 02 owned dispatch/control, 03/07 custody integration |
| PERF-01 / PERF-02 | 01 measured incremental/linear fixes; 10 enforced controls |
| PERF-03 / PERF-04 / QA-01 | 03 bounded sinks, 06 rendering, 10 whole-session/gate evidence |
| TOOL-01 / TOOL-02 / TOOL-03 | 01 checksum fix, 07/08 builders/metadata, 11 actual captures |
| DESIGN-01 | 00 package proof, 02 extraction, 07/08 ordinary modules; no separate one-file authoring compiler |
| Follow-up F00–F07 | Replaced by 00–10 with latest Linux/default-log contracts |
| Follow-up F08–F11 | Non-Linux implementation/feasibility deferred to 2.0 backlog; no RC3 stubs or host gate |
| Follow-up F12/F13; original RC3-WP-11–13 | 11–13 operator material, immutable candidate and distinct stable maintenance |
| Original V01–V16 / P01–P06 / follow-up FG controls | Retain applicable evidence/control intent under A-G01–A-G16; old opt-in/two-format/mandatory-port requirements superseded |

At every coherent checkpoint record actual local/remote commit and runtime
identity, changed contract, tests/receipts and failures/skips, open proof obligations
and the next concrete action. Preserve intervening work and inspect remote refs
before advancing dev. A checkpoint cannot embed its own eventual SHA. Keep one
working checkout unless isolation is actually required; retain compact manifests
and receipts instead of redundant archives, worktrees or bulk logs.

This planning turn validates document integrity, source references and unchanged
runtime. It does not rerun or claim the RC3 software/native/hardware gates above.
