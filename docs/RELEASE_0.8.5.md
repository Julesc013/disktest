# DiskTest 0.8.5

## One continuation decision, readable results and recoverable settings

DiskTest 0.8.5 simplifies interactive approval for supervised Linux Workshop/Lab
testing. An eligible scoped exception now explains the condition, the changed
operations and the consequences, then asks **Yes / No** once. Yes approves and
starts that exact scope. No or Enter grants nothing and asks whether to quit;
the quit question defaults to No and returns to the pending decision.

The patch also keeps interruption controls available through repeated Ctrl+C,
limits normal presentation to a readable width, explains **Result / Why / Next**,
and can restore settings from a matching interrupted run for a newly approved
procedure. Saved settings never carry over old test completion or permission.

HP/HPE now follows the same master procedure with a default full read, permitted
sample and metadata checks, and ordinary approval for an explicitly selected
HDD full zero write. The earlier blanket brand restriction was a misinterpretation
of the workshop procedure. The default short self-test selection also includes
a supported conditional extended test in the reviewed scope, for when no full
host pass completes.

The runtime remains one Python file with Python 3.8 compatibility. The release
package, retained validation receipt and published checksums identify the exact
source and software checks. Physical drive qualification remains a separate
recorded workshop activity.

## What changed

### HP/HPE uses the common procedure with the intended full-read default

The operator clarified that choosing a full read for HP/HPE saves workshop
time; it was not a manufacturer prohibition on writes. DiskTest now applies
that supplied workshop policy directly. Applicable temporary partition,
filesystem, front/tail comparison samples and boundary checks remain part of
the common procedure. These operations still change data and require the
normal reviewed destructive scope.

A full zero write can be explicitly selected or required for an HP/HPE HDD
when the ordinary execution requirements pass. HP/HPE SSDs retain the common
SSD sample-and-read procedure without a full zero stage, and use the same optional-discard checks
as other SSDs; discard remains off until selected, with exact bounds and
explicit approval. An actual site restriction, protected layout, active use,
unsupported backend or missing prerequisite still restricts the affected work.
Neither the HP/HPE label nor the changed default supplies missing evidence or
permission.

The default `short` self-test setting includes a supported conditional extended
firmware test in the plan approved at Start. It runs only if no full host read,
write or compare pass completes and continued testing remains permitted. A
successful full host pass makes that fallback **Not needed**, avoiding the
extra test time. A safely classified host-backend rejection can continue to
this already approved firmware fallback; it does not authorize a new effect
outside the reviewed scope.

Actual media/path I/O errors still stop the affected procedure. The fallback
does not recast a failing host transfer as a harmless capability limitation.

Explicit `none` or disabling the long step disables the conditional fallback.
An explicitly selected long/both test or a required long test retains its
ordinary required behavior. No firmware result satisfies missing required host
read, write or compare coverage; the conclusion records every remaining gap.

The upstream [smartctl manual](https://github.com/smartmontools/smartmontools/blob/main/src/smartctl.8.in)
describes protocol-specific extended self-tests, and the
[nvme-cli device-self-test documentation](https://github.com/linux-nvme/nvme-cli/blob/master/Documentation/nvme-device-self-test.txt)
separates initiating a test from querying its result. DiskTest therefore records
firmware completion independently of its own full host transfer byte counts.

### A short explanation, followed by one decision

The 0.8.4 interactive path combined a numeric offer, exception selection, risk
acknowledgement, authority reference, reason, typed target/reference confirmation
and a later Start question. That required repeated input for the same scoped
continuation.

The revised path completes the work-order check first and shows the essential
information at the decision:

- What happened and why it restricts the ordinary procedure.
- Which selected operations will change if the operator continues.
- The target, any erasure effect and the remaining qualification consequences.

**Continue with these changes** is the approval question. **Yes** or `y`
authorizes and starts the displayed scope; **No**, `n` or Enter opens
**Quit this run?** without starting work. No or Enter at that quit question
returns to the continuation decision. The
interactive path does not ask for a reference, reason or typed target again,
and does not ask a second Start question after accepting the exception.

The recorded confirmation method reflects the actual Yes/No choice. It does
not claim that a target or authority reference was typed. Existing structured
`--exception` callers retain their explicit identity/reference contract.

### Consistent choices and Enter-only stage pauses

Binary questions use the same Yes/No presentation and show which answer Enter
selects. Work-order and physical-target confirmation default to No. A work-order
check that is unresolved uses No; a separate Unsure option is unnecessary.
Existing preference values can remain defaults when editing settings.

When **Pause after stages** is enabled, a completed stage waits for **Enter to
continue**. It resumes only the already approved plan and rechecks execution
requirements. It does not require another Yes. This setting remains off by
default.

Ctrl+C opens or retains safe interruption controls; repeated Ctrl+C keeps them
open. During a paused operation, **Resume this run** defaults to No. No or Enter
opens the quit question, whose No default returns to Resume without restarting
work. Confirmed quitting and skipping retain the existing worker-containment
and incomplete-coverage rules. Firmware activity and a kernel-blocked host
worker cannot be promised an immediate pause or cancellation.

Settings with several meaningful values retain their focused menus. Review
commands remain available for the complete plan, exact commands, settings,
individual steps and fresh investigation. The concise continuation view shows
the relevant changes instead of repeating the whole procedure. Labels, spacing
and semantic emphasis draw attention to the decision, destructive effects and
missing evidence; the plain and narrow-terminal versions retain the same words.

### A readable width and a useful conclusion

Program-composed output adapts to the terminal and is capped at 100 columns.
Normal display shows bounded native excerpts with relevant diagnostic context
and an explicit notice when detail is omitted. Native/debug display can retain
full detail; optional log detail remains independent of screen brevity.

Final screens end with **Result / Why / Next** after the detailed evidence, so
the actionable conclusion remains visible. The cause and next action
reflect the recorded condition, such as missing tools, unavailable health,
target use, connection faults or a required specialist environment. Canonical
audit dispositions, coverage requirements and exit-code meanings do not change.

### Reuse settings after interruption, with a fresh procedure

Enabled logging saves a private structured recovery file beside the log at run
start, before stages, after synchronized stage evidence and at finalization.
Interactive invocations without `--yes` check only the selected log directory
for the newest valid matching unfinished record updated within 24 hours. The
offer shows its drive, age and last recorded stage. No or Enter keeps current
settings; Yes restores validated selections before new work-order, exception
and Start approval.

`--recover PATH` reviews a specific record, including an older one, in an
interactive terminal. Stable identity, geometry, protection/security observations
and the current independently loaded policy must match. Current required
coverage is not weakened, and command backends are observed afresh. Every
selected stage starts again; previous write offsets, completed coverage, PASS
and execution authority are never imported. Earlier changes are not rolled back.

Recovery reads have strict schema, ownership, link, size and mutation checks.
Atomic supervised snapshot writes preserve the original log. An auxiliary
snapshot failure reports that recovery is unavailable without classifying the
drive as failed; existing evidence-log or supervision failures still retain
their restrictions. Logging off means no saved recovery. See the
[run recovery guide](https://github.com/Julesc013/disktest/blob/v0.8.5/docs/RUN_RECOVERY.md).

## Execution and qualification boundaries

The eligible exception contracts remain `H-INACTIVE-LAYOUT` and
`H-DIAGNOSTIC-EVIDENCE`. Supported diagnostic alternatives still run first.
Independent work already permitted by the plan needs no waiver. An exception is
bound to the observed target, material plan and underlying evidence; a changed
fault or plan cannot reuse an earlier approval.

The diagnostic exception permits only its listed host operations where the
ordinary operation gates also pass. It does not authorize missing firmware
self-test, discard or removal requirements. Unknown health remains unknown and
can still produce **HOLD INCOMPLETE** after useful host testing finishes.

Identity/geometry conflicts, live consumers, unresolved required security or
current-activity observations, actual media/path faults, unreliable evidence,
OEM restrictions, encryption preservation and unsupported payload backends
retain their restrictions. No general SMART-error bypass is introduced.

## Validation and delivery

Publication requires the complete software suite on Python 3.8, 3.12 and 3.15,
synthetic CLI journeys, source/capture checks, extracted-package verification,
native disposable regular-file checks, software profiling and independently
assembled publication evidence. Interactive regression coverage includes
acceptance, No/Enter without approval, confirmed quitting, repeated interruption,
changed plans, retained diagnostic health and unavailable exceptions. Recovery
regressions check fresh authority and coverage, exact identity and policy,
bounded reads, atomic writes and supervised disposable-file behavior. Actual
terminal captures cover the changed choices, stage pauses, recovery and
narrow/plain presentation.

The permanent `VALIDATION.json` asset records the final method outcomes,
interpreter/native-tool observations, source bindings and package identity.
Historical receipts are not reused as proof of this patch. Disposable files and
simulations do not establish physical-drive, controller, firmware, cache-barrier
or intended-system qualification.

Release assets:

- **DiskTest 0.8.5 (python)** — `DiskTest-0.8.5-python.zip`.
- **VALIDATION.json** — retained release evidence.
- **SHA256SUMS** — published asset checksums.

The 0.8.4 tag and assets remain unchanged. See the
[patch work record](https://github.com/Julesc013/disktest/blob/v0.8.5/docs/WORK_0.8.5.md),
[settings guide](https://github.com/Julesc013/disktest/blob/v0.8.5/docs/SETTINGS_AND_POLICY.md)
and [terminal gallery](https://github.com/Julesc013/disktest/blob/v0.8.5/docs/TERMINAL_GALLERY.md).
