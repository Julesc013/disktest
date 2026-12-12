# DiskTest 0.8.3 implementation and release record

## Candidate status

The implementation, terminal review and local candidate checks described below
are complete. At this record's freeze, final exact-commit CI, the `dev` to `main`
merge and GitHub publication remain release gates. Their completion is established
by workflow results, the publication receipt and the permanent `VALIDATION.json`
attachment. This work record does not substitute for those executed results.

The frozen runtime SHA-256 is
`3deab2a0772a366ddabba22d041266bdafe9a1d87dbe7e47ae5e76f51bceaff3`.
This identifies runtime bytes, not the final commit or a complete test/tool tree.
Any bound input change requires fresh applicable receipts.

## Objective and recovered starting point

Prepare the most complete reviewable Workshop/Lab software release possible from
the verified 0.8.2 source, then merge `dev` into `main` and publish 0.8.3. Preserve
the ordinary procedure and its evidence, identity, ownership and approval gates.
The starting development commit is
`e35012595cf6affc14c8d9dd4d7b399e43544d49`; the published 0.8.2 merge is
`ba83a3f02d675a91ae70c924e17ccf1cc8ea7f6e`.

### Continuation on 3 December 2026

The interrupted candidate was recovered from `dev` commit
`b26f45581d1da2bb555e23fa16aa5e433639edf2`, including all seven development
commits and the draft pull request. The earlier uncommitted parsing correction
was unavailable; it was recreated against the failed Python 3.15 regression.
JSON is now limited explicitly to 128 nested containers before decoding, for
both complete evidence and incomplete fio frames. Four additional methods cover
the depth boundary, escaped strings, accepted byte encodings and rejection of
invalid final evidence after a valid progress snapshot.

Independent visual review also removed the inapplicable SSD discard row from
HDD and restricted settings without changing the other IDs. Publication review
found and closed a recovery gap in historical archives: matching partial drafts
can now resume without replacing assets or changing the latest release. Five
additional publisher methods cover partial drafts and interrupted mutations.
The current-release publisher shares the same draft-discovery helper.

The full terminal matrix, CLI scenarios and software profile were regenerated
against the runtime hash above. The fresh manifest records 217 prompt
interactions; the earlier conversation's report of 218 is not used as evidence.
The [roadmap](ROADMAP.md) records the prioritized remaining scope and its closure
criteria instead of implying universal hardware qualification.

The first merge (`0092b3e4c866ae8f1a7c464c9bdced54673f6778`) passed every
software and aggregate-evidence gate, but publication stopped before creating
any tag or release because the publisher required user-style `permissions.push`
metadata from an Actions installation token. A live development preflight then
confirmed that this token reports `push: false` even though the runner grants
`contents: write`; that user-style field is not a reliable release-capability
test for this token. The correction always asks GitHub to authorize its
nonpersisting release-note-generation endpoint, which
requires `contents: write`. Actual HTTP authorization denials remain failures.
The generated notes are discarded. No tag, draft, asset or remote permission is
changed by this probe. A separate trusted-development workflow checks this live
token path and draft discovery before the next merge. The runtime and all terminal
captures remain unchanged; test/tool receipts are regenerated for the correction.

The endpoint's permission and nonpersisting behavior are documented in
[GitHub's release API reference](https://docs.github.com/en/rest/releases/releases#generate-release-notes-content-for-a-release).

## Completed implementation

| Area | Implemented outcome | Evidence and boundary |
| --- | --- | --- |
| Interface | Coverage/control/output groups, readable values, `0`/Enter/back navigation, individual timing and SSD performance submenus, compact unchanged-plan review and narrow wrapping | Actual program sessions and visual review in the [terminal gallery](TERMINAL_GALLERY.md); the ordinary procedure and default-no Start remain |
| Setting contracts | Shared typed CLI/preference/editor definitions, transactional field/step edits, local Back cancellation and effective read-engine/depth validation | Invalid cross-field combinations are rejected before discovery or before publishing an edit; presentation changes do not invalidate unchanged authority |
| Runtime boundaries | Bounded command-output capture, frozen command provenance, an evidence ledger and extracted observation/reconciliation helpers | Retained regression corpus plus targeted positive, fault and invariant checks; single-file deployment remains |
| Host readiness | Human `--doctor` and machine-readable `--doctor-json` views of the same host/tool observations | Target-free execution, controlled query and malformed-input tests; an available utility does not prove a physical target's capability |
| Qualification | Every item in the 19-case/190-check physical template mapped to supporting software regressions | 54 distinct supporting methods, checked against fresh passing method outcomes; all physical statuses remain `not_run` |
| Reproducibility | Per-method source-bound receipts, CLI byte verification, deterministic packaging, independent rebuild and draft-staged publication | Complete release inputs and interpreter identity must agree; a passing development checkpoint cannot validate changed source |
| Maintenance and history | Current operator/developer documentation, software profiling and authentic historical archive tooling | Explicit current limitations and provenance; no speed, certification or missing-release reconstruction claim |

The changes are checkpointed in scoped development commits. The
[release notes](RELEASE_0.8.3.md) summarize operator-visible changes; the
[architecture guide](ARCHITECTURE.md) records interfaces and remaining structural
debt instead of implying that the large runtime has been completely decomposed.

## Observed interface results

The final capture matrix contains **39 actual sessions, 75 PNGs and 217 prompt
interactions**. It covers ordinary HDD/SSD identity and planning, work-order
checks, settings and submenus, step edits, command/help routes, scoped exceptions,
opt-in logging, completion and restricted/fault conclusions. Viewports include
40/80/120/160 columns and representative heights; plain/no-color/dumb and actual
resize journeys are retained. Raw PTY bytes, readable transcripts and viewport
text accompany the images. Redirected output is captured without a PTY.

All 75 retained layouts were visually reviewed. That review found and closed two
final defects: required markers wrapping onto separate lines at narrow widths,
and an SSD performance entry asking whether to require an already-required full
read. The final rendered plan/work-order and performance views were rechecked.
Old development capture copies were removed.

**584 integrity checks** validate the
[capture manifest](https://github.com/Julesc013/disktest/blob/7404865745692b8fdfa843cf026d56844852dd09/docs/images/startup-manifest.json), including source/generator
hashes, individual buffer bytes, frame offsets, viewport hashes, PNG dimensions
and gallery binding. The historical baseline uses the authentic 0.8.1 source
from its pinned recovery commit and is not credited as current-source coverage.

At 80 columns by 50 rows, the default path through the first Start prompt has:

| Runtime/procedure | Terminal lines | Prompts |
| --- | ---: | ---: |
| 0.8.3 HDD | 66 | 6 |
| 0.8.3 SSD | 70 | 6 |
| Authentic 0.8.1 HDD | 94 | 6 |

The HDD comparison removes 28 lines of startup output while retaining the six
questions. The complete settings menu keeps numbered controls separate from
headings, and Return is `0`/Enter. The conclusion retains its existing emphasis
on verdict, limitations and next action.

## Software validation and profiling

The current synthetic CLI matrix executes all **38 scenarios**. Ordinary and
fault paths use the production planner/executor with synthetic observations;
their expected exits and dispositions remain code-owned. The new SATA geometry
case has 512-byte logical and 8192-byte physical sectors. It does not substitute
for the separate 8192-byte logical NVMe case or hide that case's filesystem gap
on an ordinary 4 KiB-page host.

The software qualification catalog links **19 physical cases and 190 checklist
items to 54 distinct regression methods**. The mapping verifier requires the
actual method IDs to pass and binds the complete input corpus. Multiple links to
one method count once. No checklist row is promoted to a physical pass. See the
[qualification guide](QUALIFICATION_0.8.3.md) for the mapping and workshop sequence.

The full suite's final method count is deliberately taken from its receipt,
because release-gate regressions are part of the same current catalog. Local
checks also exposed unavailable native fio features on the development host;
those skipped native tests cannot support publication. The final release gate
requires all methods to pass in its provisioned interpreter matrix and retains
the [native disposable-file evidence](../tests/native_08/README.md) separately.

The recovered candidate's local Python 3.12.16 run on 3 December executed
**1,344 test methods with zero failures, zero errors and two dependency skips**.
Both skips require the unavailable native Flexible I/O Tester. All bound runtime,
test, tool and fixture inputs remained unchanged. The fresh CLI matrix passed
38/38 cases; the qualification map resolved all 190 items to 54 passing methods.
These local results are a development checkpoint. Publication still requires
zero-skip results from the provisioned Python 3.8/3.12/3.15 matrix, native file
checks and exact-commit package/evidence verification.

The [software profiler](PERFORMANCE.md) completed a source-bound comparison
against 0.8.2 over five synthetic paths, with five measured fresh processes per
source/path and excluded warm-ups. Its per-child CPU/RSS collector avoids
attributing the profiler parent's large allocation to the measured process.
This is process-overhead evidence on a shared host, not a storage throughput
benchmark or a claim that every 0.8.3 path is faster.

## Exact-source release and publication contract

1. Freeze the complete runtime, test/tool trees, fixtures, example configuration
   and physical template. Record one outcome for every current test method,
   including failed subtests and skips. The release gate accepts only complete
   passing outcomes, with unchanged bound inputs.
2. Validate the actual final commit on Python 3.8, 3.12 and 3.15. Retain all
   synthetic CLI buffers, package-verification receipts and the independently
   rebuilt qualification mapping. Retain native regular-file and software-profile
   evidence from the specified CI environment.
3. Independently rebuild the deterministic ZIP from the exact committed tree.
   Verify payload membership, manifest, checksums and extracted-package behavior.
   [Receipt assembly](../tools/assemble_validation.py) produces `VALIDATION.json`
   only when source, interpreter, output and package evidence agree.
4. [Publication](../tools/publish_release.py) first verifies a clean matching local
   tree, remote `main`, the exact tag identity, notes, package and receipts. Its
   default is read-only preflight. Authorized write mode creates a draft, uploads
   missing assets without replacement, and verifies their names, labels, lengths
   and SHA-256 values before publishing the complete draft as latest.
5. An interrupted matching draft can resume by adding missing assets. A different
   tag, release body, asset or changed remote `main` stops publication. A matching
   published release is verified and preserved; the publisher never moves a tag,
   replaces an asset or deletes an interrupted release.

The intended result is `v0.8.3` on the validated `main` commit, with
`DiskTest-0.8.3-python.zip` labelled **DiskTest 0.8.3 (python)**, `SHA256SUMS` and
`VALIDATION.json`. CI and publication receipts establish when that result is
complete. This record does not mark those gates passed in advance.

## Historical recovery

Nine authentic pre-0.8.2 runtime originals are recoverable from pinned Git blobs.
Their deterministic archives preserve the original runtime bytes, filename and
version, with new provenance and checksum records. These are newly assembled
recovered-source archives; the original distribution ZIPs are not claimed to
have been recovered. Historical publication uses the exact recovery commits,
marks releases superseded and preserves the current latest release.

Original 0.6.0 and 0.7.0 sources remain unavailable. They are excluded from the
builder/publisher. Only recovery and verification of their actual originals can
close those gaps. The [history inventory](HISTORY.md) records all nine hashes and
the publication checks.

## Remaining physical and owner work

| Remaining item | Required next evidence or decision |
| --- | --- |
| Named workshop bench and representative drives | Execute the [physical qualification procedure](PHYSICAL_QUALIFICATION.md), retain installed release hash and native observations, and record the bench/controller/firmware scope |
| Hardware persistence, PI, encryption and unusual formats | Obtain the relevant physical/protocol evidence; keep unsupported native effects and unverified claims unavailable |
| Shared controllers and cross-host access | Establish actual concurrency/resource limits and storage-system ownership controls; local cooperative leases are not remote reservations |
| Company/work-order acceptance | Authorized owners define criteria, review evidence and record their signoff; simulations cannot supply that approval |
| Project license | Maintainer chooses the legal grant; no license is invented by this work |
| Missing historical originals | Recover authentic 0.6.0/0.7.0 source bytes or retain their explicit unavailable status |

The supplied physical template still reports pending qualification and company
acceptance, with zero physical checks executed by this software work. Native
regular-file synchronization, synthetic success and source-integrity checks do
not establish physical cache durability, future reliability, sanitization or
intended-system acceptance. Workshop testing closes the documented observations;
unsupported backends require separate implementation and review.
