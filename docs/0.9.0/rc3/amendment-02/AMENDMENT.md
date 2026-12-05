# RC3 amendment 02: a coherent Linux application, from startup to evidence

**Date:** 5 December 2026 AEDT. **Status:** investigated design for implementation
in a fresh chat. No runtime, installer, native package or new support lane is
implemented here. Starting dev is `0cefc93d0e34281c8881c023d78790d67ad118c3`;
runtime remains published RC2. [Handoff and exact identities](HANDOFF.md)

This amendment is the active product/design contract where it differs from the
[first review](../README.md) or [first follow-up](../followup/README.md). Their
source findings, measurements and unaffected correctness requirements remain.
The latest owner instruction supplies the changed requirements; implementation
choices below are recommendations with explicit acceptance gates.

## 1. What changes, and why this is a substantial RC3

RC3 should concentrate on **one reliable Linux application**, with coherent
startup, source/portable/installed entrypoints, default-on logging, truthful target
state, reusable definitions and explicit ownership. The breaking work is justified
by concrete drift and hidden coupling, not by wanting a different file layout.

| ID | Active decision | Reason / boundary |
| --- | --- | --- |
| A01 | Linux only in 0.9 and 1.0; defer Windows/macOS/BSD/other Unix implementation to the 2.0 investigation backlog | Owner's revised scope; no RC3 Windows proof, stubs or speculative native dependencies |
| A02 | One log choice: none, concise, normal, verbose, debug | Removes enable/detail duplication and includes useful summary logs |
| A03 | Operational logging defaults to debug in 0.9 and verbose in 1.0 | Owner requirement; explicit none/level choices override defaults |
| A04 | Display and logs are independent; concise/normal logs are filtered summaries, verbose/debug are complete within declared scope | No hidden full log, no false full-evidence claim, no duplicate native bodies |
| A05 | Positively identify and protect an early invocation journal's backing before bulk inventory; use fresh target epochs | Captures recoverable selection failures without unlimited bootstrap memory; target/log separation remains restrictive |
| A06 | Retain the existing empty initial/new-target default; one typed usage/layout assessment drives every presentation | Current source already avoids guessing `/dev/sda`; improve truthful explanation and reuse |
| A07 | Existing partitions/signatures are information and informed-effect warnings; active system/use or missing dependent evidence remains a technical hold | A second yes cannot establish eligibility; preserve current member/encryption policies |
| A08 | One common bootstrap/core for source folder, portable `.pyz` and installed `disktest` | Behavior, inventory, identity, logging, privilege and custody must not depend on packaging route |
| A09 | Extend the existing installer; retain generic user default, recommend administrator-owned system installation for privileged workshop work | No second installer; user installation must not be advertised as automatically sudo-eligible |
| A10 | Keep Python 3.8 as the application floor unless a demonstrated material cost justifies a change | RC2 already supports it; Linux-only scope removes the earlier Windows-driven floor decision |
| A11 | Qualify named Debian/Ubuntu, Arch, Fedora, RHEL-family and rescue/minimal profiles using one Linux backend and actual capabilities | Distro names and installed command names do not prove operational support |
| A12 | Ship understandable GitHub artifacts; source and `.pyz` are primary portable routes, standard package outputs are tested, native `.deb`/`.rpm` are conditional additions | No package repository or PyPI publication required through 1.0; every shipped format earns lifecycle tests |
| A13 | Support simple wrappers/configuration/edited-source workflows with examples, provenance and tests | Easy customization without arbitrary executable policy, hidden authority or a general plugin framework |
| A14 | Preserve independent evidence/custody/approval validators, measured processing repairs, exact-source release gates and frequent recovery commits | “Large RC3” means completed contracts and evidence, not an uncontrolled rewrite |

The new [PLAN.md](PLAN.md) gives these decisions implementation owners and test
gates. Nothing in this report authorizes testing an unspecified physical disk.

## 2. What source inspection changes about the starting picture

Several requested behaviors already exist. Replacing them would waste their
tested protection and make the refactor harder to assess.

| Inspected fact | Concrete work justified by it |
| --- | --- |
| `Config.device` and `--device` default empty; empty selection rejects; row selections are rediscovered | Preserve no default disk across new entrypoints, retries and restored settings; do not report an existing `/dev/sda` default bug |
| Change drive clears target expectations, approvals and exception state | Keep this reset while separating invocation logging from target lifetime |
| The installer already provides `bin/disktest`, user/system/portable/custom scopes, preview/apply, ownership checks and recovery/rollback | Improve packaging payloads, route parity and guidance rather than building another installer |
| The selected-drive “In use” line uses mounts/holders, while swap/namespace/unknown-use restrictions can be held elsewhere | Replace the partial display calculation with a shared typed assessment; no bypass was demonstrated by this audit |
| A selection-error retry is currently offered only when logging is inactive | Default-on early logging needs a lifecycle repair, not merely a changed default |
| The log guard rejects Btrfs/overlay and other unresolved backing | Broader Linux/rescue support requires positive topology work and actionable destination handling |
| Installed execution uses isolated interpreter flags and elevated path trust; direct runtime currently suggests `sudo python3 <source>` | Common startup and help must stop sending novices around the stronger installed trust boundary |

Pinned code references and existing regression assets are collected in
[TARGET-SELECTION.md](audits/TARGET-SELECTION.md), [LOGGING.md](audits/LOGGING.md)
and [LINUX-PACKAGING.md](audits/LINUX-PACKAGING.md). These are source-visible design
and integration findings, not claims of a newly reproduced wrong-target exploit.
The original 22 findings remain open implementation work where not superseded.

## 3. Logging: one choice, clear coverage and no hidden artifact policy

### 3.1 Selection and defaults

The initial yes/no question becomes one choice, shown after its brief explanation
and any relevant destination warning. This illustrative design is not a runtime
capture:

```text
none — no activity log
concise — short procedural summary
normal — operational explanation and relevant results
verbose — complete human-readable activity
debug — complete structured activity

Log level [debug]:
```

The effective default is debug under 0.9 policy, verbose under 1.0 policy, or the
operator's explicit saved selection. There is no second “enable logging?” prompt.
Enter selects the stated logging preference; it does not approve disk effects.

| Log selection | Representation and coverage | Meaning of successful delivery |
| --- | --- | --- |
| none | No automatic activity log or recovery companion | No persistent capture requested; independent explicit report export remains separate |
| concise | Plain text, material decisions, target/effects, required warnings, stages/recovery and Result/Why/Next | All selected summary events delivered; intentionally not the complete native trace |
| normal | Plain text, concise facts plus operational rationale, relevant results and bounded excerpts | Complete delivery of the selected explanatory projection, not complete raw history |
| verbose | Human-readable complete application activity and captured native output | Full declared event coverage, subject to truthful delivery/crash limits |
| debug | JSONL with the same complete events, stable identities and reversible byte chunks | Full declared event coverage and reconstructable observed streams |

File projections contain no cursor movement or repaint duplication. Concise/normal
do not cause a secret full log, raw spool, compressed copy or bundle. Required
parser/evidence working state remains bounded. “Filtered by choice” and “lost
because delivery failed” are different states. Record level, projection/schema
revision, coverage kind/start, written/synchronized position, delivery status and
storage persistence separately.

### 3.2 Scope, precedence and migration

Default-on applies to operational wizard, inspect, plan and run sessions. Those
commands may write their declared log while making no test writes to the target;
documentation must describe that side effect accurately. Pure help/version,
catalog listing and schema validation create no application log/state by default.
Recommend the same file-free default for device-free doctor and synthetic
simulation unless explicitly logged, with this command-scope exception visible
in help. Tests/captures specify log intent and disposable locations explicitly.

Use one canonical `--log-level none|concise|normal|verbose|debug`; `--log PATH`
sets an explicit destination. Keep current `--no-log` as a direct input spelling
of none, without a second boolean-driven execution path. Resolution is:

1. An explicit CLI level wins over saved preferences and release defaults.
2. Otherwise an explicit saved level wins, including none.
3. Otherwise use the release default.
4. `--log PATH` explicitly requests recording: without a CLI level, use a saved
   non-none level, or the release default if no such level exists.
5. Explicit none plus an explicit path in the same invocation is a conflict;
   reject it before effects rather than guessing intent.

An old missing log path does not prove the user selected none. RC2 stored detail
separately from enablement. Introduce a settings-semantics revision and explain
the new default on migration; require an explicit selection where old meaning
cannot be mapped honestly. Explicit new-schema none/debug survives 1.0's default
change. Old text debug files never receive appended JSONL. Do not autosave every
interactive choice; preference saving remains deliberate.

### 3.3 Early capture and target selection share one lifecycle

Preferred design: establish the log choice, owner, private destination and
**positively identified backing set** before bulk inventory. Mark that backing
protected for this invocation, create the journal through the guarded writer,
then drain a small bounded bootstrap prelude. The first device overview is LSBLK;
the initial logging/setup decision may precede it so its output can be retained.

Before admitting any target session that relies on this journal, freshly prove
the target and protected log backing disjoint. An unknown relationship or overlap
blocks that admission. This applies to selected managed evidence destinations,
not only destructive commands. Limited bootstrap observations may explain the
conflict; they do not authorize a qualification procedure. Changing the destination
cannot undo earlier setup writes or justify saying no earlier writes occurred.

Keep one invocation journal through invalid paths and harmless reselection.
Each actual target has a fresh epoch, plan, approvals and final target result;
events never inherit an old drive's attribution or authority. A bad path must
not become fatal merely because `log.active` is true. No target transition is
allowed while prior activity/custody remains unresolved.

Before a safe journal exists, failures have only bounded bootstrap/stderr
delivery. Do not promise saved completeness for interpreter or pre-sink failures.
If setup cannot prove a destination or its prelude fills, stop setup and offer
another location, explicit none or cancellation. Do not start bulk discovery,
silently truncate, spool to hidden `/tmp`, or silently disable logging.

Changing destination/encoding or disabling a selected log occurs only at a settled
boundary with explicit finalization and coverage transition. Prefer a fresh setup
when a target conflicts with the current journal. Retain and disclose earlier
files; never imply that later full capture reconstructs earlier omitted history.
This architecture is a proof obligation: the implementation may not broaden the
existing backing guard merely to make the new default convenient.

### 3.4 Predictable placement and bounded resources

For ordinary users, recommend validated `$XDG_STATE_HOME/disktest/logs`, falling
back to the verified account home's `.local/state/disktest/logs`. XDG explicitly
places logs/history in state storage and requires absolute environment paths.
[XDG specification][xdg] For a verified sudo operator, recommend that account's
private `.local/state/disktest/logs`, deriving the home from the account database
rather than inherited HOME/XDG. Validate the invoking identity against the account
and the operator-owned parent, then reuse the existing guarded new-file ownership
mechanism. If that expected owner cannot be established, refuse instead of
silently leaving a root-owned file in an operator destination.

First-run directory creation is a separate proof gate: create missing application
directories under verified operator authority, never chown existing directories,
or stop with exact setup/alternate-path guidance until that route is qualified.
For direct root with no claimed invoking operator, recommend private root-owned
`/var/log/disktest` logs and explicit root-only access/copy guidance. Distinguish
absent operator identity from malformed or conflicting claimed identity: the
latter stops setup with guidance rather than silently becoming direct-root mode.
Do not imply
ordinary operator readability for that route. Verify traversal and actual file
access from the intended account; a correctly owned file under an inaccessible
parent is insufficient. A validated explicit path remains available. Every
default still needs positive backing proof; its pathname establishes no safety
or persistence property.

Show absolute log path, level and persistence at startup and completion. Use
session-based filenames rather than relying on a discovered serial. Expose the
existing bounded settings-recovery companion if retained; it never grants prior
approval or coverage. None disables automatic companions. Install/upgrade/remove
must preserve logs and must not create session logs merely by running setup.

Verbose/debug have no intentional total history cap. Queues, record chunks,
parser/UI state and tests' temporary storage remain bounded. Monitor both
filesystem and memory pressure: a tmpfs-backed log can exhaust RAM while Python's
heap remains bounded. No silent deletion, rotation-away or downgrade to none.
Required-sink failure stops new admission while supervision and eligible cleanup
continue; it does not turn a sound drive assessment into an invented device fault.

SystemRescue documents memory-backed writable changes without persistent backing.
That makes volatile/persistent/unknown destination status and copy-before-reboot
guidance necessary. Actual backing must be checked; fsync does not make a volatile
overlay survive reboot. [SystemRescue backing store][rescue]

## 4. Target selection: distinguish layout, active use and missing knowledge

Keep a blank initial selection and a blank Change drive state. No `/dev/sda`,
first-row or “only attached drive” default. An explicitly requested retry may
offer a labelled retry action, but old settings/history must not silently select
a disk on Enter. A device name does not establish its system role.

Create one typed `UsageAssessment` and a separate `LayoutSummary` from existing
observations. Use them in the card, plan, warnings, CLI and logs. Do not run another
probe just to decorate a screen. Preserve independent geometry/identity checks
and freshness at admission/resume rather than converting all validators into one
shared unverified answer.

| Observation | Explanation | Permitted direction |
| --- | --- | --- |
| Ordinary unmounted partitions/signatures | Existing layout detected; list table/partition/signature facts, not inferred files | Supported inspection; ordinary policy and fresh approval for permitted effects |
| No recognized layout | No signature recognized; content/erasure not established | Normal identity/use/policy gates; never label it empty or disposable |
| Mounted target/child, active swap or live storage member | Name actual use and dependency | Supported bounded observations only; affected active workloads/mutations blocked |
| Running-system or live/rescue backing | Show the root/boot/swap/loop/overlay/program dependency actually established | Block conflicting work; choose another target/environment |
| Incomplete namespace/topology/consumer evidence | Identify the missing check; do not falsely report confirmed active use | Withhold dependent operations until evidence is established |
| Inactive member or encryption metadata | Retained structure has its existing preservation rules | Preserve current narrowly scoped member exceptions and encryption mutation restrictions |
| Changed identity/attachment or unresolved worker | Old selection/approval is stale | Fresh discovery/approval only after actual custody is settled |
| Log/program backing overlaps target | Name the conflicting resource | Independent destination/environment or another target; no confirmation override |

Partitions are not automatically active use. “Online”, a writable flag or an
old EFI partition is not proof that the running system uses the disk. Conversely,
one empty mountpoint column is not proof of independence. Linux mountinfo is
namespace-scoped; storage can have multiple paths and consumers. The source audit
records the existing swap, namespace, Btrfs and ZFS controls that must survive.
[Target investigation](audits/TARGET-SELECTION.md)

Use **“Partition table and filesystem signatures detected; contents have not
been inspected.”** The wipefs manual distinguishes signatures from filesystem
contents; absent signatures also cannot prove the disk has no data. [wipefs][wipefs]

Keep two distinct decisions where needed: physical identity match, then approval
of the evaluated effects. Avoid repeating the same yes/no question with stronger
adjectives. For a permitted destructive plan, evaluate one exact target-bound
confirmation at final review, using operator trials to determine whether a short
identity token improves reliability. Enter never grants destructive effects.

For a blocked disk, show only available actions such as Inspect, Choose another,
Refresh and Quit, with a safe navigation default. Full-read stress and firmware
self-test start remain active operations; calling a workload read-only does not
make it passive inspection. Do not auto-unmount, disable swap, stop arrays or kill
consumers in order to get past a warning. Changed risk facts require a new decision.

## 5. Source, portable and installed use without divergent engines

The source tree should run from an extracted folder with a thin `disktest.py`,
without requiring a build. The single-file portable artifact is `disktest.pyz`;
it still needs a supported Python and native prerequisites. Installed use exposes
`disktest` directly. All routes construct the same request, bootstrap, inventory,
log/session state, plan and custody. An alias is optional convenience only.

A thin source launcher depends on the rest of its source folder: say “extract the
whole source bundle,” not “copy this one Python file.” Resolve resources relative
to the selected package, independent of current working directory; do not import
an unrelated installed copy. Standard zipapp is available before Python 3.8 and
provides this archive mechanism without a source-flattening compiler.
[Python zipapp][zipapp]

### Installation scope and privileged startup

Keep the generic installer's explicit user default. Recommend system installation
for the shared privileged workshop tower. Show scope, destination, interpreter,
command identity and a usable next invocation before apply. Root execution without
an explicit installation scope should request a choice or refuse an ambiguous
noninteractive install; it must not silently install for the wrong account.

Preserve current root-owned path/ancestor checks and isolated interpreter startup.
User-writable source, user venvs and per-user installations cannot automatically
become trusted system tools through sudo. Remove the existing blanket “sudo this
source script” recovery suggestion in favour of a qualified system entrypoint or
an explicitly reviewed isolated portable route.

An application-level check or re-exec cannot undo Python startup hooks that have
already executed. Python imports `site` during initialization unless suppressed;
startup hooks require a pre-import isolation design. [Python site][python-site]
The ordinary unprivileged source/pyz invocation is useful. Elevated direct use
requires the documented trusted interpreter invocation and verified administrator-
owned archive/source and ancestors, or a reviewed outer launcher. A naive wheel
console script is not automatically equivalent to the existing `-I -S` wrapper;
its privileged support is a proof gate, including package discovery when site
initialization is disabled. No safety boundary is relaxed to make an entrypoint
look simpler.

Reuse installer ownership, locks, preview/apply, recover/rollback and explicit
uninstall. Preserve externally owned files, aliases and the independent Adaptive
LSBLK product. Explain PATH conflicts rather than editing profiles by default.
Do not call a multi-file installation atomic merely because individual replacements
are atomic. Installed state needs a tested interrupted-operation recovery story.

Respect distro-managed Python. The externally-managed-environment specification
directs Python installers toward isolated environments instead of modifying the
host interpreter. Do not prescribe sudo pip or break-system-packages as the novice
route. [Packaging specification][externally-managed] Current pipx requires a newer
interpreter than the proposed 3.8 application floor, so source/pyz/managed-install
use must not depend on current pipx. [pipx requirements][pipx]

### Artifact priorities

| Artifact | RC3 disposition |
| --- | --- |
| Complete source ZIP | Required existing route, updated to run directly, contain necessary resources and support reproducible builds |
| `.tar.gz` source archive / sdist | Useful standard source/build artifact from the same declared input inventory; clearly distinguish complete review source from minimal build sdist |
| `.pyz` | Required portable design target, with reproducibility, runtime/worker and privilege proof before publication |
| Wheel | Recommended standard local installation artifact; shared core, exact metadata/resources and qualified entrypoint |
| Existing managed installer | Required payload migration and lifecycle proof; user/system/portable/custom use remains explicit |
| `.deb` / `.rpm` | Conditional RC3 additions after install/upgrade/remove, version ordering, dependencies, permissions and package-owner conflicts pass |
| apt/dnf repository, PyPI upload, bundled interpreter | Not required through 1.0; separate future decisions |

One source/version authority produces artifacts. Test prerelease ordering in each
format, exact source/package provenance and same behavior, rather than embedding
independently maintained version strings. One package manager owns an installed
prefix; the custom installer must not overwrite dpkg/rpm/pip-owned files.

## 6. Python 3.8 and Linux qualification

Retain Python 3.8 compatibility provisionally because it already works in the
published baseline and the new modular design does not inherently require newer
syntax. Avoid an old/new core split or new compatibility dependencies. A proposed
floor increase must name the required API, safe alternative, actual maintenance
burden and validation consequence before acceptance.

Application compatibility and interpreter maintenance are different. Upstream
3.8 ended support in October 2024; recommend maintained distro/vendor Python to
operators and verify its lifecycle separately. Do not encourage installation of
an unmaintained interpreter just because it is the minimum. [Python lifecycle][python-versions]

Use one Linux backend, code-owned alternative operation implementations and
reviewed distro package hints. Select actual command features, output schemas,
kernel/ABI/custody facilities and transport capabilities, not workflows selected
only by distro name. Exact versions and image hashes belong in qualification.

| Environment | Required emphasis |
| --- | --- |
| Actual Debian/HBA tower | Reference operation, protocol, sector, driver/firmware and physical/operator evidence |
| Named Debian/Ubuntu releases | Runtime/tool variants, user/system setup, Python packaging policy, ext4 and other declared log destinations |
| Arch snapshot | Recorded rolling snapshot, tool flags/output, kernel and package recipe |
| Fedora | Btrfs where used, SELinux-enabled paths, runtime/native tools and any RPM candidate; no disable-SELinux workaround |
| Named RHEL-family releases | Vendor runtime/tool availability, derivative-specific execution evidence and restricted/minimal environments |
| Named SystemRescue image | Offline portable entry, root/bootstrap, volatile/persistent overlay, boot/log backing and missing native tools |
| Selected BusyBox/musl/minimal images | Python/module availability, GNU option differences, absent udev/journal and native custody; explicit unavailable capabilities |

This is not a promise to support every historical release or architecture. Publish
an operation/environment matrix with qualified, available-but-unqualified,
unavailable and unverified distinguished. A container can prove fixtures/package
behavior; it cannot qualify the host HBA or prove all storage consumers visible.

## 7. Additional RC3 work worth doing, and work to defer

Add a useful `doctor` report for the invoked program/interpreter, install route,
trusted tools/features, kernel supervision, logging destination and unmet operation
requirements. It must explain the cause and remedy without silently installing
packages, disabling security policy or changing the selected procedure.

Document and test a small wrapper that forwards literal arguments and exit/signal
behavior; explicit configuration/preference examples; and a contributor walkthrough
for adding a setting/operation through the existing definitions. Edited source
must expose its identity and invalidate official-source receipts. Replay/report
inspection never executes recorded commands or restores approval.

Retain the first review's scalar/settings, exception/finalizer, event coverage,
incremental parser/wrapper and checksum fixes. Make discovery, setting validation,
usage assessment, operation choice and rendering each have one owner. Preserve
independent validators. Normal/concise UI and complete logs use the same events
without becoming a second assessment or permission engine.

Defer non-Linux implementation, generic plugins/workflow languages, mandatory
full-screen UI, concurrent disk scheduling, autonomous unmount/repair, automatic
package installation, arbitrary shell-policy actions and package repositories.
These do not solve the observed RC3 problems and would enlarge its failure surface.

The professional contract is **every documented route works within tested
prerequisites or gives a precise, actionable refusal**. Universal success on an
arbitrary old/minimal image or hardware topology is not defensible. Missing proof
must never become success just to make the UI appear seamless.

## 8. Supersession and implementation entry

| Earlier proposal | Active disposition |
| --- | --- |
| Follow-up FD03 and two complete log-format choices | A02–A05: default-on five-way selection, independent display, honest summary/full semantics |
| Follow-up FD07 and F08–F11 Windows/native-port programme | A01/A11: Linux qualification now; native non-Linux implementation deferred to 2.0 |
| Follow-up FD09 provisional Python 3.11 floor / early Win7 gate | A10: retain tested 3.8 application compatibility unless a concrete change justifies otherwise; Win7 no longer drives RC3 |
| Follow-up FD10 ordinary package / `.pyz` | Retain and make source-folder and installed-command parity/trust/lifecycle explicit through A08/A09/A12 |
| Follow-up opt-in bootstrap and per-target log assumptions | A03/A05: early guarded invocation journal, target epochs, explicit selection-retry and destination transitions |
| Old `--log-format` proposal | Canonical `--log-level` plus destination; existing no-log spelling can normalize to none |
| F00/F01 as the immediate entry | New plan A-WP-00/A-WP-01 integrates this amendment and retained reproduced defects |
| Original measurements, 22 findings and correctness invariants | Preserve as evidence and mapped obligations; no old receipt becomes an RC3 pass |

Read [PLAN.md](PLAN.md) for the current sequence and [HANDOFF.md](HANDOFF.md) for
the next chat. No implementation, distribution or release qualification is closed
by this documentation amendment.

[xdg]: https://specifications.freedesktop.org/basedir/latest/
[rescue]: https://www.system-rescue.org/manual/Creating_a_backing_store/
[wipefs]: https://man7.org/linux/man-pages/man8/wipefs.8.html
[zipapp]: https://docs.python.org/3.11/library/zipapp.html
[python-site]: https://docs.python.org/3/library/site.html
[externally-managed]: https://packaging.python.org/en/latest/specifications/externally-managed-environments/
[pipx]: https://pipx.pypa.io/stable/how-to/install-pipx.html
[python-versions]: https://devguide.python.org/versions/
