# RC3 implementation and recovery checkpoint

Started 5 December 2026 AEDT from clean `dev` at
`a8cab186c2c5f3dd6a0f9ccc831bafb0c020a4f0`.
The owner has now authorized implementation, testing, documentation and release
of **0.9.0-rc.3**. Amendment 02 is the active product contract. This checkpoint
records implementation work; historical audit receipts remain unchanged.

## Fixed contracts

- Linux only through 1.0; application compatibility floor Python 3.8. Actual
  interpreter and named image execution are required for qualification claims.
- Canonical request verbs: wizard, inspect, plan, run, doctor and catalog.
  Existing flags normalize to the same request. Inspect performs bounded
  observations only; plan grants no execution authority; run retains every
  existing identity, work-order, policy and effect approval gate.
- Display levels: concise, normal, verbose, debug. Log levels add none. Explicit
  choices override saved choices and the release default. Unset operational logs
  use debug in 0.9 and verbose in 1.0. Device-free helpers and simulation are
  file-free unless explicitly logged. Summary and complete projections identify
  their coverage honestly; debug uses JSONL with reversible native-byte chunks.
- Event schema, settings semantics and package metadata have independently named
  revisions. Events describe observations and decisions and never grant authority.
  Saved settings restore selections only, never approval, coverage or worker state.
- One protected invocation journal may span selection retries. Actual targets
  have fresh epochs. Unknown or overlapping backing prevents target admission.
  Explicit none creates no automatic journal or recovery companion.
- One version authority and one runtime core serve extracted source, pyz and
  the managed installed command. Privileged entry proves trust before imports.
  The independent Adaptive LSBLK artifact remains byte-for-byte unchanged.
- Support states are qualified, available-but-unqualified, unavailable and
  unverified, scoped by operation and environment. A container or disposable-file
  pass does not qualify a physical drive, HBA, firmware or unassisted operator.
- Existing exit statuses remain authoritative during request normalization:
  argument errors are 2; evaluated outcomes retain their canonical exit status;
  interruption/input-required/internal/delivery failures must remain explicit.
  No command silently relaxes active-use, topology, identity or custody holds.

## Ownership and integration

| Stream | Scope | Checkpoint |
| --- | --- | --- |
| Core | Scalar/settings ownership, internal faults, finalizers, typed dispatch/control, HPE guidance | CORE-WORK.md |
| Output | Complete events/sinks, logging lifecycle, projections, parser/wrapping | OUTPUT-WORK.md |
| Packaging | Source/pyz/installed bootstrap, installers, builders, Linux CI | PACKAGING-WORK.md |
| Integration | Usage/layout, typed requests, evidence/performance integration, docs/captures, publication | This file |

Three isolated worktrees prevent concurrent monolith edits from overwriting each
other. They are temporary development isolation, not separate runtime engines.
Each reviewed commit is integrated onto dev; the module move follows the behavior
commits so an extraction does not hide safety changes.

## Initial environment and gates

The local host is Debian 13.7 x86_64, kernel 6.18.64, CPython 3.12.16. Native fio,
smartctl and nvme utilities and additional Python interpreters are absent at
intake. Missing prerequisites are not passes. Existing CI executes actual Python
3.8/3.12/3.15; its candidate route is inspected before publication. No physical
target is specified or authorized for this session.

Direct Git transport reads work; direct push has no configured credential. The
authenticated GitHub connector can publish exact Git trees and detailed commits
using expected-head updates. A local commit is not remotely durable until the
remote tree/ref has been checked. Never replace a published RC tag or asset.

## Next action

Land independently tested defect families and bootstrap proofs, then integrate
the common target/request/event contracts. All RC3 software, package, image and
publication gates are pending at this checkpoint. Physical/operator G5 remains
separate from the software prerelease.

## Typed usage/layout integration

The new pure `disktest_core/usage.py` owns immutable usage and layout snapshots.
Discovery retains each original restrictive admission reason while recording
typed active/unknown witnesses for swap, namespace, Btrfs, ZFS and shared topology.
The card and plan use those same snapshots. Partitions/signatures describe
recognized structure, never readable contents or an empty/erased disk. Actual
root/boot roles come only from observed mounts; names and EFI signatures confer
no role. Independent target/effect admission remains unchanged.

Preparation validation on CPython 3.12.16: 12 new usage/layout methods, 17 existing
probe methods and 40 existing admission methods passed, zero failures/errors/skips.
These are synthetic observations and logic checks, not physical qualification.
Next: typed command requests and bounded inspect/plan/helper behavior, followed
by integrated logging/bootstrap and the exact-source full matrix.

## Typed request integration

`disktest_core/requests.py` now owns a closed wizard/inspect/plan/run/doctor/catalog
vocabulary and normalizes retained flag spellings into the same request. Run
never inserts approval; inspect rejects workload/effect selectors and finishes
after bounded discovery and target/log checks; plan returns before execution.
Helper/device and contradictory workflow scopes reject before discovery.

Ten independent request methods and ten existing startup methods passed on
CPython 3.12.16 without failures/errors/skips. The initial inspect-output assertion
was corrected to check the real rendered result and explicit no-workload statement;
its mocked forbidden-dispatch witness remains. Core scalar/immutable-settings,
linear parser/wrapper and checksum/batch-read commits are integrated. Full source
qualification remains pending the logging and packaging changes.
