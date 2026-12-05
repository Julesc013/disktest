# DiskTest development instructions

Read CONTRIBUTING.md and docs/WORK_0.9.0.md before editing. The latter is the current development and interrupted-session recovery checkpoint. Inspect actual branch, HEAD, status and remote refs; preserve intervening work.

The 0.9 specification and original R3 work are in docs/0.9.0/planning/. Read docs/0.9.0/rc3/amendment-02/README.md and its current amendment/plan/handoff before earlier RC3 proposals. The owner's latest 5 December direction keeps 0.9/1.0 Linux-only, defers non-Linux ports to 2.0, prefers Python 3.8 where safe/practical, and requests coherent source/portable/installed delivery. Necessary breaking changes remain authorized but must have explicit benefits, migrations and tests. RC3 implements the amendment in disktest_core and its source, pyz and managed entry points. Bind qualification claims to the exact candidate receipts. Extend existing operation, evidence, approval, Runner and installer boundaries. Use source-bound synthetic or disposable-file regressions and positive controls for correctness changes.

Work on dev in frequent coherent commits with detailed problem/behavior/validation descriptions. Update the recovery checkpoint with current source identity, requirement progress, exact failing/skipped gates and the next concrete action. A checkpoint cannot contain its own eventual commit SHA.

Preserve target identity, actual worker custody, cause-specific finding closure, exact coverage, deliberate approval and guarded cleanup. Unknown activity cannot become completed work or permission for replacement work. Saved settings confer no prior authority or coverage.

Keep Adaptive LSBLK independent and byte-exact. Amendment 02 changes logging to a single none/concise/normal/verbose/debug choice, default debug in 0.9 and verbose in 1.0; explicit choices override defaults and display remains independent. Concise/normal are declared summary logs, verbose/debug complete transcripts under their capture contract. Qualification export remains opt-in. RC3 implements these semantics. Preserve explicit selections during migration. Exact copyable commands preserve argument and quoting semantics even where an unbreakable token exceeds ordinary prose width.

Before merging or publishing, inspect the current automatic release route and validate the exact committed candidate and actual publication source. Report software, hardware and operator evidence separately. Original private workshop records and attachments are not public fixtures; use sanitized synthetic derivatives.
