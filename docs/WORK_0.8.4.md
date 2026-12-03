# DiskTest 0.8.4: workshop evidence, recovery and scoped continuation

Work started 3 December 2026 (Australia/Sydney) as `0.8.4-dev.1` and was extended
for the stable `0.8.4` release. The previous published 0.8.3 tag and assets remain
immutable. Final publication identity, executed checks and package hashes belong
to the exact-commit release receipt, not this work-history narrative.

## Why this work is needed

A supplied SAS HDD session reports healthy current SMART data, ordinary
512-byte logical sectors, consistent capacity and successful native inquiry and
capacity commands. Its extended SMART query returns status 4 because an optional
statistics page is unsupported. Its narrower `smartctl --json=o -a` query returns
zero. DiskTest 0.8.3 nevertheless rejects that recovery because a completed
historical self-test has reserved **type** 7, then labels its diagnostic-only
result as requiring a specialist system.

Two independent compatibility defects are involved: recognizing the optional
page's exact native diagnostic, and preserving valid historical records without
requiring every historical type to be a test DiskTest can initiate. A third
presentation defect conflates any diagnostic-only run with a specialist route.

SMART process status 4 is a failed SMART operation bit. It does not by itself
mean failed drive health. Nor is it sufficient evidence to ignore the failure.
The failure cause and the successfully recovered observations determine which
operations can proceed.

## Evidence scope and provenance

The supplied collection contains 113 top-level log/procedure files, plus
historical bundles, old terminal output and notes. Some transcripts are exact
duplicates or overlapping views of the same session. Most are manual native
tool sessions rather than DiskTest runs. Appliance consoles and copied advice
are not physical DiskTest qualification results.

The uploaded development ZIP exactly matches all 371 tracked files at commit
`b26f45581d1da2bb555e23fa16aa5e433639edf2`. Its runtime has SHA-256
`b17d54545b48ba579fc7d1c3a23272fd48884648ae9b3034d4828c096f0d073b`.
It precedes the final published 0.8.3 runtime. A banner alone does not establish
which exact build ran on a workshop machine.

The newly supplied 0.1.0, 0.5.0 and 0.5.1 runtime bytes match the originals
already documented in [history](HISTORY.md). The original 0.6.0 and 0.7.0 sources
remain unrecovered. Archived generated output is not new physical evidence.

Raw transcripts include workshop identifiers, host details and internal access
information. They remain private. Public regression fixtures replace identifiers
consistently and retain the diagnostic facts needed to reproduce the defect.
The same absent general-statistics-page diagnostic occurs in 24 archive members;
that is a file count, not a count of independent drives or sessions.

## Findings and response

| Evidence class | What the evidence establishes | Implementation response |
| --- | --- | --- |
| SAS HDD extended status 4, core status 0, old completed reserved type | Current recovery rejects useful core evidence for a historical type; exact optional-page wording is missed | Add scoped recovery and replay regressions; preserve current activity checks |
| Older ATA drives behind SAS with a 16-character model prefix | 0.5.0 compared truncated inquiry text as if it were a different drive | Existing independent-identity reconciliation tests already cover these cases |
| HPE SAS SSD status 4 with an unknown grown-defect element count | Later native extended output identifies the same absent general-statistics page; the original/core JSON pair is unavailable, and a byte length is not a defect count | Apply scoped recovery when fresh core evidence establishes it; retain the unknown metric and applicable limited procedure, without inferring every status-4 cause from kernel context |
| Known optional SCT/selective-log rejection | Some unsupported supplemental reads can recover through a checked narrower query | Retain current bounded alternatives and mixed-error rejection |
| Invalid SMART checksum or target not ready | Required evidence or access is unreliable | Keep the hold; do not classify these as optional-page absence |
| Native 520/528-byte format; Linux reports zero capacity | Native SCSI capacity can be readable while ordinary block I/O is unavailable | Preserve format, show native geometry, retain diagnostic-only specialist route |
| Conventional data sectors with PI | This is distinct from native 520/528-byte logical sectors | Retain existing separately scoped protection/geometry handling |
| Explicitly unsupported NVMe self-test | The controller may still support the applicable read/sample procedure | Retain explicit capability handling; never claim an unperformed self-test |
| Other-drive kernel faults in older completed runs | Older releases sometimes downgraded the target for unrelated faults | Retain current per-target classification; actual shared-controller faults remain relevant |
| Target read I/O errors, resets or increasing grown defects | Real unresolved media/path evidence exists | Preserve the failure/hold and completed byte accounting |
| Manual `dd` reaches device end | An unbounded write or an oversized tail range can produce expected ENOSPC | Judge exact bounds and byte count; do not infer a media failure from that text alone |
| Rounded manual fio totals and a shell completion label | A completed process does not prove exact full-capacity coverage | Keep exact range/byte accounting; do not import the label as a PASS |
| Overlapping manual jobs and a downtrained PCIe link | Test timings are confounded by concurrency/path limits | Preserve exclusive-target ownership; separate throughput evidence from media health |

## Recovery contract

1. Classify only source-known optional failures. Mixed return bits, checksum,
   permission, timeout, transport and unclassified diagnostics remain unresolved.
2. Query the same endpoint with the same explicit device type. Do not retry
   mutations or silently select a different disk.
3. Require independent matching identity, capacity, geometry, SMART availability,
   current health, error counters and self-test history from the alternate query.
4. Retain an unchanged, structurally valid historical reserved test type as
   uninterpreted history. Never use it as a newly requested short/long completion.
5. Establish current SCSI activity separately. Old completed history is not a
   witness that the drive is idle now.
6. Preserve unknown metrics as unknown and retain applicable acceptance gaps.
7. Cache only the validated command route, and validate fresh evidence on each
   use. Changed identity, lost history or new errors invalidate recovery.

No `--ignore-smart-errors` or equivalent blanket bypass is introduced. An
operator's authority to test a drive does not make a failing observation true;
the software should use a supported independent observation whenever possible.

## Why the old double-check prompt did not appear

The prior exception mechanism implemented only **`H-INACTIVE-LAYOUT`**, for
eligible inactive non-encrypted member metadata. Its review was reachable through
the secondary `exceptions` action, and its risk wording described layout
erasure. A SMART evidence hold had no eligible exception contract. Opening that
menu therefore could not authorize the missing-health case.

Version 0.8.4 adds **`H-DIAGNOSTIC-EVIDENCE`** and explicitly offers eligible
review before the work-order check. **1** opens review; **0/Enter** keeps the safe
limited plan. It requires independently established identity,
usable geometry, ownership, required security observations and current activity. After supported
recovery, the remaining missing-health condition and underlying cause are bound
to the attestation. The operator sees the precise permitted host operations,
retained evidence gap and final qualification limit, acknowledges the case's
risk, records an authority/job reference and reason, and types the verified
target identity plus that reference. Empty confirmation declines. The changed
plan still requires deliberate Start approval.

An unchanged valid exception permits only the approved host work. It does not
clear missing health, credit an unperformed firmware self-test, authorize
discard/removal without their required observations, or turn real media/path
faults into success. Changed identity, material plan or bound evidence requires
fresh review. Required missing health produces final HOLD even if the useful
host workload completes.

The implementation also aligns planner and executor decisions: an independent
read already selected as safe is not stopped merely by an unrelated diagnostic
gap. Such a read needs no override and earns only its actual read coverage.
These changes add a specific continuation contract, not a general force flag or
company acceptance waiver.

## Diagnostic disposition

`HOLD — DIAGNOSTICS ONLY` identifies a local unresolved access/evidence condition
and uses exit code 3. It does not imply failed media or a requirement to transfer
the drive elsewhere. `TRANSFER — DIAGNOSTICS ONLY` and exit code 4 remain for an
established specialist route or native format that this backend cannot test.
Unsafe state, current media failure and connection faults retain precedence.

The ordinary start confirmation, current-use checks, required coverage and
existing OEM restrictions remain effective. Nothing in this work adopts unsafe
manual fallback commands from the logs or claims those commands qualified a
drive.

## Validation and remaining observations

The changes require recorded-response replay, targeted negative tests, the full
software regression suite, all synthetic CLI scenarios, and regenerated terminal
captures bound to the new executable. Validation receipts identify the exact
revision and executed outcomes. A replay with an injected REQUEST SENSE answer
must identify that answer as synthetic; the supplied Dell session did not
capture a successful current-idle probe after recovery.

The actual Dell drive still needs a fresh run with the released build to
confirm its current activity, complete the approved procedure and produce new
hardware evidence. HPE cases without a complete alternate-query response need
that response before an automatic recovery claim can be established. Native
520/528-byte read testing would require a separately designed and qualified
backend; this change does not reformat those drives.

## Recovery of the interrupted stable-release preparation

The next session recovered the intact `dev` checkout at `65eda40`, including
uncommitted limited-coverage headings, their regression assertions and a mixture
of completed and interrupted terminal captures. The recovered local suite and
CLI receipts matched the then-current runtime, but the latest capture run had
stopped halfway through a narrow exception journey. Its old manifest therefore
could not qualify the partially regenerated files. Final release checks use a
new complete capture matrix and new exact-source receipts.

The capture failure was a PTY framing defect: the exception prompt reader tried
to render a buffer ending inside an ANSI colour sequence. Restoring the inherited
complete-prompt check allows the rest of the sequence to arrive. The completed
transcript still passes through the unchanged strict renderer. Byte-boundary and
invalid-control regressions exercise both sides of this distinction.

Independent runtime review found that failed alternative queries retained their
error classification but lost cumulative health observations. A diagnostic
exception could consequently miss growing defects or uncorrected reads reported
only by the alternative. Each attempt now retains its health snapshot; meaningful
contradictions and later growth, resets or lost observations pass through the
existing health gates at execution boundaries. Complementary missing fields,
uptime, temperature and ordinary endurance movement are treated according to
their existing meanings rather than being frozen wholesale.

The same review reproduced an approval-lifetime defect: a later `investigate`
could otherwise replace the starting health values before a new executor was
created. Diagnostic exception records now preserve their original per-query
observations and revalidate continuity, so investigation cannot silently approve
worsened data. The regressions cover both revoked authority after meaningful
change and retained authority after benign observation changes. All such checks
use synthetic responses with native subprocesses forbidden.

## Primary references

- [smartctl status bit definitions](https://www.smartmontools.org/static/doxygen/smartctl_8h_source.html).
- [smartmontools SCSI output and failure classification](https://www.smartmontools.org/static/doxygen/scsiprint_8cpp_source.html): optional statistics pages, historical test-type/result tables, and grown-defect representations.
- [Current diagnostic contract](DIAGNOSTICS_AND_LIMITS.md).
- [Existing identity regressions](../tests/test_identity_051.py).
- [Diagnostic disposition regressions](../tests/test_disposition_084.py).
- [Recorded-response recovery regressions](../tests/test_smart_field_084.py) and their [anonymized response pair](../tests/fixtures/field_084/scsi_optional_statistics.json).
