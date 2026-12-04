# DiskTest RC3 architecture review and implementation design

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

This package records a source-backed review and proposed RC3 changes. Its status
and exact next action are in [WORK.md](WORK.md). Findings must identify concrete
symbols, evidence, impact, confidence and an acceptance test. Measured results,
inferences and proposed targets are distinguished explicitly.

## Review scope

1. Architecture, data ownership, duplicated responsibilities and decomposition.
2. Exceptions, callbacks, state transitions, target/worker custody and debug events.
3. Performance, resource bounds, compatibility obligations and test quality.
4. A consolidated design, ordered implementation packages, regression gates and
   release criteria that preserve the published RC2 reference.

The current deployment contract remains a single Python 3.8-compatible runtime
using the standard library. The design will evaluate modular authored source
and a deterministic single-file artifact against that contract. Policy data must
not become arbitrary executable actions or a second execution authority.

Published RC2 assets, stable 0.8.5 and the independent Adaptive LSBLK product
remain immutable. Physical-device and unassisted-operator qualification are
separate from this source/software review.
