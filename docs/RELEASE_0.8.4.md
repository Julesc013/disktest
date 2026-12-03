# DiskTest 0.8.4

## Diagnostic recovery and explicit safe continuation

DiskTest 0.8.4 is the stable software release for supervised Linux Workshop/Lab
testing. It corrects demonstrated diagnostic refusals, lets independent safe
work proceed, and adds an explicit scoped continuation when a known missing
health observation remains after supported recovery. Execution permission,
completed coverage and the final qualification result remain separate.

The runtime is still one Python file. Ordinary HDD/SSD defaults and approved
workload requirements remain in place. Exact release validation, source and
package identities are recorded in the attached `VALIDATION.json`.

## What changed

### Supported SCSI evidence is recovered correctly

A supplied SAS HDD session exposed two independent defects. The extended SMART
query returned status 4 because an optional general statistics/performance page
was unavailable. The narrower core query returned zero with useful matching
evidence, but an old completed self-test with reserved type 7 caused DiskTest
0.8.3 to reject that response.

The classifier now recognizes the exact source-known absent-page wording,
including “does not support”. Independent matching core evidence can recover
the required observations. Unchanged, structurally valid historical reserved or
abort-type records remain preserved history, without becoming either a current
test failure or completion credit for a newly requested test. Current SCSI
activity is checked separately; old completed history does not prove idleness.

Mixed or unclassified errors, invalid checksums, contradictory identity or
geometry, unreliable observations and real media/path faults remain unresolved.
Unknown metrics stay unknown, including a grown-defect byte length whose element
count is not provided. Recovery validates fresh evidence again when the selected
command route is reused.

Every diagnostic attempt retains its health observations. Counter growth, reset
or loss returned only by an alternative query cannot disappear behind a primary
response. The original observations also remain bound to a diagnostic exception;
running `investigate` cannot make worsened evidence the newly approved baseline.
Complementary fields and harmless changes such as uptime or temperature do not
become contradictory health observations merely because two queries differ.

### Eligible continuation is visible and explicitly confirmed

The earlier double-check mechanism covered only inactive, non-encrypted layout
metadata (`H-INACTIVE-LAYOUT`). A SMART evidence hold had no corresponding
exception contract, and the existing review action was secondary.

The new **`H-DIAGNOSTIC-EVIDENCE`** contract permits a bounded host workload when
identity, usable geometry, current ownership, required security observations and current activity are
independently established and the remaining condition is a missing-health
observation. Eligible review is offered before the work-order check: **1** opens
review and **0/Enter** keeps the safe limited plan. It remains available through
`exceptions` later.

The operator reviews the exact cause, affected operations and retained
qualification limit, acknowledges the case-specific risk with default no,
provides an authority/job reference and reason, and types the verified target
identity plus that reference. Empty acknowledgement or second confirmation
declines. The resulting plan still needs deliberate Start approval.

The record binds the target, process/user, settings, policy, approved operations
and underlying evidence state. New or changed faults cannot reuse an old
acknowledgement. It does not authorize firmware self-tests, discard or removal
without their required observations, and cannot waive current-use, preservation,
OEM or unsupported-backend restrictions.

**A required health gap remains a final HOLD**, even when the permitted host
workload completes. The exception authorizes useful testing; it does not assert
that missing health was measured or that the drive met every requirement.

### Already-permitted independent work does not need an override

Planner and executor decisions now agree on independent safe work. A full read
already permitted by the plan is not rejected solely because an unrelated
diagnostic observation is unavailable. Unsupported or missing dependent work
still remains unrun, and a read cannot earn a missing write or self-test result.

Local access/evidence conditions use **HOLD — DIAGNOSTICS ONLY**, exit 3, when
no active procedure is available. **TRANSFER — DIAGNOSTICS ONLY**, exit 4,
requires an established specialist route or native format the backend cannot
test. A diagnostic-only procedure is labelled **Diagnostic information only**.
Partial HDD/SSD procedures use a limited-coverage heading rather than advertising
the complete write procedure. Captured partial SMART reports remain visible with
their actual command and an explicit unverified label.

### Evidence and release tooling remain tied to the actual source

The regression corpus includes an anonymized extended/core SMART response pair,
negative and invalidation cases, and synthetic execution through the ordinary
planner, approval and execution gates. Terminal captures exercise the actual
interactive paths and retain transcript, viewport and image provenance.
The prompt reader tolerates streamed reads split inside a colour sequence;
completed captures still reject malformed or unsupported terminal controls.

The software-performance harness reads the actual literal current version,
retaining the pinned 0.8.2 comparison source, exact runtime/harness digests and
outcome checks. The earlier development CI exposed its stale current-version
assumption; that tooling defect was corrected before this release.

## Using the revised flow

1. Select and verify the physical target, then review its generated procedure.
2. Allow supported diagnostic recovery to collect the missing observation where
   possible. `investigate` can collect bounded fresh evidence.
3. Keep an already-permitted independent procedure without an extra override.
   Some other required work may remain unavailable; that gap stays explicit.
4. If an eligible exception is offered before the work-order check, review its
   precise scope and complete both confirmations only for that target and
   authority/job reference. **0/Enter** keeps the safe limited plan.
5. Review the resulting procedure and work order, then deliberately Start.
   Enter still means no.
6. Preserve the final coverage and findings. A completed host workload alongside
   missing required health is useful evidence with a HOLD disposition.

`--yes` is not exception authority. Preferences cannot persist an exception or
destructive permission, and logs are not resumable approval records. The
[settings guide](https://github.com/Julesc013/disktest/blob/v0.8.4/docs/SETTINGS_AND_POLICY.md)
describes the structured argument form and expiration/binding rules.

## Exact-source validation and publication

The release workflow requires passing evidence from Python 3.8, 3.12 and 3.15,
every current regression method, every registered synthetic CLI scenario,
native integration on disposable regular files, the physical-checklist software
mapping, the software profile, and source/capture/package verification. The
aggregate gate independently rebuilds the package for the exact merge commit.
Actual counts, outcomes and versions come from the published receipt; an older
development receipt does not qualify later source.

Publication binds the tag, notes, archive and receipt to the validated `main`
commit. It stages and verifies the complete draft before publishing. Retries may
upload missing assets to a matching draft but cannot replace existing bytes,
move an immutable tag or silently accept different metadata.

The distribution consists of:

- **DiskTest 0.8.4 (python)** — `DiskTest-0.8.4-python.zip`.
- **`SHA256SUMS`** — digests for the Python ZIP and validation attachment.
- **`VALIDATION.json`** — permanent exact-source software validation receipts.

## Qualification boundary

Stable describes the released software contract and its validation. Physical
compatibility claims still require a named bench record covering the actual
controller, firmware, utility versions, target class and procedure. Supplied
historical workshop logs informed these corrections; simulated responses and
disposable regular files do not establish that the corrected release has
completed a physical procedure on those targets.

The demonstrated Dell case needs a fresh actual current-activity observation and
the approved workload. Older HPE cases missing complete core responses need
fresh evidence before automatic recovery can be claimed; otherwise only an
eligible explicitly reviewed continuation may proceed with its retained HOLD.
Actual read errors, resets, changing defects and invalid diagnostic checksums
remain relevant evidence.

Native 520/528-byte payload testing, complete end-to-end protection-information
validation, remote ownership and crash resume remain outside the implemented
backend scope. No formatting conversion, unlock, security reset, sanitization or
arbitrary native-command fallback is introduced.

See the [field findings](https://github.com/Julesc013/disktest/blob/v0.8.4/docs/WORK_0.8.4.md),
[support matrix](https://github.com/Julesc013/disktest/blob/v0.8.4/docs/SUPPORT_MATRIX.md),
[terminal gallery](https://github.com/Julesc013/disktest/blob/v0.8.4/docs/TERMINAL_GALLERY.md)
and [physical qualification procedure](https://github.com/Julesc013/disktest/blob/v0.8.4/docs/PHYSICAL_QUALIFICATION.md).
