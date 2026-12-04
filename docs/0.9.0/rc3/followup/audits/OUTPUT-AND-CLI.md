# RC3 follow-up: output, complete logs and a coherent CLI

**Status:** proposed breaking design, not implemented. **Reviewed:** 5 December
2026 AEDT. Source is dev `8f3b4aac26467ad4c93ffeb42ece45032591c8e9`, with the
unchanged published RC2 runtime at `78ca6ece36e40464babc7e9bd76958fb7a380866`,
SHA-256 `13d0681c807627d29d5c6b451ff1ba04b4b43f02c069164e7301db27922b4feb`.

The owner's new instruction permits breaking CLI/interface/internal changes and
asks for machine-readable maximal debug, complete human-readable verbose output,
independent terminal/log selection, debug as the 0.9 log default and verbose as
the 1.0 log default. This supersedes the first RC3 design's proposal to preserve
the four old output names and existing log-level equivalences. It does not turn
logging on by default or relax identity, approval, custody or evidence rules.

## 1. Recommendation

Adopt **concise, normal, verbose and debug** as four display presets. Keep normal
as the default. Do not add minimal or an intermediate normal/verbose mode now.
The important boundaries are summary, operational explanation, complete human
transcript and complete structured journal. They are not evenly spaced amounts
of text, and debug is not merely another severity threshold.

Offer **verbose and debug** as the two complete persistent-log formats. An
operator can preserve concise/normal screen output or redirect it as a summary;
the selected evidence log should not quietly omit information because the screen
was concise. Default an enabled log to debug in 0.9 and verbose in 1.0, as requested.
Explicit configuration overrides a version default; an explicit saved debug
choice must not change silently at 1.0.

Internally separate detail, encoding and presentation. Public presets keep the
interface small; they do not require exposing every internal combination as a
new flag. One event model, one byte-capture boundary and shared renderers should
replace scattered output decisions. A generic logging/workflow framework is not
needed.

## 2. What RC2 actually does

| Current mechanism | Fact and consequence |
| --- | --- |
| `LOG_LEVELS`, `EvidenceLog._accept` | Names are readable/normal/native/debug; normal/native log levels accept the same categories. Categories are display/native/debug/progress, not a complete event schema. [Source][log-levels] [Filtering][log-filter] |
| `UI.record` | Writes only to an optional log; it does not define a machine-readable terminal stream. `UI.log_native` accepts decoded text. [Source][record] |
| `CommandOutputCapture` | Receives bytes, decodes UTF-8 with `backslashreplace`, retains bounded tails and reduces successful fio materialization to the terminal frame. These are useful parser/evidence limits, not lossless full-history storage. [Source][capture] |
| Runner output path | Reads byte chunks, feeds capture, then logs/presents decoded chunks with inserted stream headings; native progress carriage returns are normalized for logging. [Source][drain] [Transformation][output-chunk] |
| Exceptional output drain | Cleanup has a distinct capture-feeding loop; a complete journal migration must cover normal reads, close tails and stop/cleanup drain, not just the usual presentation callback. [Source][cleanup-drain] |
| `EvidenceLog` | Sanitizes text, has a bounded 4 MiB/4,096-record prelude, and then streams to the selected file. It already has no fixed total file-size cap. Stage checkpoints and close synchronize output. [Prelude][log-levels] [Writes][log-filter] [Checkpoint][checkpoint] |
| `ControlInput.render` | Repaints a small owned region, keeps prior history on resize, and does not clear the whole screen. Concise can extend this existing boundary. [Source][control] |
| `UI.command` | Uses `shlex.join` for copyable commands, which is appropriate to its current Unix-shell context. Cross-platform command presentation needs a shell-labelled contract. [Source][command] |

The prior [control/debug audit](../../audits/CONTROL-AND-DEBUG.md) already
demonstrated missing terminal projections of retained provenance/recovery events.
Renaming `native` to verbose and `debug` to JSON would not repair either that
coverage gap or byte preservation.

## 3. The four display contracts

| Preset | Retained operator information | Native/output detail | Presentation |
| --- | --- | --- | --- |
| **concise** | Target, reviewed effects, required warnings/choices, accepted setting changes, starts/stops/skips/recovery, missing coverage, final Result/Why/Next and log completeness | No routine successful native bodies; show meaningful failure explanation and the affected action/command identity; details remain available | Small live region when supported, durable short decision/stage history; plain append-only fallback |
| **normal** | All concise facts plus plan rationale, selected capabilities/backends, command purpose, relevant health/test results, bounded diagnostic excerpts and clear progress | Exact effectful commands at review/launch; relevant read-only commands and excerpts as needed; no repeated healthy probe bodies | Scrollback-friendly transcript, with at most the current progress/menu region transient |
| **verbose** | Every application event in the declared complete-capture scope, including decisions, commands/API operations, dialogue, failures and technical context | Every observed command stdout/stderr byte represented once in a readable stream-labelled transcript; no excerpt selection | Human transcript; native text preserved as text where safe, controls/undecodable bytes visibly escaped |
| **debug** | The same complete event coverage, with stable fields/identifiers, exact byte payloads and complete recorded diagnostics | Every captured command stream represented once in reversible byte records; no prose mixed into the machine channel | UTF-8 JSON Lines, one versioned object per line; no color, cursor control or banners outside records |

Verbose remains human-readable even when a native tool emits JSON: that native
response is part of the transcript. Do not launch an additional human-report
command solely to make a verbose rendering prettier, or print the same response
as both raw and pretty versions. A concise interpretation may refer to the
captured command/result identity without replaying its entire body.

Normal and verbose have a meaningful boundary: normal explains what the operator
needs to understand and act on; verbose preserves the complete execution
transcript. The gap is intentional. Add another preset only if tested workshop
tasks repeatedly need a stable selection that neither mode provides. Do not add
one because a symmetric five-level list looks attractive.

### Concise is a presentation experiment with a durable history

Retain a short permanent line for each material decision/change and completed
stage. Keep transient menu focus and progress in a small owned region. Once a
choice is accepted, commit the action and relevant changed value; do not append
the whole unchanged menu again. Errors, changed permissions, missing requirements,
new target identity and the final assessment always become durable history.

Preserve the RC2 rule: warnings/details first, complete options immediately above
a short prompt with its bracketed default. Keyboard repaint must never erase the
warning that qualifies an approval. On resize or uncertain cursor position,
close the region and append safely. Plain/non-TTY/unsupported terminals use the
same semantic decisions without cursor movement.

Do not use an alternate-screen full TUI as the default concise implementation.
The owner's saved scrollback is a summary record; an alternate screen or clearing
scrollback defeats that purpose. Offer `--plain` to disable transient presentation
without changing detail. Keep input behavior and approval freshness independent
of the chosen display preset. A future full-screen interface would be a distinct
product decision with its own transcript mechanism.

## 4. Define “everything” precisely enough to test

The complete scope is **all observations and application events made by DiskTest**:
effective inputs and their origins; program/tool/platform identities; target
epochs and changes; policy/admission decisions; reviewed plans and approvals;
each command/API request and returned observation; all captured command stdout,
stderr and used stdin; prompt/message/choice events and accepted or rejected
answers; control/recovery transitions; finding/coverage/persistence decisions;
internal error type/cause/stack locations; finalization and delivery state.

This is a control/procedure journal, not a trace of every Python instruction,
kernel action, device-internal operation or raw disk sector. Record the parameters,
counts, results and evidence of disk I/O; copying all tested disk payload into
the log would create another data-collection product. A process can buffer output
internally or die before publishing it; DiskTest cannot record bytes it never
receives. These are scope boundaries, not silent exclusions from a claimed
complete capture.

Presentation dialogue means semantic messages, prompts, choices, edits and
responses, with prompt/generation IDs. Do not record the same dialogue again
because the cursor moved or a menu was repainted. Raw keystrokes are not required
to explain an accepted action; rejected/stale-input reasons and generation
metadata are. No environment/locals dump is needed: retain the explicit relevant
environment overrides and typed state that influenced execution.

Local complete logs can contain serials, paths and work-order information. Keep
the existing opt-in/private-destination model. A separately requested shareable
copy may redact those fields and must identify itself as redacted. Arbitrary
native text cannot be promised both byte-exact and universally secret-free.
If a future operation accepts a credential, its secret-field handling must be
explicit; an omitted/redacted value is identified as such rather than silently
claimed as raw-complete.

### One event; one representation per selected sink

Create an event at its owner. Each selected sink renders that event once; sinks
do not call back into event creation. Raw command payload appears once per sink,
not once during streaming and again from `CommandResult`. Later summaries reference
its command/event identity. Repeated *actual* command invocations remain separate
events even when their output bytes happen to be identical. Do not deduplicate
real observations based on matching text.

Verbose and debug use the same complete event set. They differ in representation;
there must not be a hidden family of internal decisions visible only in debug.
Low-rate progress measurements are application events; terminal animation frames
are render work. Native-tool progress bytes remain captured in full even when
the human screen updates less frequently.

## 5. The byte and event architecture

Branch at the earliest captured-byte boundary, before text decoding, sanitizing,
excerpting or parser retention. Send immutable raw chunks to the complete journal
and bounded incremental input to semantic parsers. Human renderers decode from
the same chunks with explicit encoding/escape behavior. Keep per-stream byte
offsets, command ID, stream identity, observed timestamp and capture status.

A debug journal should use one schema-versioned JSON object per physical line.
Python's JSON documentation explains that JSON itself is not a framed multi-object
protocol; explicit line framing is therefore part of DiskTest's contract. Encode
with strict finite-number handling and no duplicate object keys. UTF-8 and exact
numeric interoperability are defined in RFC 8259; define units and integer
representation in the schema rather than letting clients infer them. [Python
JSON][python-json] [RFC 8259][rfc-json]

Use bounded base64 payload chunks for arbitrary native bytes. This is reversible
for invalid UTF-8, NUL, carriage returns, partial multibyte characters and missing
final newlines. A machine record contains that byte payload once, not both a raw
copy and a redundant decoded copy. Chunk size is a transport/memory bound, not a
total capture limit. Verbose renders the same bytes with visible escaping where
terminal safety/readability requires it; debug is the reconstruction format.

Minimum record families are session/input; capability/target; plan/approval;
action-request; command-stream-open/chunk/close; API-result; prompt/response;
control/recovery; finding/evidence; internal-failure; finalization; and sink status.
Payloads are detached/frozen when published. Later target attribution or recovery
does not mutate earlier records; it appends a linked transition. The journal
sequence is DiskTest's observation order. Separate stdout/stderr pipes cannot
prove the exact original cross-stream write order; preserve per-stream order
and label the merged chronology as observed order.

Record a canonical argv array and resolved executable identity for process
actions; record typed native API name/parameters/results for platform API actions.
Do not invent a shell command for an API call. Current native subprocesses use
`stdin=DEVNULL`; record that actual input contract. If a future adapter uses stdin,
capture its supplied bytes under the same exactness rules. Python's subprocess
documentation distinguishes binary streams from text-mode conversion; keep the
capture boundary binary. [Python subprocess][python-subprocess] [Current launch][launch]

### A clean machine channel with explicit interaction

When `--display debug` selects stdout, stdout must contain only JSONL records,
including normal session start/end, parse/validation errors and help/version
responses produced after the event system is initialized. Never stream a native
child directly onto that channel. Interpreter/import failures before application
initialization remain outside this promise and must remain visible on stderr.

The recommended debug display is noninteractive: a missing required choice
returns a structured `input-required` outcome before the affected work. For an
explicit interactive run with JSONL redirected to a file/pipe, human prompts can
use a separately validated terminal channel such as stderr while the journal
records their semantic events. Do not mix both representations onto the same
terminal and call its saved buffer machine-readable. Normal/verbose display plus
a debug log is the ordinary interactive workshop combination. Host terminal echo,
shell output and merged stderr are outside the program's machine stdout stream;
a saved screen buffer containing those bytes is not guaranteed to be JSONL.
Redirecting stderr into stdout deliberately mixes channels and is not a valid
JSONL capture.

Stdout/stderr redirection belongs to the caller; it is not automatically a
path-validated evidence log. Where direct file/device descriptors and their
backing are inspectable, check them at startup and target binding/change. Refuse
every detectable target, partition or alias overlap before further delivery or
work; report through an independent safe channel when available. An unknown
downstream pipe cannot establish safe backing or durable capture. Do not certify
it as such. A selected `--log` destination still requires its own path/backing
validation, and a procedure that depends on durable logging must use that
validated destination rather than infer it from successful stdout writes.

The final qualification report remains a separate versioned snapshot, not another
name for the chronological journal. A future offline journal-to-verbose renderer
should reuse the human renderer; replay is inspection only and cannot execute
recorded commands or restore authority.

## 6. Complete files with bounded memory and honest failure

Honor the requested **no intentional total log-size or record-count cap** for a
selected verbose/debug log. No silent rotation, overwriting or deletion of old
segments. Optional segmentation may preserve every segment with an ordered
manifest; it is not needed merely to implement the initial design.

Keep memory queues, individual records/chunks, parsers and UI regions bounded.
Unlimited persistent history does not require retaining that history in RAM.
The current 4 MiB prelude and 2 MiB fio document limits must not be mistaken for
the log's lifetime retention policy. The parser may retain only the validated
terminal frame while the journal preserves every observed native frame.

Decide opt-in logging before bulk discovery/output. A small bounded prelude can
capture the initial logging dialogue, then drain once. If that prelude overflows,
mark it incomplete and restart the capture session before claiming a complete
beginning; do not invent early records or secretly spool files after logging was
declined. Verify the chosen destination and its backing storage, then reject
overlap when a target is selected or changed. Unknown separation cannot support
an effectful procedure that relies on the chosen log.
If later log activation is offered, its header must say capture starts at sequence
and time X and earlier history is unavailable. Do not label it whole-session
complete. When complete capture was selected and its bootstrap queue reaches the
bound before a safe sink is available, stop setup and resolve the destination or
start a fresh captured session; no workload starts on an unrecorded premise.

Apply bounded, supervised delivery to **every sink**, including terminal output,
slow redirected stdout, broken pipes and blocked stderr. Track each sink's
coverage start, delivered sequence and complete/incomplete/failed status. Display
writes and flushes must not block the custody loop or an independent selected log.
By default, the selected log, primary display and required interaction channel
are required sinks: failure stops new workload while containment continues. Only
an explicitly optional mirror may detach on failure, with its last delivered
sequence and loss recorded through a healthy sink; do not silently downgrade a
required sink mid-run. Emergency fallback output must itself be bounded and
nonblocking. If no output path remains, containment still takes priority.

Use an owned log writer with bounded transport and prove equivalent isolation for
display sinks. The current log writer and local-I/O
supervisor require a single-threaded controller before forking; adding background
reader/writer threads would violate that assumption. Retain a guarded process
writer or prove a platform-specific asynchronous design together with custody,
fork/handle lifetime and cancellation behavior before adopting it. [Writer
contract][writer-contract]

No sink may stall supervision while waiting on a slow destination. Queue
saturation or a required-sink writer timeout requests
controlled stop and preserves custody; it cannot cause unbounded memory growth,
silent dropping or an unsafe release to satisfy a deadline. Continue required
containment if the log becomes unavailable. Any unretained tail is explicitly
incomplete; necessary emergency messages use an independent bounded fallback.

Distinguish received, queued, written and durably synchronized sequence positions.
Define checkpoint policy at session start, important transitions, stage boundaries
and final close; do not claim that `flush()` alone survives power loss. Current
code already synchronizes at stage boundaries. Per-chunk synchronization needs
measurement because it can dominate runtime. An uncatchable kill or power failure
can leave an incomplete final record and no footer; readers recover complete
records up to the validated boundary and report an unfinished session. No log is
promised crash-proof or proof against deliberate tampering. [Current durability][checkpoint]

After a valid evidence transition, failure of its diagnostic serialization must
not rewrite canonical coverage, finding closure or drive assessment. Record
delivery/internal-session status separately and block subsequent workload according
to the requested sink's policy. This preserves the first audit's separation of
facts, permissions and projections.

## 7. A smaller, explicit command surface

The following is a **proposed command grammar**, not an available interface:

| Command | Contract |
| --- | --- |
| `disktest` | Start the interactive wizard; log choice early; no implicit approval |
| `disktest inspect TARGET` | Read-only identity/health/capability discovery, with unsupported observations explicit |
| `disktest plan TARGET ...` | Perform required read-only discovery and print the evaluated plan/effects/requirements; no test execution |
| `disktest run TARGET ...` | Execute only after the same current target, policy, approval and custody gates |
| `disktest doctor` | Host/backend capability report without selecting or mutating a test target |
| `disktest simulate SCENARIO ...` | Explicit synthetic backend through the same core path; synthetic identity visible in every format |
| `disktest list steps\|systems\|scenarios` | Existing device-free catalogs through one declarative command description |

Keep policy/preferences validation as explicit schema-specific operations, whether
exposed under one `config validate` command or their existing validation entrypoint;
do not collapse their different meanings into a generic state loader. Delay extra
verbs unless they map to a real task. The CLI and wizard construct the same typed
request and evaluated plan; they are not separate execution implementations.

Use one canonical target argument and unambiguous options such as
`--display concise|normal|verbose|debug`, `--log PATH`,
`--log-format verbose|debug`, `--no-log`, `--plain` and the distinct existing final
report request. Avoid both a public format/detail matrix and redundant `-v/-vv`
interpretations initially. `--display debug` changes stdout's data contract, not
execution permissions. Keep `allow_abbrev=False`, reject unknown/inapplicable
options before effects, and retain explicit destructive/identity confirmation.

Exact command display must be shell-specific. `shlex.join` is documented for
Unix shells and is not guaranteed correct for Windows shells. Preserve canonical
argv/native API parameters as machine truth. A human copy command must name its
shell and be generated by its tested quoting adapter; never feed the displayed
string back into execution. [Python shlex][python-shlex]

### Deliberate breaking migration

Retire old output names/aliases and flat action flags through a documented RC3
migration, not permanent parallel branches. Old invocations should fail with a
specific replacement example before target effects. If an actual workshop script
needs a transition adapter, keep it input-only with a finite removal condition;
do not retain an old execution engine.

Preferences/recovery use an explicit new semantics revision. Old normal can map
to normal and native to verbose. Old readable is a candidate for concise, subject
to its new transcript contract. Old **display** debug was mixed human output,
so silently turning it into machine stdout is misleading: migrate it to the
complete human preset with an explicit explanation, or require selection.
An old enabled debug **log** can select the new debug format in a new `.jsonl`
file; never append new records to an old plain-text file. Partial old log levels
require an explicit complete-format decision. No migrated preference restores
approval or completed work.

## 8. Implementation order and acceptance gates

1. Inventory all output producers and input/command/API boundaries; specify the
   event schema, mode matrix, complete-capture scope and migrations before edits.
2. Add source-bound tests for byte capture and mode invariance; retain existing
   evidence/custody controls and RC2 prompt cases as the behavioral reference.
3. Introduce raw-byte/event publication before transformation; retain bounded
   parser state and owned command results. Migrate producers one family at a time.
4. Implement shared verbose and JSONL renderers, complete opt-in writers and
   explicit sink status. Remove duplicate log/display paths after each migration.
5. Implement normal filtering and the concise owned-region prototype. Test actual
   PTY buffers, redirected/plain output, resize, input failure and late control.
6. Adopt the new CLI/request schema and closed preference migration; regenerate
   all docs/tutorials/images from the final versioned runtime and retire old names.

Required gates include exact reconstruction of both command streams across every
small chunk split and random large splits; invalid UTF-8/NUL/CR/no-final-newline;
simultaneous stdout/stderr; output after stop and cleanup; every command/API and
prompt/answer event represented once; identical command history/budgets/evidence
across modes given identical resolved inputs, approvals, capabilities/backends
and healthy selected sinks; valid JSONL for every application-controlled failure; independent
terminal/log selection; no automatic file creation with logging off; disk full,
writer timeout, slow/blocked stdout or stderr, broken pipes, per-sink queue
saturation, optional-mirror detachment, detectable target aliases, partial writes
and abrupt process termination;
bounded RSS with a growing multi-gigabyte synthetic log; complete stream counts/
digests and truthful missing footer; no hidden truncation; canonical assessment
preserved after projection-only failure; and unchanged fresh approval/worker
containment in every display mode. Test synthetic huge logs with a bounded test
storage budget and delete disposable output after retaining compact receipts.
Test noninteractive `input-required` and sink-failure stop behavior separately:
those intentionally different inputs/outcomes are not mode-invariance failures.

This follow-up changes interface and retention decisions, while preserving the
first RC3 audit's required ownership and correctness repairs. It does not claim
that current code already supplies complete byte journals, machine debug,
cross-platform quoting or the proposed command grammar.

[log-levels]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L1558-L1625
[log-filter]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L1911-L1994
[record]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L3726-L3756
[capture]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L4547-L4607
[drain]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L6105-L6145
[output-chunk]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L5734-L5749
[cleanup-drain]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L5918-L5974
[writer-contract]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L1644-L1665
[checkpoint]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L2140-L2194
[control]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L3429-L3485
[command]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L3873-L3902
[launch]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L6002-L6008
[python-json]: https://docs.python.org/3/library/json.html
[rfc-json]: https://www.rfc-editor.org/rfc/rfc8259
[python-subprocess]: https://docs.python.org/3/library/subprocess.html
[python-shlex]: https://docs.python.org/3/library/shlex.html
