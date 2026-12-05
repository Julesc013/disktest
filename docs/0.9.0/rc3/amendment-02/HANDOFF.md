# Fresh-chat handoff: RC3 amendment 02

**Updated:** 5 December 2026 AEDT. **Scope:** completed investigation/design and
implementation plan, not an implemented or released RC3. Read actual Git state
before relying on any remembered chat. The latest owner direction is captured in
[AMENDMENT.md](AMENDMENT.md); [PLAN.md](PLAN.md) is the active development sequence.

## 1. Resume from these facts

Repository: `Julesc013/disktest`. Work on `dev`, preserving intervening work and
uncommitted changes. This amendment started at
`0cefc93d0e34281c8881c023d78790d67ad118c3`. Its initial documentation charter was
committed remotely as `6a8a1cd643805cb75c0aa1ecd2d7ef0b472e1fa7`. Specialist audits
are in `3e401c8bd3ad58f553a5157b52be169345047d2d`; report/plan/navigation integration
is `b70f99d92dfe321ad0dbf7d2f57319f337b6e7a6`, tree
`957208cf47e2c50dcbc31bb2e19769ea93012ea5`. The final validation/checkpoint commit
follows that integration; inspect the actual remote ref. A checkpoint cannot
embed its own eventual commit SHA.

Runtime remains published **0.9.0-rc.2**, source
`78ca6ece36e40464babc7e9bd76958fb7a380866`, SHA-256
`13d0681c807627d29d5c6b451ff1ba04b4b43f02c069164e7301db27922b4feb`.
No RC3 runtime/installer/build/CI changes, platform qualification, physical-disk
operations, new captures or release publication occurred in this planning turn.
Historical software receipts qualify only their stated source and scope.

Read in order:

1. Root AGENTS.md, CONTRIBUTING.md and docs/WORK_0.9.0.md.
2. This directory's README, AMENDMENT and PLAN.
3. The logging, Linux-packaging and target-selection reports in `audits/`.
4. Original [FINDINGS.csv](../FINDINGS.csv), its three source audits and retained
   [validation matrix](../VALIDATION-MATRIX.md) for reproduced defects and controls.
5. The earlier follow-up only for unaffected event/CLI/architecture detail; its
   contradictory product requirements are superseded here.

The final documentation/source-integrity receipt is [VALIDATION.json](VALIDATION.json).
Its containing Git commit binds the checkpoint; listed hashes bind reviewed
documents. It is not a software, distro, hardware or operator qualification pass.
Older validation receipts remain immutable descriptions of their historical
committed snapshots; later navigation edits do not update that old evidence.

## 2. Requirements now in force

- One log choice: none, concise, normal, verbose, debug. Operational logging is
  on by default: debug in 0.9, verbose in 1.0. Explicit none/level choices override
  defaults. Display selection is independent.
- Concise/normal files are declared filtered summaries. Verbose/debug preserve
  the same complete application event scope, human versus JSONL. No hidden full
  log behind a summary selection. No intentional total history cap; bounded
  queues/parser/UI state and honest crash/delivery/persistence limits still apply.
- One protected invocation journal begins before bulk inventory, after bounded
  bootstrap setup and positive backing proof. It records invalid selections,
  retries and cancellation. Actual targets get fresh epochs and authority.
  Target/log separation remains mandatory, including managed inspection sessions.
- Linux only through 0.9 and 1.0. Windows, macOS, BSD and other Unix implementation
  move to a 2.0 investigation backlog. No current Windows10/Win7 gate or stubs.
- Keep Python 3.8 application compatibility where safe/practical; it is already
  the baseline. Raising the floor needs a concrete API/maintenance justification.
  Recommend maintained distro/vendor runtimes; compatibility is not upstream
  interpreter maintenance.
- Source-folder execution requires no build/install; thin disktest.py uses its
  complete module/resource tree. A pyz provides the single-file portable route.
  Installed command is disktest. One core/bootstrap serves all routes.
- Extend the existing user/system/portable/custom installer. Generic user default
  remains; a trusted system installation is recommended for the privileged tower.
  User-owned installs are not automatically eligible for sudo. Preserve isolated
  startup/trusted ancestors and prove the boundary before application imports.
- GitHub downloads remain sufficient through 1.0. Complete source and portable
  artifacts are primary; standard packaging is useful; deb/rpm are conditional on
  lifecycle proof. No apt/dnf repository, PyPI upload or bundled interpreter required.
- Retain empty initial/Change drive selection. Unify actual usage/layout facts,
  warn about partitions/signatures accurately and retain operation-specific holds.
  Repeated confirmation cannot authorize active-use/unknown/custody conflicts.
- Necessary breaking changes are authorized, with benefits, explicit migrations,
  source-bound tests and removal of obsolete paths after consumers migrate.

## 3. Source findings that should guide the first implementation

The current runtime **already has no default `/dev/sda`**. Do not introduce a
replacement selector to fix a nonexistent default. The installer **already
creates command wrappers** and implements multiple scopes, preview/apply,
ownership and interrupted-operation recovery. Extend it instead of duplicating it.

Concrete newly inspected gaps are documented with pinned references in the audits:

- Selection retry is conditioned on `not log.active`; turning logs on by default
  without decoupling this changes recoverability.
- The existing drive card derives a short in-use label from mounts/holders while
  fuller reasons are assessed elsewhere. One typed assessment should drive both
  explanation and appropriate checks without collapsing independent validators.
- Existing logging begins after target/settings; default-on alone will not make
  startup complete. Its bounded prelude cannot become an unlimited session buffer.
- Current backing guards intentionally reject unsupported Btrfs/overlay cases.
  Expanded Fedora/rescue claims require a real proof or an actionable refusal.
- The raw source path recommends generic sudo Python, while the managed launcher
  has stronger pre-execution trust checks. The runtime's own trust description is
  advisory; code already executing cannot certify its earlier startup.
- Root-owned private parents can make operator-upload access impossible even
  when a file has the expected owner. Verify destination ownership and traversal
  from the intended account; do not silently add a new ownership policy.

These are source observations and design implications, not newly demonstrated
exploits, hardware failures or qualification passes. Original 22 findings still
need their mapped fixes/dispositions. The plan does not abandon scalar validation,
mutable settings, exception/finalizer defects or measured processing weaknesses
in favour of packaging work.

## 4. First concrete development action

Begin **A-WP-00 and A-WP-01**, not the old F00/F01 Windows/opt-in programme.

First inspect branch/status/remote/source identity and the actual publication
route. Record contracts and produce small disposable proofs of protected early
logging, target epochs and isolated source/pyz worker startup. Freeze log defaults,
command scope/precedence, settings migration and destination/access behavior.
Then pair reproduced defects with independent corrected-behavior assertions and
positive controls. A failed proof may narrow a route; it must not weaken a guard.

Proceed through owned module extraction, complete events/sinks, default logging,
target assessment, CLI/presentation, packaging/installation and Linux qualification
as mapped in PLAN. Test actual 3.8 and named newer runtimes; document named distro
images rather than claiming all Linux. Physical HBA/drive and unassisted-operator
evidence remain separate and open until performed on specified equipment.

## 5. Recovery and review discipline

Make frequent coherent commits with problem, changed contract, evidence and limits.
Update the live checkpoint with exact source, failed/skipped gates and the next
action. Keep one working checkout unless isolation is needed; avoid redundant
archives/worktrees or bulk test logs. Tests use bounded disposable data and retain
compact receipts. Preserve independent Adaptive LSBLK byte-for-byte.

Do not replay logged commands, treat saved settings as approval, auto-unmount a
target, silently disable logging, turn unknown topology into independence, or
publish an optional package/distro claim from simulation. Later destination
changes cannot undo earlier journal writes. Full-read stress is an active
operation even when it does not write test data.

Regenerate real samples/tutorials/images only after behavior and captures freeze.
Release a new immutable RC3 through its actual candidate route after exact-source
gates; preserve RC2 assets. Stable promotion has its own physical/operator gates.
