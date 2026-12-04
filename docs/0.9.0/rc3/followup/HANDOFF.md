# Fresh-chat handoff: RC3 breaking-change and platform programme

**Updated:** 5 December 2026 AEDT. **Stage:** report/design/plan and independent
documentation/source validation complete; committed dev handoff.
RC3 runtime work has not started. The next development session starts F00/F01.

## 1. Read these first

1. Repository `AGENTS.md`, `CONTRIBUTING.md` and [live checkpoint](../../../WORK_0.9.0.md).
2. [Follow-up report](REPORT.md), [normative decisions](DECISIONS.md) and
   [active implementation/acceptance plan](PLAN.md).
3. [Output/CLI design](audits/OUTPUT-AND-CLI.md),
   [Windows feasibility](audits/WINDOWS-FEASIBILITY.md) and
   [Linux/macOS/FreeBSD feasibility](audits/UNIX-PLATFORM-FEASIBILITY.md).
4. [Original findings](../FINDINGS.csv) and [original report](../REPORT.md), then
   only the source audits/probes needed for the selected regression work.

The new decision delta supersedes old preservation of readable/native mode names,
partial log levels, bounded full-history projections, custom flattened `.py`
generation, an immutable Python 3.8 floor and the old implementation ordering.
It preserves original measured RC2 evidence and correctness/custody obligations.
Targeted old design/plan/gate sections point to the new contracts.

## 2. Exact source and durable state

- Repository: `Julesc013/disktest`; work on `dev`.
- Follow-up starting dev: `8f3b4aac26467ad4c93ffeb42ece45032591c8e9`.
- First follow-up remote charter commit:
  `d5c17f4808f18046898ec85e9ff272b1c9ae4c04`.
- Specialist-research remote commit:
  `3bd251187c1edf444b1966dbd579354d504b90f8`.
- Consolidated report/design/plan remote commit:
  `e254676b0b76d236ef9315340a68b646c4cafe79`.
- Runtime remains published RC2 source:
  `78ca6ece36e40464babc7e9bd76958fb7a380866`, version `0.9.0-rc.2`.
- Runtime SHA-256:
  `13d0681c807627d29d5c6b451ff1ba04b4b43f02c069164e7301db27922b4feb`.

The final-validation checkpoint follows those known commits. A file
cannot record its own eventual commit hash: inspect actual local/remote HEAD,
status and log before continuing. Preserve intervening work. Prior chat summaries
and local preparation commits are not a substitute for the remote ref/tree.
No main/tag/release asset or independent Adaptive LSBLK bytes changed in this work.

## 3. Owner direction that must survive a context reset

Necessary breaking internals, CLI/interface, schemas, compatibility and deployment
changes are authorized. Deliver in frequent coherent commits with detailed
problem/behavior/validation descriptions. This completed turn's scope is another
investigated report and plan committed to dev, with runtime development in a fresh
chat; do not infer that a port or RC3 release has already happened.

The recommended screen presets are concise, normal, verbose and debug. Normal
is default. Concise must preserve durable material decisions and summary history;
no default alternate-screen interface. No minimal or intermediate level. Verbose
and debug preserve the same complete application event set, human transcript
versus machine JSONL. Complete logs are opt-in and independent: default debug
in 0.9, verbose in 1.0; explicit saved choices survive.

Selected complete logs have no intentional lifetime size/count cap. Capture bytes
before decoding/sanitization/parser retention, including cleanup output; bound
RAM/records/queues instead. Required display/control/log sink failure stops new
admission while custody/finalization continues. Never silently lose output or
claim crash-proof durability. Early/late capture, per-sink completeness and
caller-owned output pipes have explicit contracts in the decisions.

Debian/HBAs are the workshop reference. Native Windows support including Windows
10 is required as a target. Arch is the recommended first additional Linux lane.
Windows 7 is desirable, conditional on a real Python 3.8/shared-core/custody
decision. Intel macOS and FreeBSD are separately bounded investigations; other
BSD systems remain unqualified. Support is per operation/environment and evidence
layer. Tool availability is not HBA, target-binding or persistence proof.

## 4. Recommended architecture and unresolved gates

One portable core owns settings/policy/planning/approval/evidence. Native providers
own identity/topology, target handles, supervision, operations, trusted tool
resolution, evidence destinations and terminal behavior. Existing `platform`
means intended-system acceptance, not host OS; keep these concepts separate.
CLI and wizard construct one typed request path. Native API calls have real typed
request/result events; do not invent shell commands for them.

Use ordinary Python modules and evaluate reproducible `.pyz` distribution; do
not build a source-flattening compiler by default. A conventional package is the
fallback. Preserve full authored-source provenance and real worker/artifact tests.
Resolve the actual workshop runtime and Win7 decision before raising syntax/API
requirements. Provisional modern floor is Python 3.11 if Debian 12 is needed and
Win7 is deferred; no baseline change is implemented or presumed complete.

Windows's highest-risk early proof is actual approved-handle binding plus native
process custody. A utility reopening `PhysicalDriveN` does not inherit a retained
handle's identity proof. Qualify processes/disposable files first, then raw device
binding only after identity/topology/exclusion exists. Do not classify firmware
self-tests, dismount/offline or filesystem creation as read-only inventory.

The precise required Windows operation set, actual tower versions/HBA identities,
Win7 maintenance decision, native host access, packaging proof and optional
macOS/FreeBSD release ranges remain inputs for F00. Their absence did not block
this report; it prevents honest native/hardware support claims and firm timing.

## 5. Next concrete actions

1. Verify dev, remote refs, clean/dirty state and runtime/source identities.
2. Begin **F00/F01**: freeze the request/event/CLI/schema/exit contracts and support
   inventory; add independent red/green assertions for the first review's reproduced
   scalar, settings, fault/finalizer, debug, parser/wrapper and checksum defects.
3. Run bounded package/worker and native Windows custody proof slices where hosts
   exist. Record unavailable prerequisites honestly; do useful portable work meanwhile.
4. Follow F02–F13 and FG01–FG14, migrating one owner at a time and updating the live
   checkpoint. Do not implement against an obsolete original WP-06/WP-10 table.

Keep target identity, fresh approval, actual custody, exact coverage and cause-
specific finding closure. Unknown activity cannot become completion or permission
for replacement work. No approval/coverage comes from saved settings or replay.
No physical target is authorized by this handoff alone. Keep private workshop
records out of public fixtures and preserve Adaptive LSBLK independently.

## 6. Validation and limits of this checkpoint

Three specialist source/primary-document reviews and independent cross-review
were completed. Integration incorporated raw-capture/cleanup coverage, slow
display sinks, positive log-backing separation, bootstrap overflow, conditional
mode invariance, shared-code Win7 constraints, Windows dependency ordering,
privilege-entry tests and complete failure history with bounded records.
Final checks passed for local links/anchors, immutable source references/ranges,
the allowed documentation-only change surface, unchanged runtime hash and
whitespace. The [validation receipt](VALIDATION.json) records exact counts and
document hashes. The containing commit is synchronized and its tree verified
against dev before the handoff is reported; inspect live refs on resumption.

No new runtime test run, physical disk operation, native Windows/macOS/BSD port
execution, new benchmark, image regeneration or candidate publication occurred.
The original review's 43 focused passing tests and measurements keep their old
source/scope; they are not results for this proposed redesign.
