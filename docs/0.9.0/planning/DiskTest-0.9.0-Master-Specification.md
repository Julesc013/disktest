# DiskTest 0.9.0 — consolidated master specification

**Revision 3 · 4 December 2026, AEDT · Planning and verification complete; implementation pending.**

DiskTest 0.9 should complete the common testing engine, its operator workflow and independent companion installation around a corrected execution foundation. The release is intended to establish the architecture and ordinary workflow that will be stabilised for 1.0. It must earn that status through correct results, reliable worker control, understandable decisions and named qualification evidence.

This document is the authoritative synthesis of the six supplied attachments. It replaces the original 0.9 plan and Amendment 1 wherever their implementation instructions or examples differ. The original documents remain preserved as evidence. The requirement register preserves all 117 inherited requirement IDs and adds 12 explicit synthesis requirements; the 20 R3 work packages map them to implementation. None of those counts represents completed 0.9 functionality.

**This turn performed source review, software tests, native disposable-file experiments and document synthesis. It did not change the production runtime, Git repository, installed software or a release.** The next implementation instruction should execute the work packages, without reopening settled product choices. Physical testing still needs an actual identified, authorised expendable target.

## 1. Baseline and evidence

Section key: baseline.

### 1.1 Exact starting point

The live GitHub main and dev branches were freshly checked on 4 December 2026 and both identify commit **bb5dda89f516231fb27edff3dd56f7c3e63a52c2**. The latest published DiskTest release remains v0.8.5. Its published archive digest matches the supplied DiskTest-0.8.5-python.zip. The root AGENTS.md fetch returned 404, and no AGENTS.md was present in the inspected recursive tree. Recheck current repository instructions and state before implementation; these observations do not justify resetting newer work.

| Input or component | Verified identity |
| --- | --- |
| DiskTest 0.8.5 runtime | 734,667 bytes; SHA-256 61a7d7aa81a37c7b22acb08caec9528f7530038594e5dc3457b4ea46d7151109 |
| Supplied DiskTest release ZIP | 22,600,604 bytes; SHA-256 abd83e351eb22591441e8c5c73692055c033d9882ebe8685e5d144bcb6d5c07b |
| Frozen Adaptive LSBLK runtime | 45,814 bytes; runtime version 2.0; SHA-256 7353784acbc85ce30788566a76e894ba18839371aa3825c3ba74110a260803ad |
| Frozen companion ZIP | 207,518 bytes; SHA-256 7f82119bb3205ba2aec1347e3e357f8c99d2eae5e7a885449b75d1fc0a32c367 |
| Workshop transcript | 66,430 bytes; 1,299 lines; SHA-256 f981b417e3970c34cc86a422feba3e17fcd4980124e4704e2bd584f541a84c2f |
| Inherited handoff integrity | All 70 original-manifest entries and 330 amendment-manifest entries verified; all 71 original handoff files match their retained amendment copies |

The complete six-input hashes, fresh repository responses and verification receipts are included in this package. The older “unfinished 0.8.6” account is superseded: its cited development changes are already in the released 0.8.5 baseline. Do not spend the next turn repairing a historical CI failure that was superseded before release.

Existing foundations include the common procedure, HP/HPE workshop defaults, reviewed scope, conditional extended self-tests, local ownership checks, separate coverage, protected confirmations, optional logging and settings recovery. Preserve and correct these implementations. A second planner or a wholesale rewrite would create unnecessary reconciliation work.

### 1.2 Fresh test outcome

| Activity | Fresh result | Interpretation |
| --- | --- | --- |
| Complete existing DiskTest suite, Python 3.12.16 | 1,536 methods: 1,533 passed, one failed, two skipped; zero errors | The actual extraction path exposes a command-rendering defect. This run is not green. |
| Separate rerun of the two native fio methods | 2/2 passed with locally rebuilt fio 3.39 | A supplement to the first run; it does not turn that run into a zero-skip pass. |
| Native runtime/control reproductions | 15 cases: 13 retained cases and two new process-topology controls | Assertions reproduce defects or establish controls; they are not corrected-behaviour acceptance passes. |
| New optional NVMe fallback corpus | Seven cases: four false PASS results, one valid recovery control, two correct blocking controls | A new path through the existing fallback/closure defect family. Root also replayed these seven cases; that is not seven additional unique cases. |
| Retained recovery/provenance corpus | 13 observations reproduced | Confirms ask/budget and cached-observation problems. |
| Cleanup boundaries | Three uncertain-stop cases correctly suppress mutation; clean control completes cleanup and passes | Existing correct behaviour to preserve. |
| Adaptive LSBLK focused tests | 43 passed | Tests the unchanged component. |
| Adaptive LSBLK frozen output | 160,000 main and 20,000 Unicode width comparisons passed | Two oracle runs over 18 configurations, not 180,000 independent scenarios. |
| Adaptive LSBLK process/PTY groups | 23/23 passed | Tests existing mocked native/process behaviours, not the proposed new integration. |

No physical disk, novice participant, new 0.9 UI, installer, launcher or current three-interpreter candidate matrix was qualified in this turn. Historical receipts retain their original dates and limits. Full details and reproduction instructions are in FRESH-VERIFICATION.md and the three fresh audit reports.

### 1.3 Release-blocking findings

**Mixed causes must survive recovery.** The retained async-read cases can classify mixed access/capability/I/O output as access, retry through psync and conclude PASS. A path/media-only control classifies the fault correctly but still performs the inappropriate retry. Both classification and admission need correction.

**Optional diagnostics have the same deeper problem.** A synthetic optional NVMe Identify failure containing an unsupported display flag plus Connection reset, Transport error, Medium error or Unrecovered read is already classified as path-or-media. Nevertheless, the optional fallback strips the flag, succeeds, resolves that path/media finding and allows later synthetic mutations and PASS. Input/output error and permission controls block correctly. The normal finding API records the invalid closure, so merely requiring that API is insufficient: each cause needs a valid closure rule.

**The fio process model does not match supervision.** Fresh fio 3.39 experiments show an owned forked worker outside the launched leader's session/group. The actual Runner reports paused while that worker performs 103 further regular-file reads; an explicit thread-mode control performs zero in the measured interval. A killed-leader experiment returns after 2.268 seconds despite a 0.7-second deadline without marking timeout. The measured workload is buffered ordinary-file I/O, not physical-device qualification.

**Closed pipes are not proof that work ended.** A deliberately constructed detached Python child closes stdout/stderr and continues reading an ordinary file. Runner returns status 0, declares quiescent in about 0.034 seconds and accepts a second command while the first child performs 11 more reads. The same-group control waits for completion. This establishes a generic supervision boundary; it does not prove actual fio uses that pipe pattern or that a target lock was released early.

**Expected stops lose their cause and accounting.** Foreign-open, mount, identity-change and unavailable-observer cases become generic supervision failure, as does an unexpected callback exception. Five tested negative paths omit a terminal command record and elapsed accounting.

**Long-path output changes command semantics.** The suite failure is not solely a fragile assertion. Emitted newline bytes split the proposed sudo command and its script pathname. Exact command rendering needs a different contract from prose wrapping.

The first corrective milestone must address both false-PASS routes and native actor control, including typed stops. Do not apply isolated regex additions, name-based process exemptions, or a wider watch interval as the complete fix.

### 1.4 What the workshop transcript establishes

The transcript records successful recovery from an optional SMART statistics-page failure, a completed short self-test, GPT and scratch-partition creation, and the start of a 1 GiB sample write/verification operation before the ownership stop. It does not establish completed sample coverage, full zeroing, cleanup or final health. “Zero credited coverage” is not “zero data changed.”

Historical PID 122955 and the exact deployed aliased script hash remain unknown. An owned fio worker is a reproduced compatible explanation, not retrospective identification of that PID. Do not blame a desktop service, disable it, or claim the drive failed from that record. Lines 1–748 are execution evidence; the appended analysis is a proposal. The 970 MiB / 2 GiB progress total combines writing and verification work and does not establish a 2 GiB write.

## 2. Capability, policy and supported scope

Section key: capability-and-policy.

### 2.1 Product decisions fixed for implementation

| Area | Selected contract |
| --- | --- |
| Runtime | One deployable Python file, standard library, existing direct invocation, Python 3.8-compatible production syntax and the existing supported interpreter validation matrix |
| Architecture | Extend the current OperationSpec, settings, evidence ledger, approval and Runner boundaries; one planner, one admission authority, one assessor |
| Ordinary operator | No protocol expertise required for ordinary supported work; technical alternatives are selected by bounded tested rules |
| Procedure | Capability, job requirements, permission, selected preferences and achieved evidence remain separate |
| Companion | Adaptive LSBLK stays independent and byte-exact, including runtime, configuration example, tests, receipts and original ZIP |
| Installation | One small shared installer, independent product actions and ownership, optional Bash/Zsh hooks, portable/user/custom/system choices |
| Inventory | Advisory human display; internal discovery and admission determine the actual target |
| Records | Logging and qualification-file export are explicit choices; no mandatory dossier or background file creation |
| Consent | One deliberate Yes for the displayed admissible plan or delta; consequential default No; separate default-No protected Quit |
| Recovery | Supervised same-process continuation differs from settings/context recovery for a fresh run |
| Output | Readable 60–100-column normal prose, capped at 100 on wider terminals; exact command/identifier semantics take precedence over destructive hard wrapping |
| Publication | Separate DiskTest and companion tags/assets, exact committed source, immutable collision handling, verified public bytes |

### 2.2 Preserve the accepted procedures

| Device/job class | Ordinary policy |
| --- | --- |
| Generic supported HDD | Common metadata/sample procedure and the selected required full-host work, including full zero/write where the approved policy requires it |
| HP/HPE HDD | Common sample/metadata procedure with full read by default; explicit or required full HDD zero/write remains available when otherwise permitted |
| SSD, including HPE SSD | Common sample/full-read procedure; eligible explicitly selected discard; no silent whole-device overwrite expansion |
| EMC/Sun/specialist/customer job | Supported common work plus genuine evidenced destination acceptance requirements; a brand alone does not establish a physical inability |
| Unusual exposed block/protection format | Permitted discovery/diagnostics and precise operation-specific limits; no new 520/528-byte surface backend or incidental format conversion |

The HPE difference is a workshop policy, not a manufacturer-wide write prohibition. GPT/filesystem lifecycle does not satisfy a required RAID-controller create/delete procedure. Full write can make another read unnecessary under a selected policy, but cannot populate read evidence. Preserve explicitly independent required tests.

Do not call 4Kn and 520/528-byte data/protection arrangements the same support problem. Say “unsupported by this DiskTest backend” where that is what is established. Unknown protection/security/ownership is not resolved by consent.

### 2.3 Conditional extensions

Direct NVMe state/result/health queries, selected read-only HBA topology adapters, cooperative block-node locking, exact-range diagnostic rereads and optional controller resource limits require actual fixtures and qualification. Record a decision for each: implemented with named evidence, or disabled/deferred with the evidence gap. They are not open-ended promises of universal hardware support.

Existing native NVMe self-test initiation already exists. Preserve and qualify it. A new query/result adapter addresses a demonstrated polling limitation; it is not a duplicate initiation backend. Retain non-wait initiation and owned polling, because upstream wait mode gives SIGINT an abort meaning.

Controller awareness is required for honest effect scope; automatic performance scheduling is conditional. Preserve ordinary independent-drive parallelism. Do not infer bandwidth, power, hotplug safety or remote exclusivity from topology alone.

## 3. Evidence and verdicts

Section key: evidence-and-verdicts.

### 3.1 One set of facts and decisions

Use validated records at the boundaries being corrected, without a parallel model. At minimum retain:

| Record | Required meaning |
| --- | --- |
| Target context | Full identity, endpoint/namespace/controller scope, geometry, device-node binding, connection epoch and relevant current state |
| Observation | Unique ID, command/source/tool identity, actual capture times, raw-response reference, typed values/units, completeness and explicit unknown/unsupported/inaccessible states |
| Command contract | Exact argv construction and validation, effect, range, prerequisites, process model, deadline/stall policy and completion predicate |
| Requirement | Named/versioned acceptance profile, required evidence, applicability and whether it is mandatory, conditional or optional |
| Approval | Exact target/effect/range/alternatives/preservation scope, policy/plan fingerprint and confirmation event |
| Finding | All material causes, source observation IDs, affected scope, severity/attribution, lifecycle and cause-specific resolution evidence |
| Decision | Proposed action, admissibility/reason, required freshness, effect equivalence, consent and budget requirements |
| Completion | Exact successful coverage/persistence/firmware/metadata evidence, command identity and target epoch |

Selection, permission, requirement and completion are different states. A missing value is not zero. A vendor-normalised attribute is not a universal threshold. An old self-test entry is not a fresh completion. A failure to collect a diagnostic is not automatically a device fault.

Every public result must derive from the same assessment. UI labels, optional files and exit codes may not calculate their own result from strings.

### 3.2 Coverage rules

Track host reads, host writes, expected-data comparisons, sample integrity, persistence barriers, firmware tests, deallocation and metadata lifecycle separately. Store integer byte ranges and geometry. A convenient representation is half-open logical byte ranges with checked bounds; use an explicit conversion where a native tool reports sectors or inclusive endpoints.

Reject negative, overflowing, misaligned, duplicate, overlapping double-counted, stale or malformed completion. Initiation, progress, partial output and command status zero alone do not establish the full required range or persistence. Comparison may satisfy the corresponding read requirement only through an explicit acceptance rule and validated readback evidence; it does not manufacture missing write evidence.

A write that starts can alter data even if it earns no completion credit. Distinguish confirmed effects, possible effects and unknown final state. A final report must not turn an incomplete write into zero change or infer that cleanup rolled it back.

Cleanup has three separate properties: required for the procedure, currently admitted, and verified complete. Existing guarded cleanup is correct in the tested uncertain-stop cases and must survive consolidation. No unconditional teardown writes in a finally block while identity, custody or workload activity is unresolved.

### 3.3 Verdict classes and compatibility

| Friendly class | Meaning |
| --- | --- |
| PASS — Required tests completed | Every mandatory applicable requirement in the reviewed profile is satisfied and no unresolved disqualifying/material finding remains |
| FAIL — Established failure | Evidence establishes a disqualifying test/device failure under that profile, with its actual scope and attribution |
| Not finished — Named missing evidence | A required conclusion remains unavailable because of interruption, access, connection, ownership, support or external acceptance limits |

PASS does not promise future reliability. FAIL does not mean every component is broken. A path-only fault must not become a device FAIL. Reduce avoidable incomplete runs by exhausting applicable authorised routes, while retaining the truthful third class.

The existing outcome_exit implementation relies on verdict strings. Separate a stable canonical result/disposition from its friendly heading before changing those headings. Preserve existing externally observable exit meanings: PASS 0; existing inventory/transfer dispositions 4; interruption/incomplete dispositions 130; existing limited/hold dispositions 3; other established errors/failures 2. Startup argument or privilege errors also use their existing paths and must not be reported as failed physical drives. Maintain exact compatibility fixtures instead of assuming every nonzero exit has one meaning.

## 4. Command and process control

Section key: command-and-process-control.

### 4.1 Every native backend owns a finite process contract

Inventory every command builder and every direct Runner.run call. Declare the finite supported modes: a single process, threads, qualified same-session helpers or an explicitly qualified containment mechanism. Record how the actual I/O actors are recognised, signalled, observed and accounted for. Reject unsupported configurations before effectful work.

Explicit fio thread mode is the preferred narrow candidate supported by the present experiment. If selected, update builders, strict argument validation, preview, approval fingerprints, tool capability checks, provenance and tests together. Never strip a flag before validation in production because an experiment used that seam.

Qualify real pinned-descriptor use, front/tail write-and-verify, full comparison, synchronous and advertised asynchronous read engines, direct-I/O combinations where supported, completion, pause/resume, termination, leader loss and timeouts. A buffered psync read experiment is not sufficient qualification of the shipped commands.

Do not build a general daemon supervisor merely to support an avoidable backend mode. Conversely, do not claim arbitrary descendant containment from thread mode, a periodic PPID scan, an executable name, a private lock or empty pipes. A backend that genuinely requires escaping processes needs its own enforceable containment design and environment claim.

### 4.2 Runtime state must follow actual activity

| State | Allowed meaning |
| --- | --- |
| Running | Registered work can submit I/O within the approved contract |
| Pause requested | Control was requested; cessation of submissions is not yet established |
| Submission paused | Every registered actor that can submit work is paused under its qualified contract; previously queued/device-autonomous work may continue |
| Stop requested / stop pending | Termination is in progress or activity remains unknown; no replacement workload or success credit |
| Quiescent under the backend contract | Registered userspace activity has ended or reached the defined safe boundary, with relevant lower-layer uncertainty accounted for |
| Completed | Quiescence and exact completion evidence meet the operation contract |
| Interrupted / failed | Termination state and incomplete effects are recorded; no false completion credit |

Deadlines and cancellation remain active after leader loss. Closing output pipes, stopping a leader or waiting a grace period cannot independently establish quiescence. Unknown actors block replacement work, effectful cleanup and a normal “all stopped” conclusion.

Within a controlled live session, retain the custody resources needed by the supported contract while activity is unresolved. Do not promise that a process can keep its locks after SIGKILL, a host crash or power loss. Those events are outside the same-process recovery guarantee; restart requires fresh discovery and settings-only recovery.

### 4.3 Typed stops and complete command records

Preserve distinct typed causes for competing access, mount/holder/swap conflicts, identity/geometry change, device disappearance, unavailable observation, thermal limits, operator interruption, native I/O failure, output/log failure and unexpected supervisor exceptions. Retain the first cause and any cleanup failure rather than replacing one with the other.

An admitted command that actually launches gets one terminal event after established termination. Record observed or explicitly unavailable exit status, real elapsed/native/pause timing, result completeness, partial output, stop requests, cause set and final actor state. An admission refusal is not a launched command. An unresolved command gets a pending/unresolved record, not a fabricated finished event.

Capture bounded actor evidence at detection time: PID plus start identity, relationship, PPID/PGID/SID where relevant, executable/comm, UID, endpoint, descriptor and access flags, disappearance/reuse races and unreadable fields. Escape untrusted display data. Do not collect arbitrary environments or unrelated arguments. Read-only open mode is useful evidence, not a universal exemption for management endpoints.

### 4.4 P0 acceptance corpus

The correction must positively exercise the old mixed async cases, the correctly classified retry control, new optional NVMe mixed cases, valid capability-only recovery, native fio ownership/pause/deadline cases and the constructed closed-pipe overlap. Add changed-identity, incomplete capture, partial-effect, timeout, unknown-actor and cause-order controls. Reject false PASS and inappropriate follow-on workload while proving the legitimate recovery actually executes.

For worker control, observe the workload actor and submissions or another positive activity witness. A screenshot containing paused, eventual successful output, or a stopped parent is insufficient. Preserve real competing-openers and same-group controls so a fix does not silently disable ownership enforcement.

## 5. Remedies, retry policy and recovery

Section key: remedies-and-recovery.

### 5.1 Central admission and cause-specific closure

The shared remedy decision must run before any fallback launch or finding closure, including optional diagnostics. Its inputs include the complete original result, all material causes, current target and actor state, reviewed alternatives, effect/range, evidence equivalence, recovery preference and remaining budget.

The order is: preserve the observation and causes; establish prior activity/effects; apply non-waivable current-state gates; determine exact eligible remedy; apply mode/consent/budget; reserve the attempt; execute the validated contract; assess its evidence; close only the causes that the evidence legitimately resolves. A later success can resolve a display-flag incompatibility without resolving the original path/media cause.

Interpret actual protocol/result structure where available. Context matters: historical log entries, negated findings, quoted user identifiers and diagnostic examples are not automatically fresh faults because a word matches a regex. Preserve conservative handling of genuinely contradictory/incomplete output without turning unrelated text into a false device FAIL.

Document every fallback entry point and make the shared guard mandatory. A common helper that some callers bypass does not meet the requirement. Audit finding creation, mutation and resolution as well as command dispatch.

### 5.2 Bounded registry

| Trigger | Permitted response | Boundary |
| --- | --- | --- |
| Unsupported optional page | Supported narrower query; reconcile required fields and retained optional gap | Mixed faults, invalid checksums, contradictions or absent required fields remain unresolved |
| Proven unavailable/incompatible tool feature | Select a verified available equivalent adapter | No automatic package installation or arbitrary executable string |
| Proven pre-transfer read-engine rejection | Approved equivalent read backend and exact range | No I/O fault, ambiguous partial effect, unknown actor or stale admission |
| Required host pass unavailable | Independent permitted work and reviewed firmware alternative | Firmware evidence does not satisfy the missing host requirement |
| Recognised temporary readiness state | Protocol-specific bounded wait/recheck | No generic assumption that all access/NOT READY errors are transient |
| Exact failing read range | Separately justified bounded diagnostic reread | Preserve failure; no uncontrolled full-disk stress or repair write |
| Path/controller uncertainty | Bounded diagnostic evidence to improve attribution | No automatic resets, drive-failure invention or erasure of evidence |
| Target vanished/replaced | Stop effects; guided rediscovery with fresh target context | Same path text does not restore authority |
| Supervisor/output/evidence failure | Contain work and record the failed contract | No replacement workload or completion credit from missing evidence |

Each route declares time and attempt bounds, equivalent evidence, disqualifiers, current observations, scope, completion and consent. Avoid cycles for the same cause/target epoch. Ordinary host-I/O duration is governed by its own timeout/stall contract rather than consumed as diagnostic retry time.

### 5.3 Recovery mode and budget meaning

| Setting | Required behaviour |
| --- | --- |
| Auto | Execute an admissible already approved alternative within bounds; explain it concisely |
| Ask | Obtain one explicit decision before optional recovery; do not silently become Auto in unattended mode |
| Stop | Suppress optional recovery while preserving mandatory containment, current-state checks and evidence preservation |
| Zero optional budget | No optional retry, syntax fallback or investigation may bypass the zero |
| Positive budget | Reserve and debit attempts consistently; show exhaustion and retain failed-attempt evidence |

Preserve the current preference default of two additional attempts and existing valid range 0–5, but make the meaning explicit: an additional optional recovery command after a failed logical attempt consumes a route allowance and the shared run allowance. Bind the route allowance to the original logical failure and target epoch; selecting another adapter cannot reset it. Routes may have a smaller declared cap. Initially preserve the existing shared limit formula, min(16, 8 × retries), and document it; any change needs a deliberate compatibility decision and migrated settings. Mandatory safety/termination work is exempt from this optional budget. That exemption cannot reclassify an optional fallback as mandatory merely because its desired evidence is required by the overall procedure. Initial capability-selected planned work is not a retry; a failed command cannot evade accounting by renaming its replacement “investigation.”

Do not charge a declined ask as an executed attempt. Reserve immediately before launch under the same decision; define and test reservation release for an admission refusal before launch, and consume an attempted launch that reaches the command boundary. The original result remains recorded regardless of whether the retry launches.

### 5.4 Fresh-run recovery and settings migration

A retained settings record may restore selections and previous-run context after validating schema, ownership, path, size, mutation, identity, geometry, protection/security and current policy. It grants no old consent, exception, coverage, offset, PASS or workload ownership. Show record age, matched target, prior stage, stop cause and possible earlier modifications.

If 0.9 changes fields or semantics, explicitly migrate supported old versions or reject them with an actionable explanation. Keep recovery, preferences, qualification exports and doctor inventory as separate schemas. Do not silently reinterpret an old retry value, weaken current mandatory work, or recover from whichever same-named log happens to exist.

Same-process resumption can retain valid completed evidence only where continuous supported custody/current state still establishes its validity. A stopped partial writer is not automatically replayed. A reconnect creates a fresh target context and invalidates affected authority. True cross-process continuation remains deferred.

## 6. Identity, ownership and physical actions

Section key: identity-and-ownership.

Bind full capacity/geometry, stable identifiers where available, device-node identity, endpoint/controller/namespace scope, protection/security state and connection epoch. Handle blank/duplicate identifiers. Revalidate after reassignment, hotplug, resets, namespace changes or contradictions; never reuse a path solely because its spelling matches.

Controller-wide commands need controller-wide relevant ownership/activity checks. Parent, scratch child and management endpoint checks remain distinct. Preserve alias conflicts and overlapping effect conflicts. Cooperative local locks and proc observations are not remote SAN fencing or an atomic exclusion of every privileged program.

An identified transient pre-mutation probe may finish within a bounded settle window followed by the full admission gate. During active work, establish containment and an eligible state before waiting/rechecking. Do not let an active writer continue while hoping another opener disappears. Do not kill foreign actors, exempt friendly process names, disable services or ignore all readers.

Evaluate systemd-style block-node flock only as an optional tested coordination mechanism. It differs from the private lock file. Specify parent/alias scope, lock order, phase-specific release, descriptor inheritance, udev deferral, child discovery and tools' own locks. Avoid waiting for an event while holding a lock that prevents it. udev settling is not a proof of desktop/remote exclusivity.

Guided physical recovery names the prerequisite and the appropriate bench procedure. Software detach does not establish electrical hotplug safety. After a physical change, rediscover and review any material delta. A historical device path or model from the transcript is not authorisation for a new destructive run.

## 7. Operator interface

Section key: operator-interface.

### 7.1 One semantic interface, two input modes

A small standard-library Panel/Action/Setting projection consumes the evaluated plan. It declares purpose, target, allowed actions, shortcut labels, current focus/default, parent view, effective values, availability and consequences. Keyboard and line-input modes translate the same actions; neither computes scope or approval independently.

Keyboard mode is used only where terminal capability supports it, with an explicit line-mode option. Arrows and Tab move visible focus; Enter activates the selected item. A mnemonic alone focuses an action and never grants consent. In line mode, visible short/full commands are submitted with Enter. Colour preference is independent of input mode, and redirected output receives no terminal controls.

Use Options, Details, Change drive, Help and Quit beside the scoped Yes/No decision. Options contains Test coverage, Run behaviour, Display and recording, and a visible Advanced view. Details exposes the purpose-based plan, exact planned commands and observations. Existing full-word expert commands remain aliases to the same semantic actions where applicable, rather than separate hidden routes.

### 7.2 Definitive input semantics

| Context/input | Result |
| --- | --- |
| Start/material delta, safe initial focus | No is the visible default; bare Enter grants no new authority |
| Fresh selection of Yes followed by Enter | One approval of the exact displayed admissible scope; no second Start confirmation |
| No at a pending start/continuation | Open protected Quit? |
| No/Enter/Escape at Quit | Return to the exact pending decision/session with safe focus |
| Explicit Quit action | Open protected default-No Quit; affirmative completion uses supervised shutdown |
| Escape in a nested view | Return one declared level or cancel the uncommitted draft |
| Escape at root review | Stay at root review; there is no hidden parent or implicit Quit |
| Escape during work | No silent cancellation or exit |
| Optional completed-stage pause | Enter continues already approved work after required checks; no extra typed Yes |
| Ctrl+C in a running session with usable interactive input | Open/retain supervised interruption controls; repeated Ctrl+C cannot become accidental exit |
| SIGINT without usable interactive input | Request orderly stop/containment; no prompt or new work |
| EOF/HUP/TERM or lost terminal | Bound stop requests, escalation and observation; finalise only after supported termination, otherwise retain stop-pending/unknown state; no unanswerable prompt loop or new work |

The root-Escape rule supersedes the contradictory stored preview check. Repeated Enter cannot approve or exit **without a fresh affirmative selection**; deliberately selecting Yes and then pressing Enter is intended consent. New consequential context resets focus and input generation. Discard obsolete queued events, and prevent pasted text from becoming multiple approvals. Bracketed paste is data in appropriate fields. Unbracketed input cannot always be identified as paste; do not claim otherwise.

Decode Escape sequences atomically and account for latency, partial arrivals and resize. Tab cannot be normalised into a blank answer. Restore terminal state on ordinary exits, handled exceptions and catchable signals; SIGKILL/power loss remain outside that guarantee. A bounded control/escalation policy does not promise a bounded time to actual termination of kernel-blocked I/O. Preserve truthful pending state and custody under the supported live-session contract when termination cannot yet be established.

### 7.3 Review and settings

For named ordinary fixtures at 60/80/100 columns and 24 rows, keep target identity, destructive effect, safe default and available actions visible together. Full identifiers remain inspectable and the physical match must be unambiguous. Longer procedures use Details. Do not create an extra menu click whose only purpose is to ask the already explicit Start question.

A setting displays requested preference, effective value, reason/policy source and editability. A required full read says Required by this procedure rather than offering an ineffective default-No toggle. Show conditional short/extended firmware behaviour as it will execute. Required/conditional/optional/unavailable are plan states; completed/failed/interrupted/not-run are execution states.

Visible numeric peers, if used, are consecutive display aliases bound to a snapshot and stable semantic IDs. Hidden rows must not remain accepted selections. A nested editor returns to its actual caller and restores relevant context/focus. Changes show a concise before/after consequence and invalidate affected approval. Expert omissions do not erase the job's original requirements.

Log detail is inactive when logging is off, except a clearly labelled future preference. Exploring it does not create a file. Enable recording is an explicit action with destination and recorded identity shown first.

### 7.4 Target selection and session changes

The internal selector shows model, capacity, transport, identifying information and current-use status. It can filter and assist; it cannot infer the intended physical device. Bind a selected index to the displayed snapshot, then rediscover/revalidate. Retain direct path/stable-identifier entry.

Avoid two full inventories: the external LSBLK table is prelaunch help, while the internal picker supplies selection and authoritative identity. Shared information can be compact, but never scrape external human output into target permission.

Select a concrete Change drive lifecycle for 0.9: before execution, finalise the old target-bound session/log and open a distinct reviewed target session in the same UI. Preserve the old record and clear target-bound approval/evidence. After work begins, Change drive is unavailable until the current operation reaches the required supported termination/current-state boundary; unresolved activity cannot be hidden behind a new target. If closing/rebinding a log fails, explain that state and offer the explicit protected exit/restart path. Back is never a hidden process exit.

### 7.5 Presentation and exact commands

Use readable emphasis, restrained colour with textual meaning and light/dark/monochrome controls. Essential choices cannot depend on faint grey or colour alone. Redraw only active controls/progress; retain accepted changes, approval, relevant transitions and final outcome in terminal history. A mandatory alternate screen that erases the only record is unsuitable when logging is optional.

Normal prose adapts to 60–100 columns and caps at 100. Unbreakable exact identifiers and copyable commands need a semantic exception: preserve their bytes/quoting in an explicit exact-detail view or valid shell-safe representation. Never insert whitespace inside a pathname to meet a cosmetic cap. Test copied argv meaning with long paths, spaces, Unicode, quotes and metacharacters as well as narrow/plain layouts.

The stored HTML preview source is absent from the supplied attachments and its browser/native-keyboard behaviour was unverified. Its partial markup/receipt is historical design evidence, not a working deliverable or acceptance test. Implement and test this textual contract in real PTY sessions.

## 8. Reporting, provenance and progress

Section key: reports-and-provenance.

### 8.1 Result first, detail on demand, actionable ending

On stop/completion show outcome, exact cause, target, activity/custody state, confirmed/possible changes, achieved/missing coverage and the next admissible action first. Details may expand the ledger and native evidence. If detail follows in normal output, end with a compact result/next-action footer rather than duplicating the whole report.

Use the same assessment for terminal, optional qualification file and exit mapping. The report is a versioned public qualification format with report type, schema version, runtime/tool identities, profile/plan identity, integer coverage, causes, observation provenance and final layout/activity. It is distinct from existing doctor JSON and private recovery. Preserve doctor JSON and existing machine streams. This scope requires opt-in file export; a new streamed JSON protocol is not implied.

Saving after a run can export retained evidence, but must disclose unavailable earlier detail. It cannot reconstruct a full unrecorded native log. Protect destinations using the existing target-storage, ownership, collision and path checks; no silent overwrite. A save failure keeps the displayed assessment and has a separate evidence-delivery status. If the job requires a report, the unmet delivery requirement remains explicit and can prevent job qualification without becoming a physical drive defect.

### 8.2 Observation time is not display time

Keep actual command/capture IDs, start/end times, source argv/status, target epoch and completeness. Planned commands are labelled planned. Cached observations are labelled captured with relevant age. Rendering old text does not create a new executed command or fresh final-health observation.

Deduplication groups repeated presentation only within matching observation/context rules. Equal text from different targets/epochs is not one observation. Preserve original optional-page failures and successful narrower query evidence, but present a recovered compatibility issue as one compact note instead of repeating a prominent stale warning.

### 8.3 Progress quantities

Show current stage/phase, target, elapsed time, completed/required work where known, useful throughput and a cautious ETA. Distinguish queue, device wait, firmware activity, paused submission, investigation, stall and finalisation. If progress is unavailable, say so with the last observation; do not invent a percentage.

A sample's write-plus-read total is labelled as such. Verified and persisted mean accepted evidence. A maximum deadline is not expected completion time. Summed native subprocess duration is not total autonomous drive-active time. Rate-limit ordinary terminal updates and use bounded milestones when redirected.

Break an active progress line before warnings/prompts/results. Retain a minimal emergency stderr route if the renderer/logger fails. Formatting and input must not delay containment.

## 9. Adaptive LSBLK and launch behaviour

Section key: launcher.

### 9.1 Frozen component and configuration

Preserve all 30 supplied members and the original ZIP byte-for-byte. Keep runtime version 2.0; identify a separate proposed 2.0.0 distribution under adaptive-lsblk-v2.0.0. Record package/runtime versions and original hashes in outer metadata. Do not edit the runtime literal, regenerate golden fixtures or rebuild the original ZIP under its existing identity.

Preserve configured columns/order, trees, truncation, colour, Unicode, native passthrough, live mode and width behaviour. DiskTest's 100-column prose rule does not apply to LSBLK. Preserve explicit config, LSBLK_AUTO_CONFIG, existing XDG/default precedence and LSBLK_AUTO_REAL. Ordinary --version delegates to native lsblk; --auto-check failure for missing optional columns is not a forced-upgrade signal.

The original companion README remains unchanged, including its standalone manual alias advice. Current integrated reuse-first setup instructions belong outside the frozen directory and explicitly govern the new installer.

### 9.2 Narrow automatic inventory

Automatic listing occurs once for bare interactive disktest with zero engine arguments and suitable input/output terminals. All argument-bearing and noninteractive calls skip it by default, including help/version, explicit targets, simulation and machine output. Provide an explicit separate launcher action/preference for other interactive inventory requests. Forward engine argv boundaries, stdin and exit status unchanged; do not duplicate the engine parser.

Portable/executable launch uses an explicit configured/managed/verified sibling provider. Optional Bash/Zsh hooks can invoke the deliberately selected current-shell alias/function. An executable cannot inherit arbitrary parent aliases. Do not source entire startup files, eval interpolated paths/argv, or auto-execute a discovered current-directory script.

On ordinary listing failure, use a bounded chain: selected provider, independently resolved native lsblk with supported explicit columns, minimal sysfs inventory, then a concise unavailable notice and engine launch. No mandatory privileged fdisk stage, automatic live mode, network lookup, repair or update. Reap/contain each attempt before another; unknown provider activity blocks automatic overlap/escalation.

Ctrl+C, TERM, HUP, EOF and terminal loss are cancellation/control events, not ordinary provider failures. They cannot unexpectedly start a privileged test. Once the engine begins, its own supervised interruption contract applies.

### 9.3 Privilege and shell boundaries

User shell providers run before elevation. An already elevated launcher must not execute user-writable providers/interpreters/config-selected programs or load user startup files as root. It can skip convenience inventory or use a deliberately trusted administrator-managed route. SUDO_UID alone does not establish the trust of arbitrary inherited environment/configuration. Preserve explicitly chosen direct/sudo use; add no setuid helper or sudoers change.

Resolve the real native utility independently of wrappers/aliases and guard recursion/re-entry. Test alias parse-time capture, function reloads, native backend overrides, paths with spaces/Unicode, empty arguments, option-like operands, unavailable interpreters, redirection, signals and exact status propagation. Do not leak shell options, traps, working directories, global variables or positional state into the parent shell.

An arbitrary shell function that cannot be supervised within the provider contract may be declined with a direct-path/native alternative. Do not claim support for every possible user shell program.

## 10. Installation and product ownership

Section key: installer.

Use one small installer with DiskTest, Adaptive LSBLK or both actions. Support portable extraction, custom Scripts directories, per-user and administrator-managed system destinations. Shell activation is separately selectable per product for Bash, Zsh, both or neither. Terminal-specific preference is explicit profile activation, not inference from emulator names.

Reuse an existing selected provider first, including older or locally modified working versions. Reference it as externally owned. DiskTest installation/update/uninstall cannot replace the companion, rewrite its config, take its alias or delete its files. Companion installation and update remain separate explicit actions.

The preview shows destination, product versions, exact owned file actions, external references, interpreter/provider/config source and shell edits. Record a versioned manifest with hashes and ownership, managed blocks and backups. Settings never persist a destructive target approval.

Stage and verify before activation. Use atomic replacement where it actually applies and a small recoverable transaction journal for the multi-file sequence. An atomic rename is not a universal multi-file/cross-filesystem transaction. Detect concurrent installers and changed destination/startup files; preserve local edits rather than overwriting them on rollback. Refuse unsafe archive traversal/symlinks/member surprises before managed extraction.

Uninstall removes only owned, appropriately unchanged files and managed integration. Handle modified owned files with a conflict record/review, never blanket directory deletion. Remove common support only when no retained installed product depends on it. A rollback of DiskTest cannot roll back an independently updated companion. Test interruption before/after activation, partial rollback, portable relocation, permissions and path ownership.

Support offline/local packages first; optional online acquisition uses exact product release tags/assets and verified expected manifests. Network failure leaves the working installation usable. Hashes detect corruption against a selected expected identity; do not describe an unsigned local checksum as authentication. No downloaded shell pipe execution, startup updater or mandatory package-manager framework.

## 11. Validation and qualification

Section key: validation-and-qualification.

### 11.1 Layered acceptance

| Gate | Required evidence |
| --- | --- |
| G0 — Intake | Actual source/branch state and instructions, immutable inputs, no overwritten intervening work, release-trigger inspection |
| G1 — Correctness | Both mixed-fault routes, process/control corpus and typed-stop accounting corrected; legitimate recovery and real foreign-user controls retained |
| G2 — Core behaviour | Exact evidence/profile/approval/recovery/budget/cleanup rules, parser disagreement and boundary cases, one result model |
| G3 — Interface/integration | Real PTY input paths and line mode, long-path command semantics, installer/shell/product isolation, frozen companion equality, no machine-output contamination |
| G4 — Candidate software | Required interpreter matrix, full actual-candidate suite, CLI scenarios, real supported native command/file tests, package extraction/rebuild, final runtime-bound captures and source-bound receipts |
| G5 — Named qualification | Authorised representative hardware and unassisted operator tasks for the support/maturity claims being made |
| G6 — Publication | Authorised exact source, immutable tags, coherent assets/checksums/receipts, verified public download and product/latest routing |

Known correctness/control defects cannot be waived to meet a date. When G1–G4 are complete but required external G5 evidence is missing, finish the software and deliver a clearly labelled candidate with those gates open. Use an authorised prerelease route if requested and supported; do not merge into automatic stable publication or label stable 0.9/1.0 qualification complete by pretending the external evidence exists.

Conditional adapters lacking their own evidence remain disabled/unadvertised. This is the planned conditional boundary, not silent deletion of required core work. Report exactly which required, conditional and deferred rows are closed.

### 11.2 Tests must prove the relevant branch

Use original anonymised native fixtures where available and label synthetic alterations. Add positive execution witnesses and negative boundaries; a test that never reaches the fallback proves little about its guard. Do not merely assert the word paused or count methods.

Keep the existing Python 3.8/3.12/3.15 matrix, actual CLI simulations, process/signal/PTY paths, native ordinary-file checks, source/capture provenance and deterministic packaging. Test 512/4096 geometry and tails, large integers, malformed/truncated results, status combinations, stale self-tests, device replacement, duplicate identifiers, controller scope, fault combinations, exact cleanup, capture failure and repeated events. No real device enters automated tests without separately identified authority and containment.

Include real arrow/Tab/Escape input, repeated Enter/Ctrl+C, bracketed paste, typeahead, EOF/HUP/TERM, latency/resize, colour-disabled/dumb/redirected output, long exact tokens and output failure. Test every actual recovery mode/budget and installed-provider privilege route. The inherited 52 integration cases, 54 UX cases and new 18 UX/integration additions are proposed cases until implemented/executed.

Zero false PASS, zero false device-FAIL and zero avoidable abandonment are gates in the declared deterministic corpus. They are not estimates of field accuracy. Retain disagreements instead of relabelling ground truth to match DiskTest.

### 11.3 Useful optimisation

Measure before and after against the supplied 0.8.5 behaviour using fixed workloads, source/tool identities and the same environment. Record startup/query counts, observer cost, command-control response, output volume, capture memory and native transfer work separately. Keep the existing relevant performance gates; do not invent an unmeasured percentage target.

Prioritise duplicate stable queries, repeated static presentation and redundant passes whose requirements are already satisfied. Cache tool/immutable facts under identity/version; refresh mutable ownership, mounts, firmware activity, health and topology at effect boundaries. The observer already deduplicates mount namespaces; do not count that as a new change.

Use bounded and cancellable observations under process/FD churn and denied access. Do not improve an overhead benchmark by weakening safety sampling. Compare representative repeated trials with noise/range disclosed; ordinary-file timings do not establish physical drive speed.

### 11.4 Physical and first-use acceptance

Name the advertised bench envelope: device/media/protocol, controller/bridge, firmware, OS/kernel, tools, exact runtime/package and acceptance profile. Use representative authorised expendable HDD/SSD and relevant SATA/SAS/NVMe/HPE paths, independent targets and alias/controller conflicts. Reproduce the reported workshop pattern with actual process identity evidence after software corrections. Do not infer transport or hotplug capability from model names.

For usability, use a small formative pilot, initially around five unfamiliar operators if available. Give a task without an interface tutorial: select the physically intended disk, explain what will change, use defaults, find an option, return safely, interpret a stopped result and choose its valid next action. Simulated tasks can be used for the interface; hardware effects remain separately controlled.

An unintended destructive start, unconfirmed quit, wrong-target selection or interpretation of incomplete as PASS is a promotion blocker. Record assistance, mistakes and sample limitations. Five people or thousands of synthetic comparisons do not substantiate 99% safety/accuracy. The absence of participants is an open evidence gate, not a reason to pretend screenshots prove comprehension.

## 12. Releases and recoverable implementation

Section key: releases-and-checkpoints.

### 12.1 Work order

Use the companion R3-WORK-PACKAGES.md for 20 coherent increments. The first four preserve regressions and correct mixed causes, actor supervision and typed terminal records. Then repair provenance/recovery controls; consolidate common contracts, policy, adapters and remedies; complete ownership/reporting; implement UI; complete launcher/installer/product publication; qualify and release.

Independent installer/companion work can proceed on isolated branches in parallel. Core autonomy/UI integration waits for the first correctness gate. Keep commit boundaries coherent; 20 is a dependency/checkpoint map, not a requirement to artificially split or squash work.

One deliberate red-regression checkpoint is allowed and must be labelled unreleasable. Scope the first green milestone to its named P0 corpus and preserved relevant controls; do not call the full suite green while known later failures remain. Add subsequent feature regressions in their own increments or keep explicitly tracked failing expectations visible. Never hide unfinished work through unexplained skips.

### 12.2 Checkpoint fields

After each coherent commit record the step, branch, actual commit/source identity, ancestry, clean/dirty state, changed contract, exact test commands/tool identities/outcomes, receipt paths/hashes, P0 gate state, unresolved work, next action and current authority. Keep the record sufficient to resume after context loss.

A file cannot contain the SHA of the very commit whose contents include that SHA. Record the previous checkpoint SHA plus the current source/tree manifest, and attach the new commit identity in the next checkpoint or external/CI receipt. Avoid an endless commit–regenerate-evidence loop. Captures bind to runtime/capture-tool hashes; final CI and publication receipts bind the final commit/tree and artifact bytes. A documentation-only commit still requires the appropriate final source/package verification, without claiming a new physical test.

### 12.3 Product-specific release routing

| Product | Identity and contents |
| --- | --- |
| DiskTest | v0.9.0, standalone runtime and its owned integration/install/docs/tests/evidence |
| Adaptive LSBLK | adaptive-lsblk-v2.0.0, explicitly a 2.0.0 distribution of unchanged runtime 2.0, original ZIP/member hashes retained |
| Combined download | Optional convenience packaging of the same independent components plus common installer; no third runtime/update channel |

Companion releases use make_latest=false and exact product asset selection. Never resolve companion updates from the repository-wide latest endpoint. Companion-only changes cannot bump/publish DiskTest or replace its assets. Preserve immutable tags and collision rejection.

The freshly inspected release.yml runs when disktest.py changes on main and publishes after its validation job. Therefore a runtime merge is a release action. Keep incomplete work away from that route. Complete applicable gates before stable promotion.

Validate the actual candidate and merge result. Where policy permits fast-forwarding the already validated source, preserve its identity. If merging creates a different commit/tree, verify that exact source and require its pipeline before publication. Build from committed source, inspect extracted assets, assemble permanent receipts, stage coherent draft assets and verify public downloads independently. Do not substitute “the PR was green” for checking the source actually published.

Issue #3 remains named physical qualification; #4 is evidenced runtime consolidation. Update them only to actual completion. Missing original 0.6.0/0.7.0 artifacts (#5) cannot be fabricated. The licence choice (#6) remains the maintainer's decision; preserve the current explicit status and do useful software work without inventing terms.

## 13. Deferred scope and finish condition

Section key: deferred-scope.

Deferred projects remain automatic firmware/security/unlock/reset/sanitise actions, RAID lifecycle automation, new native SCSI UNMAP/NVMe DSM mutation backends, full unusual-format surface I/O and end-to-end PI/DIF verification, distributed fencing, cross-process write continuation, segmented multi-worker surface testing and universal controller/bridge support.

A new concrete correctness defect belongs in 0.9 even if discovered during implementation. A speculative backend does not enter scope merely because a utility exists. No feature list, line-count reduction or repeated test count establishes maturity.

The implementation is complete when every required register row has its implementation and acceptance evidence, every conditional row has a documented supported or disabled disposition, all advertised scope has the required qualification, and the exact release artifacts are verified. If external qualification is unavailable, the concrete deliverable is a software-complete candidate with named open gates. The next turn should maximise completed authorised work, not reopen settled choices or silently lower this definition.

## 14. Source and reading map

The six original inputs are retained under inputs/ unchanged. Fresh supporting reports and scripts are under evidence/evidence/, evidence/runtime/, evidence/ux-integration/ and evidence/repository/. Historical package receipts are not relabelled fresh.

The review covered the current master plan, amendment, both current pasted summaries, implementation handoffs, relevant audits and original workshop/core source discussions, plus targeted runtime contracts and actual test execution. The large historical LSBLK conversation was reconciled through its retained 113-item inventory and current direct requirements; this package does not claim a new line-by-line reread of every repeated historical exchange or a formal proof of the whole runtime.

Primary technical references checked for the relevant semantics include the [smartctl manual](https://raw.githubusercontent.com/smartmontools/smartmontools/main/src/smartctl.8.in), [fio documentation](https://fio.readthedocs.io/en/latest/fio_doc.html), the supplied pinned fio 3.39 source archive and [matching backend source](https://github.com/axboe/fio/blob/fio-3.39/backend.c), [Linux SCSI error handling](https://docs.kernel.org/scsi/scsi_eh.html), [systemd block-device locking](https://systemd.io/BLOCK_DEVICE_LOCKING/), and [NVMe self-test documentation](https://github.com/linux-nvme/nvme-cli/blob/master/Documentation/nvme-device-self-test.txt). Dynamic upstream documentation does not qualify a different installed version. Exact local source and experimental limits are in the fresh reports.

Repository references: [v0.8.5](https://github.com/Julesc013/disktest/releases/tag/v0.8.5), [inspected runtime](https://github.com/Julesc013/disktest/blob/bb5dda89f516231fb27edff3dd56f7c3e63a52c2/disktest.py), [inspected release workflow](https://github.com/Julesc013/disktest/blob/bb5dda89f516231fb27edff3dd56f7c3e63a52c2/.github/workflows/release.yml), [inspected CI workflow](https://github.com/Julesc013/disktest/blob/bb5dda89f516231fb27edff3dd56f7c3e63a52c2/.github/workflows/ci.yml), and [open repository issues](https://github.com/Julesc013/disktest/issues).

The section keys printed above are the stable destinations used by requirements.csv. They map to numbered headings in this revision rather than historical line numbers. R3-WORK-PACKAGES.md is the execution order; requirements.csv is the completeness index; this specification settles behaviour. Historical examples and preview receipts do not override it.

