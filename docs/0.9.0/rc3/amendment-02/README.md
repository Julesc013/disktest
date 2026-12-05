# RC3 amendment 02: Linux delivery, default logging and target selection

**Started:** 5 December 2026 AEDT. **Status:** investigated design and implementation
plan; no runtime implementation. This is the active amendment requested after the
[first follow-up](../followup/README.md). Its latest owner direction supersedes
conflicting earlier recommendations; original source measurements remain evidence.

## Owner direction

- Replace the yes/no logging question with one selection:
  `none | concise | normal | verbose | debug`.
- Logging is enabled by default: debug in 0.9, verbose in 1.0. Preserve an explicit
  none/level choice. Display and log selections remain independent. Concise/normal
  logs are intentional summary projections; verbose/debug retain complete scope.
- Linux only through 0.9 and 1.0. Move Windows/macOS/BSD/other Unix implementation
  to a 2.0 investigation backlog. Expand Linux qualification across Debian/Ubuntu,
  Arch, Fedora, RHEL-family and selected rescue/minimal systems.
- Make source-folder, portable and installed use understandable and consistent.
  Installed command is `disktest`; user/system scope is explicit. GitHub downloads
  remain the delivery route; no apt/package repository is required for 1.0.
- Prefer retaining Python 3.8 compatibility where safe and reasonably maintainable;
  do not raise the minimum merely for syntax convenience.
- Review no-default target selection, initial inventory and useful partition/
  signature/mounted/system-use warnings. Confirmation cannot replace actual
  target identity, activity exclusion, fresh approval or worker custody.
- This turn is another report/design/plan amendment committed to dev for a fresh
  development chat. It does not implement or publish RC3.

## Deliverables and next action

| Document | Purpose |
| --- | --- |
| [AMENDMENT.md](AMENDMENT.md) | Integrated report, fourteen decisions, logging/selection/packaging contracts and supersession map |
| [PLAN.md](PLAN.md) | Fourteen staged work packages, sixteen acceptance gates, Linux matrix, justified breaks and all 22 original findings mapped |
| [HANDOFF.md](HANDOFF.md) | Fresh-chat entry, exact baseline, retained guarantees and concrete first development action |
| [Logging audit](audits/LOGGING.md) | Default-on choice, early journal, capture/summary truth, owner/access and migration evidence |
| [Linux packaging audit](audits/LINUX-PACKAGING.md) | Existing installer, source/pyz/installed routes, Python 3.8, privilege and distro qualification |
| [Target-selection audit](audits/TARGET-SELECTION.md) | Existing blank selection, usage/layout, active-use holds, logging retries and truthful warnings |
| [VALIDATION.json](VALIDATION.json) | Final documentation/source-integrity receipt; not runtime or platform qualification |

Start **A-WP-00/A-WP-01** in the next development chat: freeze the integrated
contracts and prove difficult logging/bootstrap boundaries while repairing
reproduced defects with independent regressions. Earlier F00/F01 requirements
for mandatory Windows support and opt-in logs are superseded. No current runtime
behavior changes merely because this plan exists.

## Baseline and work ownership

Starting dev/remote: `0cefc93d0e34281c8881c023d78790d67ad118c3`, clean. Runtime is
published RC2 `78ca6ece36e40464babc7e9bd76958fb7a380866`, version `0.9.0-rc.2`,
SHA-256 `13d0681c807627d29d5c6b451ff1ba04b4b43f02c069164e7301db27922b4feb`.

Research owners use this checkout and assigned documentation files only:

- Logging contracts and migration: `audits/LOGGING.md`.
- Linux packaging/runtime/distribution support: `audits/LINUX-PACKAGING.md`.
- Target selection and operation-specific warnings/admission: `audits/TARGET-SELECTION.md`.
- Root: consolidated amendment, active plan, supersession map, validation and handoff.

Inspect actual code before proposing replacement systems. Early inspection finds
an existing installed-command installer and a blank default target; neither
should be misreported as wholly absent. Preserve independent Adaptive LSBLK and
all existing target/evidence/custody/installation trust guarantees.

Original source findings/measurements and historical validation receipts remain
unchanged. Earlier navigation documents now point here; their old receipts bind
their historical committed snapshots, not these later navigation edits.
