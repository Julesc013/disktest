# RC3 follow-up report: breaking changes, complete output and platform design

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

**Reviewed:** 5 December 2026 AEDT. **Status:** completed research and proposed
design; runtime implementation and new platform qualification have not started.
The source baseline is dev `8f3b4aac26467ad4c93ffeb42ece45032591c8e9`, whose
runtime remains the published `0.9.0-rc.2` bytes. See [the historical handoff](HANDOFF.md)
for exact identities and repository state at that checkpoint; use the amendment
02 handoff above for the next development action.

## 1. Recommendation

The recommendation below records the first follow-up's scope. Amendment 02
supersedes its mandatory non-Linux work, opt-in logging and proposed Python floor.

Use RC3 to make the necessary breaking changes, with an explicit new contract
for the CLI, events, schemas, modules and native platform boundaries. Keep one
shared policy/planning/evidence core. Make Debian with the workshop's HBAs the
reference environment, qualify Arch through the same Linux backend, and treat
native Windows 10 as a required target. Investigate Windows 7, Intel macOS and
FreeBSD through bounded, separately qualified increments.

For output, adopt **concise, normal, verbose and debug**. Normal stays the screen
default. Verbose and debug contain the same complete application activity;
verbose renders it for people and debug encodes it as JSON Lines. Enabled logs
default to debug in 0.9 and verbose in 1.0. Logging remains opt-in and independent
of the screen. Complete logs have no intentional lifetime size cap; their memory
buffers, individual records and parsers remain bounded.

Do not turn this into a simultaneous rewrite of every layer or a generic storage
framework. First secure the reproduced correctness defects and define the new
interfaces; then migrate one owner at a time with meaningful positive and negative
tests. Make each commit understandable and recoverable. A smaller line count,
more classes or more configuration files is not a completion criterion.

The user's new direction supersedes parts of the first review. The exact changes
are recorded in [DECISIONS.md](DECISIONS.md); the integrated sequence and gates
are in [PLAN.md](PLAN.md). The first review's measurements and
[22-item findings register](../FINDINGS.csv) remain evidence about RC2.

## 2. What the code review actually supports

The [first report](../REPORT.md#3-findings-that-should-lead-the-implementation)
reproduced inconsistent scalar validation, shallow operation settings, incomplete
debug projections, flattened internal exceptions, interrupted finalization,
silent diagnostic eviction, superlinear parsing/wrapping and a package checksum
membership mismatch. These are concrete priorities. They do not establish that
exceptions, callbacks, numeric literals or large functions are inherently wrong.

The follow-up adds three source-backed architectural conclusions:

1. **The capture boundary must move earlier.** RC2 decodes and bounds command
   output before several projections. Complete debug requires original bytes
   before decoding, sanitization, parser retention or UI excerpting, including
   exceptional cleanup drains. [Output source audit](audits/OUTPUT-AND-CLI.md#2-what-rc2-actually-does)
2. **Portability is deeper than command substitution.** Unix imports happen
   before CLI parsing; Linux identity, procfs/sysfs, block ioctls, descriptor
   pinning and process custody are embedded in the runtime. Non-Linux support
   needs native implementations of these contracts.
   [Windows boundary](audits/WINDOWS-FEASIBILITY.md#2-the-actual-portability-boundary);
   [Unix boundary](audits/UNIX-PLATFORM-FEASIBILITY.md#2-what-the-current-source-actually-assumes)
3. **Naming and ownership need separation.** Current `config.platform` means
   intended deployment/acceptance route, including HPE/Sun policy. Host OS is a
   different concept. Likewise, a display mode, a complete log format, a final
   qualification report and an operation's evidence are different objects.
   Sharing their names or mutable state invites accidental authority changes.

These conclusions come from source inspection and primary platform documentation.
No Windows/macOS/BSD execution, new physical disk test or new performance benchmark
was performed for this follow-up. Earlier receipts retain their original scope.

## 3. Output: a useful boundary for each mode

| Display preset | What the operator gets | What remains in saved scrollback |
| --- | --- | --- |
| **concise** | Required warnings and choices; target and reviewed effects; material setting/decision changes; stage starts/completions, stops, recovery and final Result/Why/Next | A short durable procedural summary; transient menu focus and progress may refresh in place |
| **normal** | Concise facts plus plan rationale, selected capabilities, command purpose, relevant test/health results and bounded diagnostic context | An explanatory operational transcript; routine successful native bodies are omitted |
| **verbose** | Every application event in scope, each actual command/API request, all captured output and semantic dialogue | Complete human-readable transcript, with unsafe controls and undecodable bytes represented explicitly |
| **debug** | The same complete event coverage, stable identities/fields and reversible raw byte records | Machine-readable stdout or a selected JSONL log; an interactive terminal buffer itself is not guaranteed to be JSONL |

There is a meaningful gap between normal and verbose: normal is the operational
explanation; verbose is the complete transcript. That is enough justification for
the two modes. There is no evidence yet for an additional level between them.
Concise earns its place only if workshop tasks show a useful shorter history
without losing required decisions or explanations. Do not add minimal.

### Concise should preserve the history the user wants

Reuse a small owned terminal region for current menus/progress. On accepting a
choice, append a durable decision or changed-value line rather than the unchanged
menu. Preserve warnings, target changes, approvals, errors, missing coverage and
final assessments. Never erase a warning that qualifies the next decision.

The RC2 prompt rule survives: details and warnings first, the complete options
immediately above the prompt or in its menu, then a short question with its
default in brackets. A choice must not disappear because a mode is quieter.
Resize or uncertain cursor state falls back to safe append-only output.

Provide plain output independently of detail. Do not make an alternate-screen
TUI the default; that would undermine saved scrollback as a summary. Start with
small standard-library terminal adapters. A large rendering framework needs a
specific demonstrated benefit, not a cosmetic rationale. The full screen buffer
can still be finite or cleared by the terminal, so it is a convenient summary,
not guaranteed persistent evidence.

### Verbose and debug should have equal coverage

Create one event at the owner of each observation or state change. Human and
machine renderers consume it; they do not repeat the action or create another
event while rendering. Native output is represented once per selected sink.
Command completion refers to earlier chunk identities, byte counts and status;
it does not dump the whole body a second time. Separate actual invocations remain
separate events even if they print identical text.

Keep complete human activity in verbose, including internal decisions, expected
failures and unexpected exception causes. Debug is not a secret second tier of
information unavailable to verbose; its advantage is precise machine structure
and byte reconstruction. The exact contract and examples are in
[the output design](audits/OUTPUT-AND-CLI.md#3-the-four-display-contracts).

## 4. Complete logs: unbounded history, bounded working memory

The requested scope is every application observation and event: effective inputs
and origins; program/tool/platform identities; target changes; evaluated plans;
approvals and refusals; actual command/API requests and outcomes; captured
stdout/stderr and supplied stdin; semantic prompts, choices and responses;
control/recovery transitions; evidence/coverage decisions; exception context;
finalization and delivery state.

This does not mean every Python instruction, kernel event or sector payload.
Record disk-I/O parameters, counts and evidence, rather than making a second copy
of the entire tested drive. Bytes buffered inside a tool and never delivered to
DiskTest cannot be captured. Do not dump arbitrary locals, credentials or the
whole environment under a claim of completeness. Relevant explicit environment
overrides and any redaction are declared in the schema.

At the binary-read boundary, send raw chunks to complete sinks and bounded input
to parsers. Debug uses reversible byte encoding with command ID, stream ID,
offset and observation sequence. Verbose renders those chunks safely for people.
The program can preserve each stream's order and its own observation order; it
cannot infer an exact source ordering between independent stdout/stderr pipes.
JSONL framing and finite-number/schema rules are explicit, because JSON alone
does not frame successive documents. [Python JSON documentation][json-doc]

Do not silently rotate away, sample, coalesce or truncate a selected complete
journal. Bounded UI history and parser caches may discard their own projections
only after the complete sinks have accepted the corresponding events. The
current source already streams enabled logs without a fixed lifetime file cap;
the changes concern lossless scope, event ownership and delivery semantics.
[Current writer/capture audit](audits/OUTPUT-AND-CLI.md#2-what-rc2-actually-does)

All sinks need bounded, supervised delivery, including redirected stdout and
human stderr. A slow pipe must not stop the controller servicing worker custody.
On required-sink failure, stop admitting new work, preserve containment, attempt
eligible draining/finalization and mark missing capture explicitly. Do not grow
RAM indefinitely or pretend that a dropped tail was recorded. Separate received,
queued, written and durably synchronized positions. An abrupt kill can leave an
unfinished final record or no footer; readers must identify that condition.

Choose opt-in logging before bulk discovery. A bounded setup prelude can drain
once into the selected safe destination. If an already-selected complete capture
overflows before that sink is ready, stop setup and establish a fresh complete
session before workload. An incomplete-start header describes explicit late
activation, not permission to continue after silently losing selected capture.
No secret spool file when logging is off. Record exactly where late coverage begins.
The 1.0 default change affects only an unspecified format; preserve an explicit
saved debug preference.

Machine stdout contains JSONL only. Human interactive prompts require a separate
validated channel; debug's recommended default is noninteractive with an explicit
`input-required` result. Interpreter/import failures before initialization remain
stderr failures. Redirected stdout is caller-owned: detectable target-backed
destinations must be refused, but unknown downstream pipe storage cannot be
certified safe or durable. A chosen evidence log has its own guarded destination.

Keep execution outcome, drive assessment, capture completeness and delivery state
separate. A serializer failing after a valid evidence transition must not invent
a failed drive or erase completed coverage. Its failure still affects session
status and further admission. See [complete sink behavior](audits/OUTPUT-AND-CLI.md#6-complete-files-with-bounded-memory-and-honest-failure).

## 5. Architecture: reuse the rules, isolate native mechanisms

The portable core should own typed requests, effective immutable settings,
capability requirements, evaluated plans, permissions, evidence and assessment.
Native adapters own device identity/topology, target handles, process supervision,
terminal input, persistence and platform operations. Renderers own presentation.
No renderer becomes an execution gate; no event becomes proof merely because it
was logged.

Put repeated facts into closed, reviewed definitions: setting types/defaults,
choice labels, operation IDs/effects, capability requirements, schema fields,
package hints and formatting policy. Derive CLI help, menus, defaults and validation
from those definitions where they express the same rule. Keep fixed protocol/ABI
values named inside their native adapter. Keep independent validators independent.
Do not make arbitrary shell fragments or executable callbacks user-editable data.

Replace hidden callbacks and mutable shared configuration with typed requests,
explicit state transitions and owned results. Native callbacks are sometimes the
OS interface, as with Disk Arbitration; confine them to an adapter and translate
them into ordinary core events. Exceptions remain useful for failures. Separate
expected unavailable capabilities, user navigation, cancellation, containment
failure and unexpected internal defects. Catch at boundaries, retain cause/stack
context and finalize independent resources without erasing the primary failure.

For subprocess/native-worker portability, use closed worker request types and
code-owned handler IDs. A spawn-based Windows worker cannot rely on a Linux fork
capturing arbitrary callbacks and ambient globals. Imports and child entrypoints
must be side-effect-free; never deserialize executable behavior from a recovery
file. Keep the Linux controller's current single-thread-before-fork requirement
until a replacement is demonstrated. A logging thread is not a harmless change
to that architecture. [Current worker/writer contracts](audits/OUTPUT-AND-CLI.md#6-complete-files-with-bounded-memory-and-honest-failure)

### Prefer ordinary modules over a custom source-flattening compiler

With deployment changes now authorized, recommend a normal Python package as
the canonical source. Evaluate a reproducible `.pyz` artifact for convenient
single-file distribution, plus a conventional installed command if useful. The
standard library supports executable Python ZIP applications. They still need a
compatible interpreter; native tools remain explicit prerequisites, and compiled
extension modules cannot simply be imported from inside the ZIP.
[Python zipapp documentation][zipapp-doc]

Prove worker entrypoints, source inventory/hash provenance, reproducible archive
metadata, source/package equivalence and installer atomicity. Do not introduce a
custom import/AST transformer merely to preserve a source-file shape that the
owner has allowed to change. Keep the common runtime dependency-light; compare
a small reviewed native binding with a hand-built FFI shim on actual maintenance
and ABI risk, rather than insisting that zero dependencies is always simpler.

## 6. Platform recommendation and limits

| Host target | Recommended commitment | Important unproved boundary |
| --- | --- | --- |
| Debian on the workshop tower | Primary reference; preserve and strengthen Linux behavior | Exact HBA/driver/firmware, media and operator qualification remain separate evidence |
| Arch Linux | First additional Linux qualification lane, recommended project choice | Actual tool features, topology and custody; package availability alone is insufficient |
| Other Linux distributions | Same backend, capability probes and data-driven package hints | GNU/BusyBox differences, udev/systemd assumptions, architecture/libc/kernel features |
| Windows 10 | Mandatory native target, developed and qualified by operation | Approved handle binding, volume/system-use exclusion, Jobs, cancellation, native tools and persistence |
| Windows 11 | Candidate reuse of Windows backend | Its own execution evidence before support is claimed |
| Windows 7 | Optional bounded feasibility gate | Python 3.8, shared-code compatibility, old toolchains, non-nested Jobs and parent-death races |
| Intel macOS | Portable core first, then native inventory/health and qualified reads | IOKit/Disk Arbitration, worker custody and persistence; current Darwin SMART SCSI limitation |
| FreeBSD | First named BSD investigation | GEOM/CAM, process descriptors/reaper semantics, bound device access and persistence |
| Other BSD systems | Unqualified research targets | Separate native provider, test host and maintenance owner needed |

### Linux: avoid a class per distribution

Most current constraints are Linux facilities and tool behavior, rather than
Debian APIs. A shared backend should evaluate actual capabilities and preserve
trusted executable resolution. Distro identification improves installation hints
and reproducibility records. Arch publishes fio and smartmontools; that makes it
a concrete trial, not automatically a qualified workflow. [Unix feasibility](audits/UNIX-PLATFORM-FEASIBILITY.md#3-linux-distributions-a-manageable-first-expansion)

### Windows: feasible, but the device-handle problem leads the work

Windows has the relevant API families; robust DiskTest support is a plausible
inference, not an achieved result. The crucial issue is whether the worker uses
the approved open device object. A third-party tool reopening `PhysicalDriveN`
does not inherit the proof of a retained handle. Pre/post identity checks cannot
undo a wrong-target write. Require a bound-handle worker or an independently
proved equivalent adapter; otherwise that mutation remains unavailable.

Volume dismount and volume lock are different operations. Microsoft documents
handle-scoped locking and possible remounting without a successful lock.
Job Objects offer containment primitives; Windows 10 supports creation-time job
association, while Windows 7 lacks nested jobs. Each route needs adversarial
custody tests. Python selectors on Windows do not support pipes, so a different
bounded pipe pump is necessary. [Windows feasibility and primary references](audits/WINDOWS-FEASIBILITY.md#4-device-identity-topology-and-exclusive-effects)

Starting firmware self-tests, taking volumes offline, partitioning and filesystem
work are separate state-changing operations. Do not hide them in read-only
discovery or treat Windows filesystem tooling as equivalent to ext4/e2fsck.
Qualify an operation/environment tuple and show unavailable operations with a
reason. A successful import, fio run or simulator is insufficient for full support.

### Python baseline and Windows 7

Recommend a maintained modern core, with **Python 3.11 as the provisional minimum**
if Debian 12 remains a target and Windows 7 is deferred. Debian's release notes
list Python 3.11 for Debian 12 and 3.13 for Debian 13; the workshop version is
not yet recorded. Python's lifecycle table gives 3.11 only until October 2027,
so this is a floor to review, not a permanent promise. [Debian notes][debian-python]
[Python lifecycle][python-versions]

Resolve the legacy decision before introducing newer syntax/APIs. The official
Python 3.14 Windows guide directs Windows 7 users to 3.8, which reached upstream
end-of-life in 2024. A backend cannot fix incompatible imports in the shared core.
If Win7 is retained, test one genuinely 3.8-compatible shared lane and justify its
maintenance cost; otherwise record live Win7 support as deferred. Do not create
a second application fork just to tick the compatibility box. A separate limited
report reader is possible but is a separate scope decision. [Python Windows][python-windows]

### macOS and FreeBSD: investigate without overstating scope

Current upstream smartctl documentation explicitly lacks Darwin SCSI support.
That is a substantial limit for SAS/HBA equivalence with the Debian workshop.
Intel macOS CLI/report/simulation and some native observations remain useful
targets, but installed utilities do not establish controller coverage.
[smartctl manual][smartctl-manual]

FreeBSD's GEOM/CAM and process-descriptor/reaper facilities are relevant starting
points. They require their own identity, lifetime and persistence proof. Other
BSD systems do not inherit that qualification. Begin both ports with inventory
and disposable-file/process experiments; only then consider individually admitted
reads, firmware operations and mutations. [Detailed Unix assessment](audits/UNIX-PLATFORM-FEASIBILITY.md#5-freebsd-a-distinct-candidate-not-a-generic-bsd-backend)

## 7. Focus, overreach and what might otherwise be missed

**Do first:** reproduced defects; authority/state ownership; raw capture and
complete sinks; strict event/schema contracts; portable import/worker boundaries;
Debian preservation; the Windows 10 custody and device-binding proof slice.

**Do not stop at:** renaming verbosity, moving the monolith into several files,
adding command-name tables, passing fixtures, or producing nicer screenshots.
Each leaves the substantive source and portability problems unresolved.

**Avoid overreach:** a generic plugin engine, arbitrary executable configuration,
an all-platform supervisor with weakest-common-denominator guarantees, concurrent
disk scheduling before ownership is stable, a whole new async framework, a full
TUI by default, permanent dual CLIs, and an unmaintained second legacy core.

The easily missed work includes log destination backing on every OS; slow pipes
as well as slow files; complete cleanup output; early/late logging boundaries;
target reattachment and reused device names; command quoting versus actual argv;
native API calls that have no shell command; firmware activity outliving its
process; installer trust and elevation; immutable captured payloads; source-bound
worker packaging; and migration of old human debug preferences without silently
turning the user's terminal into JSON.

Full logging can increase serialization/I/O cost. Measure it with synthetic
streams and bounded test-storage use, preserve compact receipts and clean the
disposable data. Keep the earlier linear-work and responsive-control requirements.
Do not optimize away fresh safety checks or run another disk probe merely to
generate prettier output. No schedule estimate is defensible before the actual
workshop configuration and first Windows proof results are available.

## 8. Next development action

Start from the [amendment 02 handoff](../amendment-02/HANDOFF.md), verify
dev/remote/worktree and read its [active contract](../amendment-02/AMENDMENT.md).
Begin **A-WP-00/A-WP-01 in the current [plan](../amendment-02/PLAN.md)**. The
earlier F00/F01 entry and Windows proof prerequisites are historical; preserve
the reproduced defect work through the current mapping and qualify Linux/package
boundaries before making new support claims.

This package finishes the requested report and plan. It does not publish RC3,
change RC2 runtime behavior or close any unperformed native/hardware gate.

[json-doc]: https://docs.python.org/3/library/json.html
[zipapp-doc]: https://docs.python.org/3.14/library/zipapp.html
[debian-python]: https://www.debian.org/releases/trixie/release-notes/whats-new.en.html
[python-versions]: https://devguide.python.org/versions/
[python-windows]: https://docs.python.org/3.14/using/windows.html#supported-windows-versions
[smartctl-manual]: https://github.com/smartmontools/smartmontools/blob/main/src/smartctl.8.in
