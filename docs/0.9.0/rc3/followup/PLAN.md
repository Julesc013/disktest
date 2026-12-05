# RC3 integrated implementation, qualification and maintenance plan

**Historical record — [amendment 02](../amendment-02/README.md) is active.**
Resume from its [handoff](../amendment-02/HANDOFF.md) and
[plan](../amendment-02/PLAN.md), beginning **A-WP-00/A-WP-01**.
The current contract is default-on logging with **none, concise, normal, verbose,
debug** choices: debug in 0.9, verbose in 1.0, independent of display.
**0.9 and 1.0 are Linux-only; non-Linux work is deferred to 2.0.** Retain
**Python 3.8** unless a necessary change has a specific, justified compatibility
cost. Earlier conflicting recommendations below, including opt-in logs,
mandatory Windows work and F00/F01 entry, are historical. Source findings,
measurements and immutable identities retain their original scope.

**Date:** 5 December 2026 AEDT. **Status:** proposed work, not completed runtime
implementation. This is the historical sequence under [DECISIONS.md](DECISIONS.md).
Use the [amendment 02 plan](../amendment-02/PLAN.md) for the next chat; this plan
and the [original packages](../IMPLEMENTATION-PLAN.md) retain useful defect detail.

## 1. Delivery strategy

The strategy and F00–F13/FG01–FG14 below record the first follow-up. Windows and
other non-Linux work is now deferred to 2.0; none of its old mandatory labels
creates a 0.9/1.0 prerequisite. Current work starts A-WP-00/A-WP-01.

Run one staged programme on dev with frequent coherent commits. Start from the
published RC2 behavior and the source-bound first-review witnesses. Close the
new contract decisions and small feasibility slices early enough to inform the
architecture. Migrate shared ownership and interfaces before claiming platform
portability. Keep policy/evidence shared while qualifying native mechanisms.

The minimum continuing focus is Debian/HBA correctness, complete independent
output, a coherent CLI and a maintainable portable source structure. Windows 10
is a required target with an explicit operation scope and native qualification;
it cannot be marked done by import/simulation success. Arch is the recommended
first additional Linux environment. Windows 7, Intel macOS and FreeBSD receive
bounded feasibility work without displacing required correctness/custody gates.

This is a substantial redesign, not a quick verbosity rename. No effort or
completion-date estimate is claimed: workshop inventory, native-host availability
and the first Windows target-binding/custody results materially determine scope.
Use completed acceptance evidence, not elapsed time or rewritten line count, to
decide progress. A narrower interim candidate must explicitly state any unmet
required scope rather than silently closing this plan.

## 2. Work packages and useful commit boundaries

### F00 — Freeze the new contracts and answer the early design gates

**Inputs:** this follow-up, original findings and actual repository state.

Record the workshop's Debian version/architecture/Python, HBA model/firmware/driver,
device transports/sector formats, Windows build/architecture and intended procedure.
Gather it when a real host is available; its absence does not prevent synthetic
regression work. Define the Windows 10 required-operation list explicitly. At
minimum, distinguish portable tools, native inventory/health, full reads,
write/compare/persistence, firmware tests and optional layout/filesystem actions.
Unimplemented essential actions keep required scope open; unrelated specialised
operations can be explicitly unavailable.

Freeze event schema, action/worker request types, CLI verbs/options, exit-status
mapping, log/default semantics, support/evidence vocabulary and schema migrations.
Inventory every output/input producer, OS import/API, operation implementation
and compatibility consumer. Classify configuration, protocol constants, policy,
derived state and authority instead of externalizing all literals.

Conduct small disposable proof slices: package/`.pyz` worker relaunch and source
identity; native Windows 10 job/handle/pipe lifetime; the possible Win7 lane.
Resolve FD09 before newer syntax/API use. Recommended outcome is one modern core
with a recorded tested floor, and deferred live Win7 if its maintenance/custody
case cannot be established. If retained, every imported shared module must really
work under the legacy interpreter. No second full application fork.

**Exit:** committed contracts and inventory; each open gate has evidence needed,
owner, next action and unavailable/deferred behavior. A prototype is not shipped
support. **Commits:** contract/schema/CLI decision; runtime/package proof; native
feasibility receipt and disposition, each with exact source and commands.

### F01 — Convert reproduced findings into meaningful regression assertions

Bind the first review's scalar, settings-aliasing, internal-exception, finalizer,
diagnostic-projection, parser/wrapper and checksum witnesses to independent tests.
Include positive controls proving the relevant fixture reaches the intended
boundary. Do not assert a refactored helper's output against another call to that
same helper. Avoid generic tests of reversible text moves.

Add contract fixtures for arbitrary binary output, native API actions, target
reattachment, rejected capability and noninteractive input-required outcomes.
Keep platform-specific tests honestly skipped on unavailable hosts with reasons;
fixtures do not count as native execution.

**Exit:** each demonstrated defect has a failing corrected-behavior assertion or
a source-bound known-failure receipt, with controls and deterministic reproduction.
**Commits:** small defect-family tests paired with their fixes, not one giant
unreviewable test rewrite. F01 may proceed alongside F00.

### F02 — Repair demonstrated correctness and processing weaknesses

Unify scalar validation; remove shallow effective-setting aliasing; correct stale
policy explanation without changing underlying permission; distinguish internal
faults from device failures; attempt independent eligible finalizers while
preserving primary/secondary errors. Keep actual custody ahead of resource release.

Implement incremental bounded JSON framing and linear wrapping against the
first review's semantic/work-count corpus. Preserve independent strict parsing
and exact command tokens. Repair checksum membership before optimizing the
package reader. Avoid changing event or platform policy accidentally as part of
a performance patch.

**Exit:** related F01 witnesses pass, positive controls remain valid, no new
authority or coverage, and retained performance receipts meet the applicable
original P01–P04 rules. **Commits:** one owned defect/processing boundary at a time.

### F03 — Establish ownership and extract the portable core

Separate effective settings, host/tool snapshots, intended-system acceptance,
target/approval state, dispatch receipts and mutable resources. Extend existing
catalogs for closed operation implementations and capability requirements. One
scalar/choice definition drives applicable CLI/wizard/help behavior.

Introduce the native ports in FD08 and move Unix-only imports behind them.
Implement import-safe composition and closed worker requests; preserve Linux
fork/custody behavior until its replacement is proved. Replace hidden mutable
callback channels and history lookups with explicit transitions/results. Keep
expected capability outcomes distinct from operational/internal failures.

**Exit:** portable CLI/schema/simulation imports do not require Linux; Linux
regressions, ownership isolation, approval freshness and native custody controls
pass. Unsupported native work yields an explicit reason before effects.
**Commits:** each contract and migrated owner, deleting superseded paths after
their consumers move. No permanent parallel execution architecture.

### F04 — Implement raw capture, complete events and supervised sinks

Publish original bytes at every normal/EOF/stop/cleanup read before decode,
sanitization, parser retention or excerpts. Publish typed command/API requests,
semantic dialogue, effective inputs, decisions, controls, evidence and failures
at their owners. Make every observed failure an event; bounded final summaries
reference those events rather than replacing their history.

Implement strict JSONL and complete human renderers over the same immutable event
set. Add stream offsets/counts/digests and explicit capture close. Remove duplicate
body rendering and logging callbacks after migration. Preserve repeated actual
actions, while treating menu repaint as presentation work.

Implement complete opt-in logs with early setup, bounded prelude and truthful
late activation. Preserve no intentional total file cap. Supervise every sink,
including stdout/stderr, using bounded transport compatible with the native
controller model. A failed required sink stops new work and initiates controlled
settlement; optional mirrors detach only under an explicit policy. Track written
versus durable coverage and malformed/incomplete tails.

**Exit:** FG01–FG05 below, existing evidence invariants and responsive supervision
under sink pressure. **Commits:** raw boundary; event families; renderers; guarded
writer/destination; sink failure/durability; remove obsolete projection branches.

### F05 — Replace the CLI and implement the four presentation contracts

Construct the same request/plan from the wizard and verb-based CLI. Freeze
conflicting/unsupported options, schemas and exit mappings before effects.
Implement normal/verbose/debug and the concise prototype; preserve the complete
options-above-short-prompt rule and durable warning/decision history. Separate
plain/live terminal behavior from information selection.

Machine stdout contains only JSONL; explicit interactive control has a separate
validated human channel. Keep terminal echo/merged streams outside that promise.
Implement shell-labelled command presentation from canonical argv, native API
descriptions for non-command actions, and explicit old-mode/flat-flag migration.
Old human debug preferences must not silently become machine stdout; new JSONL
does not append to old text logs.

**Exit:** FG06/FG07 and updated original V01/V10/V12/V16. Concise has useful saved
history in actual PTY/plain scenarios; otherwise retain it as explicitly optional
or record deferral. **Commits:** request grammar; migrations; human modes; machine
channel; concise region; user-visible failure cases.

FG07 explicitly tests the log-policy transition: an enabled unspecified log is
debug under 0.9 policy and verbose under 1.0 policy; an explicit saved debug
choice survives; display changes never change independent log format/completeness.

### F06 — Finish ordinary modules, reproducible packaging and installation

Complete extraction along stable ownership boundaries. Use conventional imports,
an import-safe `__main__` and explicit child entrypoints. Prove source and installed
package equivalence, then `.pyz` if retained. Pin archive metadata/order, include
every authored input in provenance, verify independently extracted contents and
run the actual produced artifact on selected interpreters/platforms.

Review platform installation, executable trust, elevation, private files,
symlink/reparse-point behavior and atomic updates. Native tools and optional
bindings are explicit dependencies, not assumed ZIP contents. A new dependency
needs the focused ABI/maintenance rationale from its proof slice. Preserve
Adaptive LSBLK's independent bytes/product boundary.
Prefer a documented explicit privileged-launch model initially. Test non-elevated
denial. If automatic elevation is introduced, test UAC cancellation/relaunch
failure and fresh target/plan validation by the elevated owner; custody must be
established before effects, not inherited from an earlier unprivileged preview.

**Exit:** FG08 plus updated V13/V14/P06. No custom source-flattening compiler or
obsolete generated-name restrictions. **Commits:** coherent module extraction;
artifact builder/verifier; installer and platform smoke evidence.

### F07 — Qualify Debian and the additional Linux lane

Keep one Linux provider. Resolve actual tool identities/features/JSON schemas,
kernel custody, geometry, topology and I/O-engine behavior. Package hints are
reviewed data. Test Debian as the reference and Arch as the first recommended
additional distribution; explicitly handle absent udev/systemd or incompatible
GNU/BusyBox behavior without guessed fallbacks.

Run controlled native-process/disposable-file tests and record exact interpreter,
kernel, architecture, tool and driver identities. Perform physical HBA/media
qualification only with current target-specific authorization on expendable
devices. Existing old-version lock coexistence is tested or deliberately retired
with a deployment rule, not removed as an unused-looking string.

**Exit:** FG09 and applicable original custody/evidence gates on each claimed
Linux environment; physical/operator status reported separately.
**Commits:** capability/hint data; distro fixes in shared owners; qualification
receipts and precise support documentation.

### F08 — Implement Windows 10 process, handle and output custody

Build from the F00 proof: explicit Job creation/assignment, inherited-handle allowlist,
process/tree settlement, stop/cancellation, bounded pipes and console/plain
adapters. First exercise parent death at launch boundaries, outer jobs, breakaway
attempts, leaked handles and blocked output with controlled processes/disposable
files. Do not fall back to
uncontained workers. `CancelIoEx` or a stop request is not completion evidence.

Prove retained disposable-file handle use by owned workers first. Raw-device
binding and target-removal qualification are a second F08 stage after F09 has
implemented identity/topology/exclusion; F09 read qualification requires that
second custody stage. There is no permission to skip discovery for an early
device experiment. Determine whether third-party
tools can satisfy an equivalent binding; capability remains unavailable if not.
Keep Linux's fork assumptions separate from Windows reader-thread/overlapped-I/O
choices. Use a maintained runtime and native Windows execution, not WSL inference.

**Exit:** FG10 on actual Windows 10, first controlled processes/files, then only
qualified target interactions. **Commits:** supervisor; pipe/control; owned I/O;
failure receipts. Windows 11 needs separate execution evidence if advertised.

### F09 — Windows inventory, topology and exact reads

Implement typed storage/volume/device relationships, system/pagefile/composite
exclusion, attachment identity, independent geometry, capability reporting and
trusted native-tool resolution. Read-only discovery must not dismount or offline
devices. Record Windows-native API requests/results in the common event schema.

Qualify health observations by actual transport/HBA/driver, then bound-handle reads
and exact coverage with alignment, short completion, cancellation and reattachment
tests. Verify log/export backing storage and changes. An unrecognised composite
relationship is restrictive, not an empty-list success.

**Exit:** FG11 with native Windows 10 receipts and actual tower/HBA evidence for
claimed hardware operations. **Commits:** topology/identity; health adapters;
read coverage; native log/persistence destination handling.

### F10 — Qualify each required Windows mutation and firmware operation

Implement only declared operations whose target binding, exclusion, effects and
settlement can be proved. Validate volume locks separately from dismount/offline
actions. Preserve original state and disclose partial restoration. Qualify
payload write/compare, barriers, firmware self-test lifecycle and any required
layout/filesystem workflow independently; do not imitate Linux ext4 semantics
with an unreviewed substitute.

Use authorized expendable media and exact native/HBA identities. Keep unsupported
specialised operations visible with a reason. Firmware activity may survive its
launching process; unknown state retains a hold.

**Exit:** FG12 and the F00 Windows required-operation checklist. If essential
proof is unavailable, that required scope remains open. **Commits:** one native
operation and its positive/failure/physical evidence at a time.

### F11 — Bound the optional legacy/macOS/BSD investigations

Record Win7's F00 disposition and exact maintenance cost. If retained, qualify
the whole imported Python 3.8 lane and its distinct job/parent-death restrictions;
no backend-only claim. For Intel macOS and FreeBSD, start with portable execution,
native inventory and controlled file/process work. Implement native identity,
custody and persistence only against selected hosts and explicit operation goals.

Darwin SCSI limitations remain visible; no SAS/HBA equivalence by installing
smartctl. FreeBSD does not certify other BSDs. Stop an experiment with a useful
unavailable-capability report if its proof or maintenance owner is absent.

**Exit:** bounded, source-bound feasibility receipts and accurate operation status;
FG13 for any support claim. This package cannot waive mandatory Windows 10 or
Debian correctness work. **Commits:** isolated proof slices and dispositions.

### F12 — Regenerate operator material and qualify the exact candidate

Freeze actual behavior/schema/version before final captures. Regenerate help,
migration guide, tutorials, every supported display/log sample and representative
screens from the runtime. Include no-log, plain/redirected, narrow terminals,
recovery, input-required, unsupported capabilities and capture failure. Images
are evidence of actual output; do not render aspirational mockups as tested UI.

Run the complete applicable software/native matrix on exact committed source,
independent package verification, source/capture inventories and support claims.
Inspect the current automatic release route before any merge/publication; do
not reuse RC2 assets or call a proposal RC3. Publish immutable candidate bytes
only under the declared completed scope and verify the actual public download.
Hardware and unassisted operator evidence remain separate from software passes.

**Exit:** FG14, all mandatory findings/gates disposed correctly, known unsupported
operations documented, and source/build/capture/publication identities consistent.
**Commits:** runtime/version freeze; generated material; validation receipts;
candidate/public-download checkpoint. Late changes invalidate affected evidence.

### F13 — Maintain the design and promote stable separately

Keep a small ownership map, decision log, schema/compatibility register and
operation-support matrix. New settings/events/operations must declare their
validation, effects, capabilities, evidence and output projections. Missing cases
fail explicitly; do not restore scattered release-string exceptions.

Review runtime/tool lifecycle and actual workshop capability changes. Requalify
affected operations when controller/driver/firmware/native tools change. Keep
performance/resource receipts comparable and private workshop records out of
public fixtures. Stable promotion follows its separate outstanding physical and
operator gates, not merely RC3 publication.

## 3. Acceptance additions and replacements

The first [validation matrix](../VALIDATION-MATRIX.md) still supplies useful
correctness oracles. Apply the explicit replacements below. These are future
requirements, not results from this documentation turn.

| Gate | Required evidence |
| --- | --- |
| **FG01: source capture** | Independent byte generator/counts/digests reconstruct every stdout/stderr/stdin stream across tiny/random chunk splits, invalid UTF-8, NUL/CR, no newline, simultaneous streams, EOF and cleanup output. Compare original observations, not only retained records. |
| **FG02: complete coverage** | All command/API/input/prompt/control/recovery/evidence/failure families appear once per complete sink; verbose/debug event-set parity; actual repeated actions retained; no body replay at completion. |
| **FG03: capture start/end** | No automatic file when logging off; bounded prelude/overflow policy; labelled late activation; complete/unfinished footer handling; strict JSONL; partial-tail recovery; received/written/synced positions remain distinct. |
| **FG04: pressure and failures** | Slow/full/broken stdout, stderr and logs, writer death, partial writes, queue saturation, disk full and abrupt termination; controller remains responsive and retains custody; required-stop/optional-detach behavior; per-sink incomplete status. |
| **FG05: growing logs** | Synthetic long streams prove bounded RAM/queues/parser state while persistent history grows without intentional truncation. Declare throughput/RSS/control thresholds before measurement; bounded test storage, compact receipts, disposable data removed afterward. |
| **FG06: UI/machine channel** | Required options/warnings in every display; durable concise decisions after menu refresh/resize; plain fallback; semantic prompt IDs and stale input; clean JSONL stdout including controlled errors/help/version/input-required; no child leakage; independent human channel. |
| **FG07: semantics/migration** | Equal inputs/approvals/capabilities and healthy sinks produce equal commands, budgets, evidence and assessments across renderers. Separately test intentional noninteractive/sink-failure differences; CLI/wizard parity; schema/old-name/flag errors before effects. |
| **FG08: package/runtime** | All imported modules execute on selected real interpreters; module/package/`.pyz` equivalent behavior; portable worker relaunch; no import-time device access; reproducible bytes, complete authored-input hashes, independent extraction and installed-command tests. Native privilege-entry tests include non-elevated denial and, if provided, UAC cancellation/relaunch failure plus fresh elevated target/plan validation and custody before effects. |
| **FG09: Linux environment** | Debian/Arch native feature contracts, explicit columns/JSON, trusted tools, kernel custody, topology/identity, ABI and old-lock coexistence. Container-only tests labelled; physical HBA and operator evidence distinct. |
| **FG10: Windows custody** | Creation/assignment/handle inheritance and parent-death boundaries, outer jobs/escape attempts, pipe pressure, cancel versus terminal completion, no uncontained fallback, approved-handle worker binding. |
| **FG11: Windows observations/read** | System/volume/composite exclusions, access denied, reused disk number, unplug/replug, independent geometry, native SMART/controller capabilities, exact aligned ranges/short completions and log backing validation. |
| **FG12: Windows effects** | Named-operation exclusion/approval/binding/persistence, firmware lifetime, interrupted and stalled operations, state restoration limits and actual authorised media/controller outcomes. |
| **FG13: optional ports** | Exact OS/runtime/hardware/operation receipts, native identity/custody/persistence when relevant; unknown APIs or unsupported protocol paths remain explicit. Python 3.8 compatibility is tested across shared imports if promised. |
| **FG14: candidate** | Updated original V01–V16 plus FG01–FG13 as applicable; complete source-bound docs/captures; exact candidate package/public download; truthful remaining platform/hardware/operator scope. |

Preserve original P01 incremental framing work bounds and P02 semantic wrapping
controls, adding shell-labelled quoting. Extend P03 responsiveness to all sinks
and supported native supervisors. Keep P04 comparative baseline methodology.
Replace P05's ambiguous total retention budget with named RAM/queue/parser/state
budgets and independently growing journal storage. P06 remains deterministic
package construction, now for the chosen ordinary package/`.pyz` artifact.

Use complete mode/log coverage for high-risk interactions and deliberate scenario
selection for the rest. Do not create an uncontrolled Cartesian product of every
flag, OS and hardware configuration; select boundaries, failure modes and supported
operation tuples with explicit reasons. A passing synthetic fixture cannot replace
the native or physical layer it models.

## 4. Crosswalk to all original packages

| Original package | Current owner / disposition |
| --- | --- |
| RC3-WP-00 review | This completed follow-up plus F00 implementation contract checkpoint |
| RC3-WP-01 regression harness | F01, then targeted assertions alongside each migrated owner |
| RC3-WP-02 configuration/policy/package correctness | F02 and F03; package proof in F06 |
| RC3-WP-03 failure/finalization | F02/F03/F04; native variants F08–F11 |
| RC3-WP-04 parsing/rendering/performance | F02/F04/F05/F06, with unchanged independent semantic controls |
| RC3-WP-05 settings/session ownership | F03 |
| RC3-WP-06 diagnostic events/projections | Replaced/expanded by F04/F05 and FG01–FG07 |
| RC3-WP-07 operation/backend/observation contracts | F00/F03 and native qualification F07–F11 |
| RC3-WP-08 dispatch/control/recovery | F03/F04 and each native supervisor F07–F11 |
| RC3-WP-09 compatibility/test support | F00/F01/F03/F05/F06/F11; explicit finite migrations |
| RC3-WP-10 modular authoring/build | Replaced by ordinary-package proof/extraction F00/F03/F06 |
| RC3-WP-11 docs/operator UX/captures | F05 prototypes, final source-bound regeneration F12 |
| RC3-WP-12 candidate publication | F12 with explicit mandatory Windows scope and per-operation claims |
| RC3-WP-13 maintenance/stable promotion | F13; separate physical/operator completion remains |

## 5. Commit and fresh-context discipline

Each commit describes the concrete problem, changed ownership/behavior, tests
actually run and remaining limitations. Update the recovery checkpoint with the
current source identity, completed package/gates, exact failure/skip reasons and
next action. A checkpoint cannot contain its own eventual commit hash; record
the known parent and verify live HEAD when resuming.

Use the existing checkout unless isolation is materially needed. Keep parallel
edits in explicitly owned files; do not proliferate repository copies or retain
multi-gigabyte synthetic logs after compact receipts are saved. Inspect remote
heads before updates and preserve intervening work. No force push or historical
release rewriting is implied by breaking product changes.

The next chat begins with **A-WP-00/A-WP-01** in the
[amendment 02 plan](../amendment-02/PLAN.md), not the historical F00/F01 entry.
Finish the tests and proofs necessary for each current action, then commit it.
Do not describe partial platform availability as completed support.
