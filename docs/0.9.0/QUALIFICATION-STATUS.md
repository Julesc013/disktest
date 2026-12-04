# DiskTest 0.9.0 candidate qualification status

Updated 4 December 2026 (AEDT). Candidate identity: **0.9.0-rc.1**. This is the live qualification record; historical planning/audit receipts retain their original source and scope. A version string, source archive, screenshot or passing mock is not evidence that an unperformed physical/operator task passed.

## Current gates

| Gate | Status at this checkpoint | Required closure |
| --- | --- | --- |
| G0 — Intake | Complete | Original documents, amendments, source refs and frozen companion identities reconciled; development on dev with recoverable commits |
| G1 — Core correctness | Named core corpus passed at the recorded checkpoint; subsequent source still under regression | Current exact-source mixed-cause, closure, process/custody, typed-stop and terminal-accounting positives and negatives pass |
| G2 — Core behavior | Integration in progress | Strict completion provenance, all-route recovery, saved-settings migration and policy/adapter/remedy cases pass on the candidate |
| G3 — Interface and installation | Integration in progress | Current PTY/shell/installer, independent ownership, permission/conflict rollback, command semantics and output-density cases pass |
| G4 — Candidate software | Pending final source freeze | Actual Python 3.8/3.12/3.15 suite, CLI scenarios, native regular-file checks, exact packages, source-bound captures and repeated software measurements |
| G5 — Named hardware and operators | Not run | Authorized expendable targets on named benches plus recorded unassisted operator tasks appropriate to the intended claims |
| G6 — Publication | Not yet performed | Exact validated source, immutable candidate/product tags, coherent assets/receipts, verified public downloads and latest-product routing |

The final release assets must identify the source that actually passed G1–G4. Preparation receipts from earlier commits, source-only checks and compatibility parsing cannot substitute for that execution. The complete suite retains failures/errors/skips explicitly. Current details and the next unfinished action are in [WORK_0.9.0.md](../WORK_0.9.0.md).

## External qualification still required

No physical disk target or named workshop/controller configuration was authorized or accessed during this development session. No unassisted operator study was performed. Native tests used disposable regular files and actual owned processes. Simulated storage fixtures exercise classification, policy, command building, evidence and UI; they do not establish device/cache/controller behavior.

Use [PHYSICAL_QUALIFICATION.md](../PHYSICAL_QUALIFICATION.md) and its retained template to record exact package/runtime hashes, host/interpreter/tool versions, controller/transport, verified target identity/geometry, intended procedure, approved effects and the actual outcome. The owner must identify expendable media and authorize destructive cases. Relevant coverage includes the ordinary HDD/SSD procedures, actual persistence/verification semantics, permitted protocol/backend/sector combinations, interruption and target-use changes, local lease contention, logging/report delivery and the stated limits of any firmware activity.

For operator qualification, record representative users performing target selection/identity comparison, identifying destructive effects and required evidence, selecting optional recording, editing coverage, returning from nested views, changing drive, approving exactly the displayed scope, interrupting safely, and interpreting/saving the result. Retain task errors, assistance, confusion and actual outcomes. PTY automation and screenshots establish program behavior/layout; they do not establish tutorial-free usability or population accuracy.

## Release disposition

When G1–G4 pass, the authorized delivery is an explicitly versioned **software prerelease**, with G5 still open. The candidate publication branch is `release/disktest-0.9.0-rc.1`; the tag is `v0.9.0-rc.1`, and `make_latest=false` preserves the existing stable release. Stable 0.9.0 promotion must not silently turn an unperformed G5 task into a pass or merge into automatic stable publication prematurely.

Adaptive LSBLK has an independent distribution identity, exact frozen original bytes, product-specific qualification and `adaptive-lsblk-v2.0.0`. Its publication cannot select a DiskTest asset, change DiskTest's runtime version, update an externally owned provider, or replace the repository's latest stable release.
