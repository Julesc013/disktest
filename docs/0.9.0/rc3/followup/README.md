# RC3 follow-up: breaking changes, output contracts and platform support

**Historical record — [amendment 02](../amendment-02/README.md) is active.**
Resume from its [handoff](../amendment-02/HANDOFF.md) and
[plan](../amendment-02/PLAN.md), beginning **A-WP-00/A-WP-01**.
The current contract is default-on logging with **none, concise, normal, verbose,
debug** choices: debug in 0.9, verbose in 1.0, independent of display.
**0.9 and 1.0 are Linux-only; non-Linux work is deferred to 2.0.** Retain
**Python 3.8** unless a necessary change has a specific, justified compatibility
cost. Earlier conflicting recommendations below, including opt-in logs,
mandatory Windows work and F00/F01 entry, are historical. Source findings,
measurements and immutable identities retain their original scope.

Started 5 December 2026 AEDT. **Status: report/design/plan and independent
documentation/source validation complete; no runtime implementation or new
platform qualification.** This package extends
the [first RC3 review](../README.md) at the owner's request.

## Latest user direction

This section records the direction for the first follow-up. Amendment 02 now
supersedes its logging enablement, platform scope and runtime-baseline proposals.

The owner authorizes necessary breaking changes to internals, CLI/interface,
configuration, compatibility and deployment for the next candidate. The required
work in this turn is another investigated report and plan, committed to dev,
with a reliable fresh-chat handoff.

The requested output direction is independent display and full logging:
`normal`, human-complete `verbose`, machine-readable complete `debug`, and an
investigation of a useful `concise` display. No `minimal` mode is requested.
Logging remains optional; when enabled its default format stays debug in 0.9 and
changes to verbose in 1.0. Complete logs should not have an artificial total-size
cap; bounded memory and explicit failure/completeness semantics remain necessary.

The workshop's primary host is Debian with HBAs. Other Linux distributions are
targets for qualification. Windows support must include Windows 10; Windows 7
is desirable and requires a separate feasibility decision. Intel macOS and BSD
are additional investigated targets. An alternative command is not proof that
target identity, ownership, process custody or persistence works on another OS.

## Source and prior evidence

- Starting dev head: `8f3b4aac26467ad4c93ffeb42ece45032591c8e9`, clean and equal
  to the remote at inspection.
- Published runtime source: `78ca6ece36e40464babc7e9bd76958fb7a380866`.
- Runtime version: `0.9.0-rc.2`; SHA-256
  `13d0681c807627d29d5c6b451ff1ba04b4b43f02c069164e7301db27922b4feb`.
- The first review's measurements, defect reproductions and 22 findings remain
  evidence about those bytes. Revised product decisions must not rewrite them
  into new implementation or platform-test results.

## Read the completed design

1. [REPORT.md](REPORT.md): recommendations, output boundaries, source architecture,
   platform feasibility, scope and trade-offs.
2. [DECISIONS.md](DECISIONS.md): explicit requirements/recommendations/open gates,
   superseded first-review decisions, typed ownership and CLI/schema migrations.
3. [PLAN.md](PLAN.md): F00–F13, FG01–FG14, every original package mapped, meaningful
   test/qualification and commit boundaries.
4. [HANDOFF.md](HANDOFF.md): historical source checkpoint with a redirect to the
   [current fresh-chat handoff](../amendment-02/HANDOFF.md).
5. [VALIDATION.json](VALIDATION.json): documentation/source checks, scope limits
   and hashes of the committed historical snapshot. It does not validate later
   navigation/supersession edits and is intentionally unchanged.

## Specialist evidence and design

- Output/CLI: `audits/OUTPUT-AND-CLI.md`.
- Windows: `audits/WINDOWS-FEASIBILITY.md`.
- Linux/macOS/BSD: `audits/UNIX-PLATFORM-FEASIBILITY.md`.
- Root: consolidated recommendation, decision deltas, cross-platform contracts,
  updated implementation and acceptance plan, source links and fresh-chat handoff.

Reviewers write only assigned documents in the existing checkout; no extra
repository copies, physical I/O or runtime edits. External technical claims use
primary documentation with access date and distinguish documented capability,
inference and unperformed qualification. Preserve complete logs' new requested
semantics while explaining finite RAM/storage, failures and OS-level limits
honestly. Preserve the existing evidence/approval/custody invariants.

The [decision delta](DECISIONS.md#2-exact-changes-to-the-first-review) identifies
which earlier proposals are superseded; the [active plan](PLAN.md) maps their
remaining obligations. Begin development with F00/F01 after inspecting the actual
Git state. Existing RC2 assets and original measured receipts remain unchanged.
