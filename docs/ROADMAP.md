# DiskTest maintenance and qualification roadmap

This roadmap records maintenance and qualification beyond the **0.9.0 software
candidate**. Use the current [0.9 requirement map](0.9.0/REQUIREMENT-STATUS.md)
and [qualification gates](0.9.0/QUALIFICATION-STATUS.md) before treating its
software or publication work as finished. Optional new backends keep their
explicit [conditional dispositions](0.9.0/CONDITIONAL-SCOPE.md).

The [support matrix](SUPPORT_MATRIX.md) defines the current product boundary.
The inherited [requirements crosswalk](REQUIREMENTS_CROSSWALK.md) and
[0.8.3 implementation record](WORK_0.8.3.md) preserve their historical IDs and
source scope. They do not substitute for current candidate evidence.

## Current direction: RC5 as the stable 0.9 / 1.0 foundation

The active [RC5 dossier](0.9.0/rc5/README.md) is based on exact RC4 publication and current dev investigation. It is a planning checkpoint, not shipped behavior. [Findings](0.9.0/rc5/REPORT.md) · [Prioritized work](0.9.0/rc5/PLAN.md) · [Acceptance register](0.9.0/rc5/work-items.csv).

| Priority | Next work |
| --- | --- |
| First | One complete event/log/output contract; repair reproduced machine and journal defects, preserve safety and outcome semantics |
| Foundation | Share typed request/settings/data/operation owners; decompose large execution/discovery/presentation coordinators; remove only proven obsolete internals |
| First use | Automatic bounded adaptive/stock/basic/custom/none startup listing; clear selection/review, navigation, modes, actual full gallery, current start guide |
| Delivery/compatibility | Four core formats and full actual upgrade/rollback/install/uninstall/config/lifecycle; Debian mandatory, more named Linux/guest/rescue environments, every CPython 3.8–stable minor and latest preview |
| Qualification | Exact-source software/native regular-file/performance/capture gates, new immutable RC5; historical external G5 and R5-G11 before stable 0.9 and 1.0 |

Attempt native target-free BSD/macOS/other Unix compatibility where feasible. Do not promise native storage procedures on unqualified platforms. Windows and actual non-Linux native storage backends remain separately qualified later projects. Optional new native package families require their own lifecycle proof.

## Next workshop session

| Priority | Work | Closure evidence |
| --- | --- | --- |
| First | Qualify the installed package on the named bench with one expendable ordinary HDD and one SSD | Release/package hash, target-free doctor output, verified labels, native results and completed applicable rows in the [physical template](PHYSICAL_QUALIFICATION_TEMPLATE.json) |
| First | Review the complete startup and settings journey in the actual workshop terminal | Operator observations covering target identity, destructive effects, readable settings, `0`/Enter navigation and deliberate default-no Start; screenshots alone do not establish operator acceptance |
| Next | Exercise interruption, two independent drives, target-alias contention and optional logging | Actual worker exit/containment, incomplete coverage on cancellation, conflicting-target refusal and synchronized log results |
| Next | Add the HBA, protocol, OEM and protected-device classes needed by this workshop | Named controller/firmware/utility combinations and per-case observations; untested combinations stay outside the qualified bench scope |

Use the sequence and acceptance criteria in
[qualification and workshop acceptance](QUALIFICATION_0.8.3.md). Start from the
published package, retain the exact invocation and redacted output, and create a
reproducible issue for each observed failure. Safety, data-integrity and incorrect
disposition defects take priority over presentation or performance refinements.

## Software maintenance

| Priority | Remaining work | Requirement IDs | Completion criterion |
| --- | --- | --- | --- |
| High when observed | Correct specific compatibility failures from native tools, older devices or the workshop controller | D06, D10, V04 | Preserve the captured failing response as a fixture, pass the smallest relevant regression and repeat the affected physical case; do not introduce a model-wide success exception |
| High when observed | Resolve false refusals, incorrect coverage or unnecessary repeated startup output | X04, X05, X07 | Demonstrate the original failure and corrected outcome with the same approved procedure; preserve hard restrictions and fresh approval boundaries |
| Maintenance | Continue decomposing broad discovery and execution responsibilities; consolidate decision maps where their semantics match | A01, A03, A12, X02, X07 | Smaller cohesive components behind existing entry points, unchanged required effects and regression outcomes, and a justified reduction in duplicated logic |
| Maintenance | Further validate remaining mutable observation payloads and their units/provenance | A03, E07 | Preserve source, target, timing and units; unresolved or unattributed evidence cannot silently become success |
| Measurement first | Reduce repeated expensive probes and tune supported read-engine settings for the actual bench | A13, X05, V10 | Before/after traces on the same hardware and workload, unchanged safety observations and exact coverage, and bounded throughput/CPU/memory results |

The [architecture guide](ARCHITECTURE.md#8-structural-debt-that-remains) describes
the current component boundaries. A refactor needs a concrete maintenance or
correctness benefit; file size or test totals alone do not justify a rewrite.
Keep the source-folder and single-file portable delivery, accepted defaults, independent default-on logging and
standard-library runtime unless a separately reviewed change establishes why
they should change.

## Separate backend projects

These effects or claims remain outside the enabled 0.9 scope. Each needs an
explicit command/completion contract, preservation and partial-effect handling,
software evidence and an appropriate hardware qualification plan before it can
be enabled.

| Scope | Current boundary | Evidence needed before support |
| --- | --- | --- |
| Native SCSI UNMAP / NVMe DSM alternatives — C15 | Existing approved `blkdiscard` route only | Exact native range/limit negotiation, partial-completion semantics and real-device qualification; no automatic destructive fallback |
| Segmented parallel reads — F04 | One exact read stream with supported engine/depth selection | Nonoverlapping complete ranges, bounded resources, interruption semantics and measured benefit on representative hardware |
| Unusual-format surface I/O — D08 | Supported diagnostics and destination-system handoff | A backend for the actual exposed endpoint and format, with verified data/protection geometry and completion evidence |
| Full end-to-end protection information — D09 | Preserve and revalidate reported PI configuration | Tag generation, transport and validation through the named host/controller/device path |
| Broader enterprise encryption/security observations | Preserve available ATA/security evidence; no unlock or key change | Authoritative protocol observations and physical fixtures for the supported TCG/Opal or other security states |
| Remote ownership and crash continuation | Cooperative local leases; matching saved settings can prepare a fresh approved run, but no old coverage or authority is imported | Independently reviewed reservation/continuation design and evidence that stale state cannot authorize a replacement target or ambiguous repeated write |

## Owner decisions and source recovery

| Item | Closure |
| --- | --- |
| Company/work-order acceptance | The authorized owner records applicable criteria, reviewed evidence and approval. The software cannot supply that authority. |
| Project license | The maintainer chooses and publishes the intended license; no release invents a legal grant. |
| Original 0.6.0 and 0.7.0 releases | Recover and verify authentic original bytes. Preserve the explicit gap if unavailable; do not relabel later source. |
| Historical archive publication | Verify the nine recoverable source archives against [the history inventory](HISTORY.md), preserve superseded status and the current latest release. |

## Release progression

The RC train deliberately brings the coherent 1.0 design into stable 0.9, while leaving room for another immutable candidate if evidence disproves that design. Stable 0.9 requires its distinct source, completion of applicable R5-G11 and the historical G5 external gates. In 1.0, unset operational file logging changes from debug to verbose (the version policy already selects that default); reviewed explicit choices are preserved. Linux and Python 3.8+ remain the primary application scope through 1.0. Native storage operations on Windows 10/7, Intel macOS, BSD and other Unix require independent platform-specific safety and qualification; RC5 may investigate native target-free support. Package repository publishing and native deb/rpm formats remain optional, not substitutes for qualified portable/managed delivery.


Develop and checkpoint changes on `dev`. The exact
`release/disktest-VERSION` route publishes an explicitly non-latest prerelease
after its required software validation. Main has an automatic stable publisher;
do not use that route to bypass the named stable-promotion gates. Publish
packages and permanent receipts from the actual validated source and verify
public downloads. A workshop defect should lead to a focused patch and
requalification of the affected scope. Hardware-support and operator-acceptance
claims require their named observations; a version number or test total cannot
supply that evidence.
