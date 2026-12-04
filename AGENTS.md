# DiskTest development instructions

Read CONTRIBUTING.md and docs/WORK_0.9.0.md before editing. The latter is the current development and interrupted-session recovery checkpoint. Inspect actual branch, HEAD, status and remote refs; preserve intervening work.

The 0.9 specification and R3 implementation order are in docs/0.9.0/planning/. The owner's 5 December RC3 follow-up authorizes necessary breaking changes to internals, CLI, schemas, compatibility and deployment; read docs/0.9.0/rc3/followup/README.md and its current decision/handoff documents before implementation. The published RC2 single-file/Python 3.8 contract remains the audited baseline, not an automatic veto on a deliberately reviewed RC3 change. The current follow-up task is report/design only. Extend the existing operation, evidence, approval and Runner boundaries. Use source-bound synthetic or disposable-file regressions and positive controls for correctness changes.

Work on dev in frequent coherent commits with detailed problem/behavior/validation descriptions. Update the recovery checkpoint with current source identity, requirement progress, exact failing/skipped gates and the next concrete action. A checkpoint cannot contain its own eventual commit SHA.

Preserve target identity, actual worker custody, cause-specific finding closure, exact coverage, deliberate approval and guarded cleanup. Unknown activity cannot become completed work or permission for replacement work. Saved settings confer no prior authority or coverage.

Keep Adaptive LSBLK independent and byte-exact. User logging and qualification export remain opt-in. Exact copyable commands preserve argument and quoting semantics even where an unbreakable token exceeds ordinary prose width.

Before merging or publishing, inspect the current automatic release route and validate the exact committed candidate and actual publication source. Report software, hardware and operator evidence separately. Original private workshop records and attachments are not public fixtures; use sanitized synthetic derivatives.
