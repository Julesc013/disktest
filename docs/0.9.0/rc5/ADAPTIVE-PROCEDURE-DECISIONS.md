# DiskTest adaptive procedure, preservation and release decisions

**Owner direction reconciled 7 December 2026 (AEDT).** This document specifies
the intended behaviour for RC5, stable 0.9 and the first 1.0 attempt. It extends
the [completion plan](COMPLETION-PLAN.md), without silently completing its open
requirements. The [recovery checkpoint](../../WORK_0.9.0.md) records actual
implementation and test results; the [completion register](completion-register.csv)
remains the finite work inventory. Historical captures and receipts keep their
original source identities.

## 1. Decision: one procedure, with independent eligibility facts

Ordinary HP/HPE disks are generic. Their HDD default is the applicable common
procedure with one full logical read. That default avoids unnecessary bulk
zeroing; it is not a blanket prohibition on writing. Temporary GPT/filesystem
work, verified samples, cleanup and deliberately selected or required HDD full
zeroing remain available through the same ordinary checks as other generic
disks. The erroneous RC5 brand-only write veto has been removed in the HP/HPE
restoration increment. See [policy reconciliation](POLICY-RECONCILIATION.md).

EMC, 3PAR and Sun appliance evidence selects preservation treatment by default:
no host media writes, firmware-test starts, discard, formatting, protection
changes or automatic detach. The implemented cap permits baseline observations,
an eligible full logical read and final observations. Read eligibility is
evaluated independently of write policy and still requires fresh ordinary gates.
Explicit 3PAR/3PARdata evidence takes precedence over ordinary HP/HPE branding.

“Generic” and “non-generic” are the two workshop handling classes. **Unknown**
means the class has not been established; it is not a third physical species.
The handling class cannot encode every other fact needed to dispatch a command.
A generic disk can still be mounted, locked, unsupported, failing, reserved by
another initiator or attached through an unsuitable controller.

| Independent fact | What it answers | What it cannot establish |
| --- | --- | --- |
| Handling class and evidence | Generic procedure or specialist preservation? | Whether the current endpoint is usable or idle |
| Medium and protocol | HDD/SSD/unknown; ATA/SCSI/NVMe; native access path | Whether a particular operation is safe or supported |
| Host and protocol geometry | Capacity, logical data length, physical length, alignment and agreement | Permission to rewrite data or convert format |
| Protection/security state | What format, PI, encryption and security state must be preserved? | That every layer actually verifies PI |
| Ownership and activity | Is this exact target available for the proposed local work? | Permission to test another path that happens to have the same model |
| Operation capability | Can this backend perform the exact effect/range and return required evidence? | A completed operation or a manufacturer's acceptance |
| Work requirements and authorization | Which effects are selected, required, permitted and approved? | That a failed or omitted requirement can be waived by relabelling it |
| Measured completion | What bytes, barriers, comparisons and fresh tests actually completed? | More coverage than the recorded operation or whole-platform qualification |

Store observed facts with source, time, target identity and confidence/unknown
state. Keep operator declarations distinct from device observations. A brand
string is evidence, not a capability guarantee. A declaration must not silently
overwrite a conflicting native identity or erase a specialist observation.

## 2. Procedure decisions by target state

These are plan rules, not commands to run on an unidentified real device.

| Target state | Default usable scope | Required explanation |
| --- | --- | --- |
| Ordinary generic HDD | Applicable metadata and verified sample stages; existing default full-zero coverage | Writes destroy logical data; persistence and readback are different evidence |
| Ordinary HP/HPE HDD | Same applicable metadata and sample stages; one full logical read | Full zero is available if selected/required; read is the efficient default |
| Generic SSD, including HP/HPE | Applicable metadata/samples and full logical read; no default full zero | Optional supported discard is a separate destructive effect, not proof of sanitization |
| Generic target deliberately constrained to reads | Eligible observations and full logical read | Required omitted writes/compares remain incomplete |
| EMC/3PAR/Sun with coherent usable block geometry | Preservation cap: baseline observations, full read and final observations only | Local readability does not establish intended-system acceptance |
| Specialist format or unusable/zero-capacity host endpoint | Compatible bounded native observations; qualified native read only if an implemented backend establishes it | Do not guess geometry, strip protection or call a zero-length pass complete |
| Unknown medium with coherent ordinary endpoint | Eligible read/diagnostic subset | No inferred rotational technology or write procedure |
| Conflicting identity, active use, unknown ownership or unsettled worker | Stop affected workload; retain safe existing evidence and actionable cause | Neither an override nor a different tool supplies missing ownership |
| A genuine observed media fault | Preserve the fault, range and source; permitted diagnostic work only as justified | Successful later work cannot erase an unexplained earlier fault |

The implemented derived `Policy.allowed_operations` cap is exactly
`baseline`, `read`, `post`. It survives explicit step selection, re-evaluation,
approval binding and the execution boundary; a general `read` profile alone
would otherwise permit firmware tests or requested detach. Eligible observed
EMC/DGC, Sun and 3PAR targets, and only the closed built-in preservation routes,
use this cap. A custom platform name cannot grant a local read route.

After exact completion of all local requirements, the assessor returns
**TRANSFER — LOCAL CHECKS COMPLETED** (`transfer-local`, exit 4) only if the
remaining notices are separately recorded `intended_system_gaps`. Those
destination obligations remain visible. A general acceptance/evidence gap,
missing required step or unresolved finding still produces HOLD; actual unsafe
stop, media, thermal and path faults retain precedence. The result cannot become
PASS merely because a permitted local read succeeded. An inventory-only run
remains a distinct diagnostics-only disposition.

Requested full write/comparison, long/both tests, explicitly enabled steps and
site self-test requirements remain unmet obligations when the cap forbids them.
The narrow self-test origin defect is now corrected: explicit invocation,
interactive selection (including the same value) and newly adopted saved choices
remain current requirements even when unavailable or switched off. The review
shows the origin and the missing obligation. Saved records do not establish the
earlier default/explicit origin, so recovery discloses adoption as a new current
request before consent. Global `none` withdraws only that request; independent
procedure/site/enabled-step requirements remain. The broader canonical settings
ownership and origin model remains M1 work. See the
[focused request receipt](receipts/selftest-request-20261207.json).

An explicit site rule requiring another station, unresolved work-order conflict
or a genuine technical/ownership hold remains binding. A general brand-derived
preservation preference must not be confused with those stronger restrictions.
The interface should show the precise cause, the useful work still available,
and what observation or decision can resolve the remaining gap.

## 3. Geometry, protection information and zero-capacity investigation

### Preserve distinct observations

Retain host capacity/logical/physical geometry separately from protocol capacity,
logical data length, enabled protection type, supported protection types,
protection interval and backend transfer layout. A failed query remains failed;
absence of a field is not proof of “PI disabled.”

INQUIRY/VPD capability and READ CAPACITY(16) current protection state answer
different questions. In the latter, `PROT_EN=1` with encoded `P_TYPE=0` means
Type 1, not Type 0. Sector lengths such as 520, 528 or 4160 do not alone identify
the active PI type. These distinctions follow the [sg3_utils manual](https://docs.oracle.com/cd/E88353_01/html/E72487/sg-format-8.html)
and the [Linux SCSI implementation](https://kernel.googlesource.com/pub/scm/linux/kernel/git/torvalds/linux/+/69050f8d6d075dc01af7a5f2f550a8067510366f/drivers/scsi/sd.c).

The inspected Linux implementation can reject an unsupported logical block
length by exposing capacity zero and a deliberately fallback 512-byte size.
Consequently, `0 B / 512 B` is not evidence of a genuinely empty, conventionally
formatted disk. Nor does being a power of two prove that 8192 or a larger block
is usable through the actual kernel/controller/filesystem/backend combination.
The application's arithmetic support and disposable-file alignment checks are
separate from physical format qualification.

### Bounded investigation sequence

1. Preserve the received host observations and the reason ordinary access failed.
2. Establish the exact protocol endpoint and its relationship to the selected
   device, without guessing an unrelated `/dev/sg*` or namespace.
3. Use only an implemented compatible observation route. Record argv, tool
   identity, return status, sense/transport evidence and raw response attribution.
4. Distinguish raw last-LBA values from a utility's already-converted block count.
   A valid raw last LBA of zero describes one block. Validate positive capacity,
   length, arithmetic bounds and agreement before authorizing ranges.
5. Do not accept numeric output from a failed command as geometry: the
   [sg_readcap manual](https://docs.oracle.com/cd/E88353_01/html/E72487/sg-readcap-8.html)
   documents zero-valued brief output on failure. Some broken endpoints also
   mishandle READ CAPACITY(16), so repeated incompatible probes are not recovery.
6. If no qualified full-read path is available, finish useful observations and
   report the missing coverage and precise next requirement. Do not convert the
   disk merely to make the ordinary backend work.

### Implemented capacity check and remaining parser work

`disk_health.native_capacity_error` now validates an optional native SMART
`user_capacity.blocks` field against that same observation's own exact positive
logical block length and byte capacity. A present count must be an exact
positive integer, its checked product must fit the signed 64-bit bound and equal
the reported byte capacity, and booleans/null/strings/fractions are rejected.
An absent optional count remains permissible. Initial reconciliation, fresh
binding and the supported ATA/SCSI core-query fallback paths use the same
validation. They do not borrow missing native fields from host geometry or add
PI bytes to logical data capacity.

The existing optional read-capacity diagnostic now requests the read-only
16-byte command and parses the established C-locale sg3_utils human-output
forms (see [current source](https://github.com/hreinecke/sg3_utils/blob/master/src/sg_readcap.c)
and [older Debian source](https://sources.debian.org/src/sg3-utils/1.24-2/sg_readcap.c)).
The structured report checks last LBA (decimal/hex), count, length, exact
capacity, physical exponent/alignment, protection enabled/type/interval
exponent and optional provisioning. Raw native text remains in the command
journal. Contradictions block active work; unsupported report formats are
explicit optional gaps. A zero host exposure never becomes a usable I/O range.
This is a human-output parser, not a general binary CDB decoder, and does
not introduce another probe at each fresh discovery or a new unusual-format
surface reader. No format conversion or PI verification is inferred. The
focused `test_scsi_capacity_rc5.py` and SMART capacity controls use fabricated
responses and are not physical qualification.

### Meaning of preservation

For a read-only route, preserve both the received format/configuration and
existing logical data. For an approved destructive route, preserve the configured
format and PI/security policy while explicitly declaring that payload and its
associated protection tags may be replaced. Never claim that overwritten PI
contents were retained byte for byte.

Linux can separate data and integrity buffers and perform PI generation or
verification when the stack supports it. Tool names alone do not prove those
semantics: controller, driver, kernel, interface and integrity settings matter.
See the [Linux data integrity documentation](https://docs.kernel.org/block/data-integrity.html).
Record what was observed and tested; do not disable PI as an optimization.

Read-only host I/O still needs ownership/path checks. Some
[persistent reservation types](https://docs.kernel.org/block/pr.html) exclude
reads as well as writes. DiskTest must not clear or preempt reservations, reset a
shared controller, unlock security, change sectors, low-level format, sanitize,
or alter namespaces as an automatic remedy. These are distinct effects outside
the accepted procedure. This boundary preserves useful permitted reads; it is
not a reason to forbid all specialist observation.

## 4. Scoped reclassification and overrides

**Implemented exact site-reviewed classification; final acceptance remains open.** The existing `--brand`
input can add evidence/restrictions. It cannot erase measured EMC/Sun/3PAR
evidence or function as a verified reclassification record.

The public action **Preserve data** at Review (or `--preserve-data`) now
constrains a generic target to baseline observations, a qualified full logical
read and final observations. The review shows the missing ordinary requirements,
uses default-No adoption and returns to a fresh Start decision. The selection
cannot start firmware self-tests, modify data or format, discard or detach.
Removing the voluntary constraint returns to a freshly reviewed plan; independent
specialist/site/technical restrictions remain binding. The HP/HPE full-read
default is not the preservation action.

An administrator-trusted site policy may contain `reviewed_generic_parts`:
exact records with a unique `site-` id, independent named site-source references,
a responsible review reference/reason and a full match on recorded physical
part, observed vendor/model/firmware, protocol, media, logical and physical
length, size and known protection type. There are no wildcard matches, shipped
live exceptions or automatic promotions. A matching record only offers **Review
classification** after the physical identity audit and recorded order/part.
Display the observed indicators and actual proposed ordinary plan, default-No
decision, then verify the distinct serial/site-review-reference attribution.
This decision never approves the new effects: work-order and Start retake
place against the regenerated plan. Decline/Back keeps preservation; removing
the review restores the original specialist route.

The review binds the exact target session, identity, disk instance, native
configuration, site policy snapshot, recorded part/order and destination, not
a global brand switch. Changed facts invalidate it; saved preferences and
recovery never acquire it. Explicit intended-system, real site restrictions,
identity, active-use, ownership, security, geometry, protection and all other
admission gates remain independent. Actual site evidence and operator authority
must be supplied by the responsible workshop owner; the repository's positive
fixtures are fabricated only.

| Requested change | May alter | Must not alter |
| --- | --- | --- |
| Restrict any generic target to reads | Permitted workload subset | Completed evidence or required work-order obligations |
| Verified specialist-labelled generic part | Handling-policy classification after review | Observed identity, geometry, format or ownership facts |
| Recognized optional telemetry limitation | A narrowly documented diagnostic continuation | Missing evidence, a genuine media fault or final qualification requirements |
| Eligible inactive non-encrypted metadata exception | Exact reviewed metadata/sample effects | Active/mounted/encrypted layouts or unknown outstanding writes |
| Tool preference or queue depth | Equivalent eligible backend/parameters after plan regeneration | Required range, exact accounting, safe custody or writer authorization |

An override cannot settle a live worker, invent a missing barrier, convert a
short read into a full read, prove a reserved device idle or turn a later successful
command into closure of an unrelated earlier fault. Preserve the existing
independent admission and assessment checks when implementing this feature.

## 5. The complete adaptive workflow

The normal operator chooses the target and relevant job facts, reviews one
generated plan and starts it. HDD/SSD/protocol/brand branches are resolved inside
that plan. Do not ask users to pick competing company/technical/workshop modes.

1. **Invocation and recording.** Resolve explicit CLI/preferences before version
   defaults; establish the chosen recording contract. Operational 0.9 defaults
   to debug logging. `none` remains available. Keep backing storage separate
   from the target; a required audit sink failure stops new effects honestly.
2. **Advisory inventory.** Show available targets using bounded stock/kernel or
   qualified provider routes. Advisory rows do not grant identity or authority.
   Common Adaptive/custom-provider custody remains M2 work.
3. **Bind the exact target.** Freshly reconcile model/serial/WWN, device instance,
   topology, protocol, capacity, format, mounted/holder/open activity and aliases.
   Never silently choose a similar disk. Distinguish one disk's multiple paths
   from multiple independent targets.
4. **Classify and investigate.** Establish generic/specialist handling, medium,
   capabilities, received PI/security state and current health. Use bounded
   compatible observation fallbacks; preserve contradictions and unknowns.
5. **Resolve requirements.** Work-order restrictions and required outcomes are
   separate from user-selected steps and tool availability. Derive a maximal
   useful permitted plan without weakening obligations when a tool is absent.
6. **Review.** Show target, procedure, changed data, required missing work,
   preserved state, source of each consequential choice, expected duration where
   defensible, and the exact next decision. `0`/Back is navigation, not a setting.
   Details exposes exact copyable commands and source evidence.
7. **Approve the actual plan.** Bind target, geometry, material settings,
   requirements, effects, selected backends and scoped exceptions. Every material
   change revokes earlier approval. Saved settings import choices only.
8. **Run applicable initial tests.** Collect baseline evidence; start a fresh
   supported firmware self-test only if the permitted plan includes it. An
   already-running test is neither aborted automatically nor credited as this
   procedure's completed test. Specialist preservation excludes test starts.
9. **Run eligible metadata/samples.** Revalidate exact parent and scratch-child
   geometry, create temporary GPT/ext4 with unintended discard disabled, compare
   permitted front/tail samples, check the unmounted filesystem without repairs,
   and retain necessary cleanup as an owned dependency. Full-read default does
   not mean these earlier stages are non-destructive.
10. **Complete the selected full-device evidence.** Perform the applicable full
    read or exact zero write, including an aligned final range. Record accepted
    transfer bytes, persistence and independent readback as separate outcomes.
    Do not add a redundant full pass unless selected/required; do not call a
    successful write a completed read or content comparison.
11. **Handle problems by cause.** Keep the last meaningful progress visible.
    Settle the current attempt before any replacement. A recognized zero-I/O
    read-engine initialization rejection may permit an equivalent range through
    a reviewed fallback. EIO, partial writes, ambiguous progress, identity drift,
    failed audit delivery and unresolved custody require their own dispositions.
12. **Finish safely.** Run still-permitted independent final observations and
    necessary cleanup; do not automatically repeat an ambiguous mutation. Keep
    optional final discard/detach separate and explicitly permitted. Assess one
    immutable result from actual evidence, then close/synchronize the log.

### Settled RC5 deallocation decision

**Retain explicitly selected final deallocation for eligible SSDs, off by
default.** It runs after completed required samples, full logical read and
applicable temporary-metadata cleanup, before final observations and assessment.
Ordinary HP/HPE SSDs follow the same eligibility, exact-range, approval, barrier
and outcome checks. Specialist preservation and other read-only caps prohibit it.
Selected but unsupported/prohibited deallocation remains an unmet obligation;
it is not silently removed from the requested work.

The earlier preparation-stage proposal was evaluated against the adopted
conditional scope. RC5 keeps final ordering because the logical read then occurs
before whole-device deallocation, unfinished prerequisites prevent the destructive
finishing operation, and later sample/metadata writes do not undo the requested
final deallocated state. Ordinary metadata authority cannot silently authorize
whole-device deallocation. Current ext4 preparation explicitly disables incidental
discard. The inspected evidence establishes no measured benefit that justifies
replacing this sequence now.

Preparation-stage deallocation is not implemented. A future replacement needs a
demonstrated benefit and a separately reviewed effect, evidence, interruption and
physical qualification contract. This closes the ordering decision; it does not
close broader conditional R5-050, the missing editor-state captures, or positive
physical SSD/controller qualification. See the
[decision record](receipts/discard-order-decision-20261207.json).

Full zeroing, discard and a verified erase policy are different operations.
DiskTest must state which occurred and which range was covered; it must not
claim secure sanitization from ordinary zeroing or discard alone.

## 6. Recovery is bounded diagnosis and continuation

| Failure or interruption | Permitted continuation | Required retained evidence |
| --- | --- | --- |
| Missing optional observation/tool | Independent permitted work; equivalent observation if qualified | Missing capability and remaining acceptance gap |
| Recognized read-engine initialization rejection with proven zero I/O | Reviewed equivalent read range, subject to `auto`/`ask`/`stop` and budget | Original error, route, range and new attempt |
| Full write unavailable before dispatch | Eligible full read if selected by the reviewed plan | Full-write requirement remains missing |
| Short read, EIO or checksum mismatch | Bounded diagnostic investigation if allowed | Original faulty range/cause; no silent PASS from retry |
| Partial/ambiguous write or failed persistence barrier | Settle ownership; report uncertain/missing effect; fresh review for any further work | Accepted bytes versus durable bytes and cleanup causes |
| Ctrl+C during a controllable host worker | Open status/control; suspend only where observed; resume the same worker if allowed | Actual actor state and retained target ownership |
| Ctrl+C during boundary-only/firmware/kernel work | Show continuing/pending state; wait or request supported stop | No claim that lower-layer activity is paused |
| Process death and later restart | Match and review saved selections; rediscover and approve a fresh plan | No restored write offset, PASS, lease, coverage or old approval |

Automatic recovery is a finite code-owned state machine. It is not speculative
command generation, a shell prompt, indiscriminate retry, automatic firmware
repair or automatic security/format changes. Every attempt must explain its
reason and consume the appropriate retry/deadline budget. Original causes stay
visible even if later permitted work succeeds.

## 7. Display, logging and the status/control screen

Display and file recording are independent. They must describe the same material
events without duplicating command output or making quieter modes less safe.

| Level | Display contract | File-recording contract |
| --- | --- | --- |
| none | Not an operational display choice | No automatic activity log/recovery file |
| concise | Target, consequential effects/decisions, current progress, result/why/next | Declared summary; no claim of complete raw evidence |
| normal | Clear staged workflow, relevant explanations, progress and safe controls; current default display | Declared summary with more context |
| verbose | Detailed human observations, exact commands and relevant native evidence | Complete human transcript under the capture contract |
| debug | Structured detailed event projection; interactive control remains usable on its designated channel | Complete structured event/raw-stream record under the capture contract |

0.9's unset operational log choice resolves to **debug**; 1.0's resolves to
**verbose**. Explicit CLI, preference and reviewed session choices remain explicit
across upgrades. Machine JSON/JSONL commands must remain parseable; decorative
human output cannot be mixed into their machine stream.

### Progress and Ctrl+C decisions

The live row must retain the latest measured bytes/percentage alongside the
current state. Show elapsed time, time since native output, and time since byte
progress separately. An unchanged count is a stale observation, not a rate of
zero or a fabricated ETA. “All transfer bytes reported” still awaits command
completion and applicable persistence/comparison checks.

Ctrl+C opens a detailed control/status view regardless of ordinary display
verbosity. It must show:

- Target and approved operation; exact current command and attempt identity.
- Actual state: running, pause requested, userspace suspended, boundary wait,
  kernel-blocked, stopping, completed-but-settling or unknown.
- Last measured progress and observation age, with unknown values explicit.
- The managed PID/group and existing observed task census, without a new
  unbounded device/process scan merely to paint a screen.
- Active deadline/budget, distinguishing confirmed pause time from wall time.
- Recording destination/level and acknowledged/synchronized progress; buffered,
  failed or closed recording must be labelled accurately.
- Resume, skip and quit behaviour tied to the same owned attempt. No or blank
  Enter cannot silently approve a new effect or accidentally quit.

The implemented `command_runner.py` increment retains the last native byte
report during quiet intervals, separates output age from age of increasing
progress, and reports the managed command/attempt, PID/group/task observations,
confirmed-pause accounting, command deadline and recording state. Repeated
Ctrl+C refreshes the same attempt using the current collected task observation
before rendering state or pause time; it does not launch another command or
add a blocking inspection. Unknown/continuing/kernel-blocked workers are not
labelled confirmed paused. Buffered recording is labelled as having no open
file, and a completed command's no-count heartbeat is not called still active.

The structured `command.status` event and human view explicitly distinguish
reported progress from validated coverage and hardware quiescence. A coherent
simultaneous view of inventory providers, local bounded I/O helpers, firmware
observation and blocked journal RPC remains M2/M3 work. Do not market a single
native-worker snapshot as a complete actor registry. The human panel now shows the existing attempt ID and known recording
destination alongside the command and writer state, without a new probe. Resume
wording distinguishes observed suspension, continuing work and an exited leader
whose activity/output may still be settling; reported progress is not completed
coverage. See the [presentation correction](receipts/runner-control-presentation-20261207.json). Userspace suspension never proves that queued I/O or firmware is quiescent.

Screenshots must be captured from real emitted UI: synthetic procedure sessions
or supervised disposable regular-file workers. Retain source identity, dimensions,
inputs, expected outcome, raw buffers and image hashes. Label synthetic hardware
and controlled actors. A design mockup is not an execution receipt. Full screen
coverage requires the explicit 82-screen mapping, not just a larger image count.

## 8. Implementation ownership and tests

| Contract | Existing owner to extend | Required proof |
| --- | --- | --- |
| Classification facts and geometry | `disk_health.py`, `linux_discovery.py`, `storage_state.py` | Brand conflicts, 3PAR precedence, PI state/capability, zero host capacity and coherent native observations |
| Requirements and allowed effects | `policy_rules.py`, `plan_model.py`, `operation_catalog.py`, derived `Policy` | Positive useful work plus blocked writes/self-tests/detach; explicit requirements survive capability loss |
| Scoped review/approval | `admission.py`, `operator_review.py`, material fingerprint | Identity-bound reclassification; changed material scope invalidates approval; no saved authority |
| Command dispatch and completion | `execution_flow.py`, `command_contracts.py`, `dispatch.py` | Exact effect/range, fresh admission, partial transfers, barrier and comparison obligations |
| Custody/progress/control | `command_runner.py`, `process_supervision.py`, `control_state.py` | Actual safe subprocess/PTY checks; continuing worker never labelled paused; same-worker resume |
| Evidence and disposition | `evidence_ledger.py`, `result_model.py`, `reporting.py` | Complete local read with pending system acceptance cannot PASS; fault precedence and missing work survive |
| Event delivery and projection | `events.py`, `journal.py`, terminal owners | Independent mode matrix, raw reconstruction, original causes, bounded streams and truthful close |
| Settings and compatibility | `requests.py`, `settings.py`, `saved_settings.py` | Selection origins, deterministic effective values, explicit migrations, no authority imported |
| Packaging and publication | `build_release.py`, `build_formats.py`, `release_readiness.py` | Public links survive extraction; identical rebuilt assets; source-bound reviewed gates |

Do not make one mutable Config, a display label or a backend's self-reported
success the new authority for all these layers. M1 still requires narrower
immutable selections and material views; M3 still requires explicit lifecycle
phases and a shared native/synthetic event contract. Refactor by verified
behavioural boundaries rather than a target line count or parallel replacement
engine.

### Added acceptance cases

1. Ordinary HP/HPE default reads; selected and required zeroing plus independent
   full comparison; missing consent/restrictive policy/failed barrier negatives.
2. HPE + 3PAR/3PARdata beats generic treatment; ordinary Dell is not EMC;
   mixed case, observed/kernel/declared facts and unrelated substrings are covered.
3. Coherent EMC/3PAR/Sun read completes exact capacity without any metadata,
   sample write, discard, firmware-test start or detach command; intended-system
   acceptance remains pending. Explicit site prohibition stays effective.
4. Unsupported 520/528/etc and host-zero/native-positive geometry remain
   diagnosable without ordinary guessed I/O or automatic format conversion.
5. PI capability versus enabled Types 1/2/3, malformed/missing/contradictory
   fields, READ CAPACITY failure with numeric output, and last-LBA arithmetic.
6. A normal-looking label with specialist/ownership conflicts cannot select
   generic destructive work; the reviewed reclassification cannot bypass
   those unrelated gates.
7. Quiet worker retains last byte count; output/progress ages differ; actual
   pause and boundary/kernel waits have truthful snapshots and same-worker resume.
8. Full package extraction retains linked TODO; deeply nested review JSON is
   rejected identically on every supported interpreter without a traceback.

Groups one, two, three, seven and eight now have focused implemented increments.
The specialist-read review ran 168 methods across
`test_specialist_read_090`, `test_unified_085`, `test_policy_audit`, `test_routing`,
`test_admission_08`, `test_qualification_083`, `test_disposition_084` and
`test_evidence_07`, all passing, plus 18 independent closed-synthetic controls.
The independently reviewed status/capacity run passed 103 methods across
`test_rc5_pause_status`, `test_native_capacity_090`, `test_probe`,
`test_recovery_06` and `test_smart_recovery_051`. These are focused software
observations. The [implementation checkpoint](IMPLEMENTATION-STATUS.md) records
their scope; final source-bound suites and captures remain separate gates.
Groups four through six still need complete mapping and the stated unimplemented
parser/reclassification work. Never mark this entire list passed from a subset
or a screenshot.

## 9. RC5, stable 0.9 and 1.0 boundaries

| Boundary | Required state | What the version must not imply |
| --- | --- | --- |
| RC5 | All adopted M1–M5 contracts implemented/reconciled; current captures; full exact-source software/package matrix; reviewed G1–G9; immutable candidate publication and downloads | Physical qualification or completed intended-system/operator acceptance |
| Stable 0.9 | RC findings resolved; explicit support envelope; actual named physical/controller/firmware, operator and company evidence; stable readers/migrations and release route qualified; G11 | Every possible disk, firmware, Linux stack or transport is covered |
| Stable 1.0 | The 0.9 design has survived real use; public contracts/defaults frozen; known defects resolved; verbose default and explicit choices/migrations tested on distinct 1.0 bytes | A new major rewrite or broad non-Linux support merely because the version is 1.0 |

Treat stable 0.9 as the intended 1.0-quality design rehearsal. Do the known
necessary architectural changes before it; retain the option to make another
justified breaking change if physical evidence exposes a wrong contract. Do not
pre-commit to either a rewrite or zero changes. Linux native operation remains
the adopted 0.9/1.0 scope. Other platforms are separately evidenced investigations.

### Finite finishing order

1. Retain the committed HP/HPE restoration, explicit 3PAR distinction and
   validation repairs. Integrate the independently reviewed specialist-read and
   native-worker status increments with their focused positive/negative evidence.
2. Close M1's canonical settings/origins/capabilities; finish reviewed reclassification; preserve the settled optional-final
   deallocation contract. Stable 0.9.0/1.0.0 reader mappings are now explicit
   and have focused settings-only tests plus a completed actual local package
   rehearsal (710 audit checks at `40cd378`). Finish the remaining distinct
   delivered-source and environment acceptance under the
   [stable protocol](../STABLE-ACCEPTANCE.md).
3. Close M2 provider custody and M3 lifecycle/event/assessment matrices while
   preserving independent safety checks and measured overhead budgets.
4. Close M4's 82-screen/generated-state and 172 inherited-requirement mappings;
   review actual narrow/plain/normal/large images and operator-facing language.
5. Close M5 delivery interruption/rollback/uninstall/system-scope evidence and
   named environment limitations. Containers do not establish booted rescue,
   storage-driver or SELinux behaviour.
6. Freeze exact source, run the complete declared test plan, resolve every
   unexpected failure and record declared missing prerequisites honestly. Seal
   reviewed gates only when their evidence exists, then qualify the final commit.
7. Publish RC5 as an immutable prerelease, preserve latest stable, download and
   independently verify every delivered asset. Conduct the named real-machine
   pilot with fresh per-target authority and retained versions/commands/outcomes.
8. Resolve pilot findings and the distinct stable acceptance gate before merging
   and publishing 0.9. Rehearse 1.0 defaults and migrations without prematurely
   publishing or relabelling the RC's results.

“Every test” means the complete declared catalog plus the new counterexamples
for changed behaviour, and every required environment/physical gate. It cannot
mean exhaustive proof over all hardware and schedules. A skipped prerequisite,
container pass, successful launch or synthetic result keeps its actual scope.

Performance work should remove measured redundant work, avoid duplicate full
passes, bound capture/retention, and select verified efficient read backends.
Do not optimize by dropping an independent comparison, hiding an observation,
weakening barriers, increasing queue depth without limits or guessing progress.
Measure wall time/RSS on paired software cases separately from physical storage
throughput, latency, temperature and controller behaviour.

The release goal is a finite, explicit, well-tested support contract that users
can inspect and recover. Perfect behaviour on every unknown device is not a
testable release criterion; truthful scope and evidence are.
