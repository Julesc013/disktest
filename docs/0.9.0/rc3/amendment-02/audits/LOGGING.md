# RC3 amendment 02: default-on logging and truthful summary/full capture

**Reviewed:** 5 December 2026 AEDT. **Status:** investigated design, not runtime
implementation. Starting dev is `0cefc93d0e34281c8881c023d78790d67ad118c3`;
runtime remains published RC2 at `78ca6ece36e40464babc7e9bd76958fb7a380866`,
SHA-256 `13d0681c807627d29d5c6b451ff1ba04b4b43f02c069164e7301db27922b4feb`.

The owner's latest direction supersedes the earlier opt-in/two-format proposal:
offer **none, concise, normal, verbose and debug** as one log selection, enabled
by default at **debug in 0.9**, changing to **verbose in 1.0**. Display remains
independent. Linux is the only host target through 1.0; non-Linux implementation
belongs to the future 2.0 programme. This report changes no source or tests.

## 1. Recommended selection and semantics

Replace the initial yes/no question and dependent log-detail setting with one
choice. Present the complete choices once above a short prompt. A proposed
wizard fragment is illustrative, not captured runtime output:

```text
Log: none · concise · normal · verbose · debug
Log level [debug]:
```

Explain the selected level and proposed destination alongside that choice, then
proceed without a second enablement question. An explicit saved choice changes
the effective bracketed default. Enter selects a logging preference only; it
does not approve a disk action. A destination problem offers a new location,
an explicit change to none, or cancellation before affected work. Never silently
disable logging because the default location failed.

| Selection | Persistent content | Required label |
| --- | --- | --- |
| none | No automatic activity-log or settings-recovery file | Logging off; terminal history is not a guaranteed persistent record |
| concise | Durable material decisions, target/effects, required warnings, stage transitions, recovery/stop, final Result/Why/Next | Filtered summary; native bodies and technical trace omitted by selection |
| normal | Concise content plus operational explanation, relevant results and bounded excerpts | Filtered operational log; full native/technical history is not retained |
| verbose | Complete application event set and all captured native output, human-readable | Full activity transcript within declared observation scope |
| debug | Same complete event set, JSONL with stable fields and reversible byte chunks | Full structured journal within declared observation scope |

Concise/normal are first-class user choices, not failed attempts at full capture.
Their filtering must be deterministic and shared with the corresponding semantic
display projection, without cursor movement, menu repaint or ANSI controls.
Do not secretly create a second full log or disk spool when a summary is selected.
Keep only the bounded working data needed for parsing/evidence. A later change
to debug cannot recreate the earlier omitted bytes.

Use distinct state fields: `selected_level`, `projection_revision`,
`coverage_kind` (none/filtered/full), `coverage_start`, `delivery_status`,
`last_written_sequence`, `last_synced_sequence` and `storage_persistence`.
A concise log can have successfully completed delivery of its selected
projection while remaining intentionally filtered. Do not label it full evidence
or turn intentional filtering into a spurious capture-failure alarm.

Verbose/debug retain the previous complete-capture design: raw bytes published
before decoding or retention, immutable events, no duplicate command bodies,
explicit stream offsets/counts, honest interrupted tails and no artificial total
history cap. [Earlier byte/sink contract][previous-output]

## 2. What RC2 currently does and why changing the default is insufficient

| Inspected RC2 mechanism | Consequence for the amendment |
| --- | --- |
| `Config.log_path=None`, `no_log=False`, `log_level="debug"` | Debug is only the enabled-log detail default; it does not currently enable recording. [C1] |
| `configure_logging()` asks yes/no, normally default no | Replace this with the single level choice; diagnostic mode's separate yes default becomes unnecessary policy branching. [C2] |
| Current `LOG_LEVELS` and `_accept()` use readable/normal/native/debug; normal/native are equivalent file projections | New concise/normal/verbose semantics need deliberate definitions and migration, not blind aliases. [C3] |
| Logging opens after target discovery, identity display and settings | Default-on alone cannot establish an early complete capture; restructure bootstrap and destination admission. [C4] |
| A 4 MiB/4,096-record prelude is retained in memory; overflow prevents opening a supposedly complete log | Preserve bounded setup and truthful overflow; no unbounded prelude or hidden spool. [C3] [C5] |
| Secure creation uses held directory descriptors, no-follow traversal, exclusive creation, mode 0600, verified owner and synchronization | Preserve and reuse these mechanisms for every selected level and default path. [C5] |
| Named file identity, link count, size, owner and permissions are rechecked | A new automatic destination must not weaken replacement/tampering detection. [C6] |
| Expected requested-log failure blocks further workload; finalization distinguishes incomplete evidence | Summary logs remain selected required sinks too. [C6] [C12] |
| Active logging enables a bounded settings-recovery sidecar | Default-on also changes automatic artifact creation; disclose it and preserve its limited authority. [C8] [C14] |
| Target changes finalize the old log and create a new target session | Replace the log-dependent transition with one invocation journal and explicit target epochs; preserve fresh authority and settlement before any target change. [C9] |
| Selection-error retry currently requires the log to be inactive | Earlier default-on capture must not turn a recoverable wrong-path selection into an unexplained exit. Separate target-selection state from logger activation. [C15] |

The existing log writer is a private supervised process, and its startup requires
a single-threaded controller. Retain this ownership constraint while changing
event delivery; adding a convenience writer thread would affect existing fork
assumptions. [C3] The original review already identifies missing event coverage
and decoding/retention limits; this amendment does not relabel current debug
text as complete structured output. [previous-output]

## 3. CLI, preferences and migration

Recommend one canonical `log_level` enum including none. Proposed CLI:
`--log-level none|concise|normal|verbose|debug` and `--log PATH` for an explicit
destination. A documented `--no-log` may remain a direct spelling of level none;
it must not retain a separate execution branch. This is a necessary usability
alias, not a second logging state machine. Reject contradictory settings in one
invocation before effects, such as `--no-log --log PATH`.

Resolution is **explicit invocation > explicit saved choice > release default**.
An explicit CLI level wins over saved level and release default. An explicit path
without a CLI level requests recording: use a saved non-none level if present,
otherwise the release default. An explicit path and explicit none in the same
invocation reject as contradictory. Display the resolved choice and its origin;
do not let an unrelated display selection alter it.
An explicit saved none or debug survives the 1.0 default transition. Keep the
policy version separate from scattered comparisons of the executable version.

RC2 preferences are explicit files containing allowlisted settings; log level
is persistable, but enabling/path selection is separate. [C7] Therefore an old
missing log path is not proof of an explicit opt-out, and an old stored debug
detail is not proof that the user intended automatic logging. Introduce a new
settings-semantics revision and a clear first-run migration notice; document the
new default and retain explicit `--no-log`. Preserve compatible choices while
requiring selection where old semantics cannot be inferred honestly.
Local logs can contain serials, paths and work-order details; disclose that in
the logging explanation, preserve private ownership, and provide a separately
identified redacted sharing copy if requested. Default-on never means automatic
upload, and arbitrary raw bytes cannot be promised universally secret-free.

Map old readable to concise only after the new summary contract is accepted.
Old native's complete-human intention can map to verbose; old normal needs an
explicit migration note because its old file projection included native bodies.
Old debug files are text, so a new JSONL stream must use a new file. Never append
new encoding/schema content to an old log. Saved settings restore no identity,
approval, coverage or interrupted worker authority.

### Declare where default logging applies

Default-on applies to operational wizard, inspect, plan and run sessions. A
plan performs no qualification/test writes, but default logging intentionally
creates setup artifacts before target admission. Those artifacts may already
have changed a later rejected candidate's backing; moving the log does not undo
that history. Help must describe these effects accurately. Pure help/version,
catalog listing and schema validation create no application output/state artifacts
by default.

**Recommended bounded exceptions:** device-free doctor and synthetic simulation
remain file-free unless logging is explicitly selected; their headers and help
state that behavior. This avoids litter from novice exploration, completion,
tests and capture generation. This is the accepted proposed command-scope contract,
not an already implemented exception. Explicitly logged doctor/simulation uses the same
writer, levels and delivery tests, labelled host-only/synthetic. Test harnesses
must always state their log intent and use disposable destinations.

Test Python bytecode-cache writes separately from application artifacts. The
thin source/archive bootstrap should disable new bytecode-cache writes before
package imports for portable/helper execution, so modularization does not quietly
scatter caches through a source download. Installed build-time caches, if any,
must be declared package-owned artifacts rather than session output.

Do not autosave every interactive preference change. Offer a deliberate save
operation, and identify whether the effective choice came from this invocation,
saved preferences or release policy. Saved off must remain easy to discover and
reverse without making it an implicit global override.

## 4. Destinations, privilege and live environments

Recommend a predictable application state directory rather than the current
working directory or installed code tree. For an ordinary user, propose
`$XDG_STATE_HOME/disktest/logs`, falling back to the verified account home's
`.local/state/disktest/logs`. XDG places logs in state storage and requires its
environment paths to be absolute; runtime/cache directories have different
lifetime/purpose. [U1] Validate the path and its backing independently; a standard
directory name is not a safety proof.

For a verified sudo invoking operator, derive the default
`<account-home>/.local/state/disktest/logs` from the account database, ignoring
inherited `HOME` and `XDG_*`. Reuse RC2's verification of sudo UID/GID/name against
account information and the chosen parent owner before assigning ownership of
the newly and exclusively created private file. The expected operator-owned
parent must actually belong to that operator. If this route expects an operator
owner but verification returns none, refuse setup or request an explicit safe
destination; never retain EUID ownership silently. This is tighter admission,
not new permission to change another account's existing files or directories.
[C10]

For direct root with no claimed invoking operator, use the separate
root-owned `/var/log/disktest` default, with private root-only directories/logs.
State that privileged access or an explicit guarded copy is required to read/share
them; do not promise automatic operator readability. Absent operator identity is
different from malformed/conflicting claimed identity: the latter stops setup
with guidance, rather than silently selecting the direct-root route.
Unknown/mismatched expected
ownership or an unusable destination requires precise setup/alternate-path
guidance, not guessing a home or account. Every route still requires positive
backing proof; a conventional user/system path does not broaden the filesystem
guard. A validated explicit destination remains available.

**First-run directory creation is an explicit implementation proof gate.** RC2's
log writer traverses existing directories and changes ownership only of its new
regular file; it does not create a missing operator-owned state tree. [C5]
Missing operator application directories must be created under verified operator
authority after safe traversal/backing checks, without changing existing directory
ownership. Until that path is qualified, stop with exact setup or alternate-path
guidance. Root-created directories left under the operator's home are not an
acceptable substitute. Verify actual operator traversal/readability, not merely
the log file's UID; parent permissions can still prevent access.

Display the resolved absolute path, level, owner and persistence classification
at startup and in finalization. Use a collision-resistant session-based basename
with the correct `.log.txt` or `.jsonl` extension. Serial/model identity belongs
inside the controlled log; consider omitting it from default filenames to reduce
unnecessary exposure and rename churn before discovery. Existing user-specified
paths remain exact: no silent renaming, overwrite or append. Automatic names can
use bounded collision retry with exclusive creation as the actual authority.

Create only the dedicated application directories after safe parent traversal,
with private permissions. Reject path races, symlink substitutions, wrong owner,
unresolved backing and target overlap; explain actionable alternatives. Avoid
unconditionally changing an existing directory's ownership or permissions.
An install/upgrade/uninstall must not create, upload or delete session logs.

### Default-on logging exposes a current filesystem coverage gap

RC2's guard explicitly accepts ext2/3/4, XFS, vfat/msdos, exFAT and ntfs3 through
its block-backing check, plus volatile tmpfs/ramfs. It refuses other or unresolved
filesystems. [C11] Btrfs, overlay and layered rescue storage cannot simply inherit
permission because the directory exists. The Linux expansion therefore needs
positive backing resolution for supported setups, including all participating
devices and relevant write paths; otherwise the default destination stays blocked.

Do not turn this into a blanket filesystem allowlist expansion. A custom path on
a proven independent filesystem, explicit none or cancellation remain clear
choices while a topology is unsupported. Noninteractive sessions return an
actionable failure before work. No fallback to an undisclosed `/tmp` log.

Live/rescue sessions may have a read-only root, overlay, no persistent home or
limited memory storage. Show whether the actual destination is persistent,
volatile or unresolved. An explicitly chosen volatile destination needs a clear
copy-before-shutdown message and preflight resource checks; do not promise that
fsync makes it survive reboot. Include swap/backing effects in the relevant
target-use analysis rather than treating a path labelled memory as universal
proof of physical independence. Persisting a log elsewhere is a separate guarded
copy operation with an exact destination/result, not an automatic upload.

## 5. Bootstrap, changes, storage use and failures

Use a **protected early invocation journal** as the preferred design proof gate.
Resolve command scope, effective level, verified caller and proposed destination
before bulk inventory. Show that logging creates a local file before a physical
target is admitted. Positively identify the destination's complete backing set,
establish its private held directory/file and retain that set as protected session
resources. Only then drain a small bounded bootstrap prelude and begin streaming
advisory/machine inventory. Do not perform extensive discovery while waiting for
the prelude to grow large enough to fail.

Before journal establishment, errors/cancellation may reach only bounded memory
and stderr; no saved-complete-startup claim is permitted. Setup uses declared
record/byte/time bounds. If backing is unresolved, creation fails or the prelude
fills, stop setup and offer another destination, explicit none or cancellation.
There is no bulk-discovery continuation, hidden temporary spool or silent logging
fallback. An explicit change to none discards only unpersisted bootstrap data;
any partial file already created remains identified and is never silently removed.

Every target/log binding, including an inspect session, requires freshly proved
disjoint physical backing. Overlap or uncertainty blocks admission; minimal
bootstrap identity/topology observations may explain that refusal but cannot
become qualification workload. Keep revalidating protected destination identity
and backing at target changes and required pre-effect boundaries. A user can
choose another target or explicitly reconfigure logging at a settled boundary;
repeated confirmations never weaken the separation rule.

Keep one invocation journal through invalid selections and safe retries after
its establishment; record cancellation before finalizing the invocation. Each
physical target has a fresh target epoch,
plan, approval and resource ownership; target history is not authority. Target
reselection requires no unresolved work/custody and does not depend on whether
the journal is active. Record both rejected choices and accepted transitions once.

Freeze logging configuration while worker custody is active. Destination, level,
encoding or none changes occur only at an established settled boundary: finalize
the old capture segment explicitly, name every retained file, record the reason
and last delivered sequence, and start a new segment/session if recording resumes.
State which history each segment covers. Newly selected debug never fills prior
summary omissions. Late enablement declares its sequence/time boundary, consistent
with RC2's existing warning that discarded earlier output is unavailable. [C13]

Retain no intentional total cap for verbose/debug. Control storage pressure by
showing file size/location, preflight free space, rate-limited low-space warnings
and bounded streaming. Estimates of remaining log size are not reliable without
known output bounds. Never silently rotate away or delete old evidence. If a
destination cannot sustain capture, stop admission and settle work safely; mark
unretained output and retain partial files. Summary levels reduce retained detail
by declared selection, not by an undocumented emergency truncation policy.

Keep no duplicate hidden full journal, compressed copy or capture bundle by
default. The current recovery companion is a small typed settings snapshot with
no execution credit, bounded to 64 KiB. [C8] Retain or redesign it deliberately,
announce its path with the selected log, and clean only owned temporary files.
None disables automatic recovery companions; an explicitly requested separate
qualification export remains independently governed. Uninstall preserves user
logs; any future cleanup command requires a concrete preview and separate action.

Every selected level is a required sink. A failed concise log is still failed
delivery of the requested summary. Preserve the existing failure/custody rules,
including slow stdout/stderr and blocked writer isolation. Successful evidence
already validated does not become a failed drive because a renderer or final
sync fails; assessment, session status, coverage and delivery stay separate.
No automatic fallback from a failed selected level to none mid-procedure.

## 6. Implementation and acceptance work

1. Freeze the single log enum, command-scope matrix, precedence and migration;
   remove contradictory opt-in/two-format instructions from active design.
2. Add source-bound tests for changed defaults, old preferences and artifact
   side effects before replacing the initial prompt and settings rows.
3. Implement safe caller/destination resolution and Linux backing support early;
   preserve private creation, exact identities and supervised file I/O.
4. Introduce raw/event capture and shared summary/full renderers, with separate
   coverage/delivery/durability state. No hidden retained raw copy for summary.
5. Regenerate actual CLI/help/settings/tutorial and log samples after the runtime
   behavior freezes, including a labelled rescue-session example.

| Gate | Meaningful cases |
| --- | --- |
| Defaults and precedence | No choice => debug in 0.9, verbose under 1.0 policy; explicit none/debug preserved; CLI wins over saved preferences; incompatible flags reject before effects |
| Command scope | Wizard/inspect/plan/run default logs; pure helpers create none; doctor/simulation obey the frozen exception; no import/completion side-effect files |
| Projection truth | Concise/normal retain required summary facts, identify intentional filtering, and create no secret full log; verbose/debug have complete event parity and original-byte tests |
| Early/late capture | Before discovery, overflow, cancelled setup, late activation, level/encoding change, target reselection and failed previous-log close |
| Destination and owner | User/verified-sudo/direct-root route resolution; hostile inherited HOME/XDG/SUDO values; account-derived sudo home; root-only access guidance; expected operator verification returning none refuses; actual operator parent traversal/readability; exact paths and collisions |
| Directory bootstrap | First-run absent app directories; absent/read-only account home; owner mismatch; symlink components and directory races; private creation under verified operator authority; no chown of existing directories or silent root-owned fallback in an operator path |
| Backing and replacement | Default user/system paths on unsupported Btrfs/multidevice, overlay/live image, read-only/rescue storage; bind mount, external journal, target alias, unknown topology; positive proof before creation/admission; file replacement and permission races; no filesystem-guard relaxation |
| Resource and failure | Disk full, low memory/queue saturation, delayed writes, blocked terminal/pipe, writer death, partial writes, interrupted sync; no unsafe release or silent none fallback |
| Artifact lifecycle | Visible log/recovery paths, None creates no automatic companion, no overwrite, upgrade/uninstall preserve logs, disposable test artifacts removed after compact receipts |
| Cross-mode invariance | Same semantic inputs/approvals/capabilities and healthy sinks yield the same actions/evidence; intentional noninteractive/sink-failure branches tested separately |

These are planned tests. This audit ran source/document inspection and link/hash
checks only. No real device, new runtime test, long log or native filesystem
qualification was executed.

## Sources

[previous-output]: ../../followup/audits/OUTPUT-AND-CLI.md
[C1]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L267-L277
[C2]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L14913-L14975
[C3]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L1555-L1665
[C4]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L15331-L15382
[C5]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L1962-L2138
[C6]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L1900-L1977
[C7]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L10984-L11024
[C8]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L2224-L2234
[C9]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L15192-L15241
[C10]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L3006-L3033
[C11]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L2960-L3003
[C12]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L15581-L15610
[C13]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L11216-L11242
[C14]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L2551-L2589
[C15]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L15547-L15561
[U1]: https://specifications.freedesktop.org/basedir/latest/
