# DiskTest RC3 architecture review and implementation design

**Later owner direction:** the completed [follow-up report/design/plan](followup/README.md)
supersedes conflicting output, CLI, runtime/deployment and platform proposals here.
Start from [its handoff](followup/HANDOFF.md) and F00/F01. This first review’s
findings and measured receipts remain RC2 evidence; they do not certify a port.

Started 5 December 2026 (AEDT), at the owner's request for a comprehensive code
review and a concrete refactoring, decomposition, optimisation, hardening and
maintenance plan.

## Audited baseline

- Development checkpoint: `510379f6a7bea72c06e3ef858600e8952b6e4f15`.
- Published RC2 source: `78ca6ece36e40464babc7e9bd76958fb7a380866`.
- Runtime: `0.9.0-rc.2`, SHA-256
  `13d0681c807627d29d5c6b451ff1ba04b4b43f02c069164e7301db27922b4feb`.
- The two commits have identical runtime, tests, tools, installer, captures and
  workflows; the later checkpoint records public-download verification.

This package records a completed source review and proposed RC3 changes. Its
status and exact next action are in [WORK.md](WORK.md). Runtime changes remain
unimplemented. Findings identify concrete symbols, evidence, impact, confidence
and an acceptance test. Measured results, inferences and proposed targets are
distinguished explicitly.

## Read the deliverables

1. [Complete report](REPORT.md): recommendation, reproduced findings, architecture,
   measurements, compatibility, test quality and completion criteria.
2. [Findings register](FINDINGS.csv): 22 items with evidence class, owner, source,
   limits, proposed change, validation gates and work-package mapping.
3. [Design](DESIGN.md): nine architecture decisions and concrete data, control,
   evidence, event, compatibility and build contracts.
4. [Implementation plan](IMPLEMENTATION-PLAN.md): fourteen ordered packages and
   coherent commit boundaries, from focused regressions through candidate release
   and continuing qualification.
5. [Validation matrix](VALIDATION-MATRIX.md): sixteen boundary/property gates,
   six proposed performance/resource gates and explicit qualification layers.

### Specialist source reviews

| Review | Focus |
| --- | --- |
| [Architecture and data](audits/ARCHITECTURE-AND-DATA.md) | Shared definitions, state ownership, operation completeness, compatibility and modular authoring |
| [Control and debug](audits/CONTROL-AND-DEBUG.md) | Fault handling, finalization, custody, recovery accounting, control state and debug projections |
| [Performance and validation](audits/PERFORMANCE-AND-VALIDATION.md) | Measured scaling, parser/control interaction, packaging, resource bounds and test quality |

### Reproducible evidence

- [Static inventory generator](measurements/source_inventory.py) and
  [receipt](measurements/source-inventory.json): source-bound AST/line/byte counts;
  repeated text is a candidate for review, not an automatic defect.
- [Control/debug probe](measurements/control-debug-probe.py) and
  [receipt](measurements/control-debug-receipt.json): simulated events, internal
  fault, diagnostic eviction and disposable-descriptor finalization.
- [Performance measurement index](measurements/PERFORMANCE-README.md): two probe
  scripts and seven receipts with exact reproduction commands and scope limits.
- Architecture audit section 8 includes the complete import-only scalar/view
  reproduction and its positive controls.

The retained review evidence is CPython 3.12.16 software evidence. The 43 focused
existing tests passed; the full interpreter/native/hardware release programme
was not rerun for a documentation-only review. No RC3 release is asserted.

## Review scope

1. Architecture, data ownership, duplicated responsibilities and decomposition.
2. Exceptions, callbacks, state transitions, target/worker custody and debug events.
3. Performance, resource bounds, compatibility obligations and test quality.
4. A consolidated design, ordered implementation packages, regression gates and
   release criteria that preserve the published RC2 reference.

The audited RC2 deployment is a single Python 3.8-compatible runtime using the
standard library. The follow-up reopens that contract and recommends ordinary
modules plus a proven package/optional `.pyz`; see FD09/FD10. Policy data must
not become arbitrary executable actions or a second execution authority.

Published RC2 assets, stable 0.8.5 and the independent Adaptive LSBLK product
remain immutable. Physical-device and unassisted-operator qualification are
separate from this source/software review.
