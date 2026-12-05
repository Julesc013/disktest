# RC3 amendment 02: target selection, existing data and active-use protection

**Reviewed:** 5 December 2026 AEDT. **Scope:** source and primary-document
investigation; proposed Linux UX/design/tests. No runtime change, disk operation
or physical qualification was performed. The starting dev is
`0cefc93d0e34281c8881c023d78790d67ad118c3`. Runtime references pin published RC2
`78ca6ece36e40464babc7e9bd76958fb7a380866`, SHA-256
`13d0681c807627d29d5c6b451ff1ba04b4b43f02c069164e7301db27922b4feb`.

## 1. Recommendation and correction of the starting premise

**Keep no default physical target. Show actual identity, existing layout and
current use separately. Warn about retained layout; block unsafe operations on
active or unresolved storage. An extra confirmation cannot make an active system
disk eligible for destructive testing.**

RC2 already defaults `Config.device` and `--device` to an empty string. Its
interactive selector rejects empty input, accepts an explicit path or a visible
snapshot row, and rediscovery checks the chosen row's identity. Therefore removing
an automatic `/dev/sda` choice is not a new defect repair: the correct rule already
exists and needs preservation across the new CLI, packages and startup flow.
The `sda` spelling appears as an example, not an automatic selection. [C1] [C2]
[C3]

Neither `/dev/sda` nor any other device name establishes the operating-system
role. Detect actual storage relationships. An old Windows/Linux installation
on an unmounted workshop disk is also different from storage serving the running
system. Keep those facts distinct so warnings are useful rather than habitual.

## 2. What the current implementation already protects

| Boundary | Inspected RC2 behavior | Amendment consequence |
| --- | --- | --- |
| Initial choice | Blank target; explicit path or visible row; filtering and refresh; no inferred disk | Preserve blank initial/new-target state and test every entry route. [C1] [C2] [C3] |
| Snapshot identity | Chosen model/serial/WWN/size/device number/disk sequence are compared with rediscovery | A list row is a choice aid, not permanent target authority. [C4] |
| Physical label | Interactive model/serial confirmation defaults to no; rejection returns to selection | Keep its purpose distinct from approving later effects. [C5] |
| Mounts/holders/geometry | Checks whole disk and children, actual nodes, sysfs partition membership, geometry and holders | Do not replace these with a simple MOUNTPOINT-column check. [C6] |
| Less obvious consumers | Active swap files/devices, visible mount namespaces, mounted Btrfs members and conditional ZFS pool checks | Preserve positive and unknown-use outcomes; avoid claiming these protections are absent. [C7] |
| Retained storage metadata | `wipefs --no-act --json`; inactive member/encryption restrictions are scoped separately from current use | Ordinary partitions are not automatically active-use hazards. Existing preservation rules still apply. [C8] [C9] |
| Before effects and resume | Rediscovery, current process users, a momentary exclusive-open probe, pinned descriptors and live target observations | Early warnings cannot replace current admission and continued custody. [C10] [C11] |
| Target change | Closes the prior target log safely, creates fresh state and clears device, expectations, approvals and exceptions | Preserve this reset; saved settings never select or approve an old physical target automatically. [C12] |

The source differentiates passive diagnostic inventory from `ACTIVE_OPERATIONS`.
The latter includes full-read workloads and firmware self-tests as well as writes.
An active-use hold therefore does not merely disable writes while silently allowing
a potentially disruptive full scan. Operation admission remains the authority.
[C9] [C13]

The inspected tests already include mounted targets, other mount namespaces,
Btrfs secondary members, swap-file backing, stale/missing partition topology,
signature-probe failure and target-change resets. They are useful regression
assets, not new test results from this review. [C14] [C15]

## 3. Concrete gaps and integration work

### 3.1 A partial display must not look like a complete use assessment

`print_device_card()` currently computes its “In use” line from mount/holder
lists only. Other restrictions, such as swap, a different namespace or unresolved
consumer evidence, can be recorded in reasons or admission findings. The selected
card can therefore present a narrower reassuring statement before the later
plan explains a hold. This is a source-visible presentation mismatch, not a
demonstrated bypass. [C16]

Replace that local calculation with a typed `UsageAssessment` shared by the
selected card and operation review. Display three distinct outcomes: observed
active use; no conflicting use found by the required checks; or checks incomplete.
Unknown evidence must not be labelled “disk in use”, and absence of a mountpoint
must not be labelled “safe”. Include concrete paths/roles and the affected
operations rather than an unexplained warning badge.

### 3.2 Existing layout deserves its own summary

The selected card lacks a compact ordinary partition/signature summary, although
discovery already collects children and signatures. Add partition-table type,
partition count, recognised filesystem/container/member signatures and relevant
mounts. Reuse those observations; do not run another probe merely to decorate a
screen. Give details on request and retain the complete observation in the
appropriate log. [C6] [C8] [C16]

Use precise wording: **“Partition table and filesystem signatures detected;
contents have not been inspected.”** A signature does not establish how much
useful data exists. No recognised signature does not establish a blank or securely
erased disk. The wipefs manual explicitly distinguishes signatures from filesystem
contents; its normal purpose is not a full contents verification. [U2]

### 3.3 System roles and rescue dependencies need explicit evidence

Current mounted/held-storage rules already protect common running-system cases.
The next design should explain *which* role was found: root filesystem, mounted
boot/EFI filesystem, active swap, a storage stack, a live-image backing path, or
a selected application/log dependency. This is a clearer explanation and an
explicit coverage requirement, not a claim that RC2 currently permits ordinary
root-disk writes.

For rescue environments, trace layered relationships rather than looking only
at the visible root mount. A loop device can be backed by a regular file or block
device; an overlay/live system may depend on another filesystem beneath its
visible root. Where a dependency cannot be established, label the relationship
unresolved and block affected effects. Do not automatically forbid every disk
that once booted an installation: a fully RAM-resident environment needs its
actual remaining dependencies assessed. [U3] [U4]

The current log-backing code already traverses partitions and dm/md relationships
and handles several filesystem-specific concerns. Extract reusable topology
observations carefully instead of creating another unrelated parser. Keep
independent validation where it supplies a different proof, and retain restrictive
handling of unknown virtual or hardware-hidden backing. [C17]

### 3.4 Earlier default-on logging changes selection recovery

The existing selection-error handler offers reselection only while the log is
inactive. Default-on logging established earlier would unintentionally remove
that recovery path unless the lifecycle is redesigned. The current retry also
keeps the explicitly supplied failed path as a prompt default while clearing
audited/destructive/work-order/exception state. This is not an implicit `/dev/sda`
default, but it needs intentional new UI behavior. [C18]

Separate invocation/target lifecycle from `log.active`. Preserve failed-selection
events, then permit a fresh explicit selection when no work/custody is unresolved.
Use one invocation journal with explicitly bounded target epochs, as specified
by the [logging contract](LOGGING.md). Finalise the old target's frame and summary
before opening another; never mix observations or approvals between drives.
An invalid selection remains an invocation event without manufacturing a verified
target. Do not make a recoverable typing error fatal because default logging works.

An explicitly requested retry may offer a visibly labelled “Retry this path”
action. Initial launch, Change drive and restored settings must not turn that
history into an Enter-selected target. Never carry approval across the retry.

### 3.5 Early logging has an actual write footprint

The shared bootstrap must resolve logging and establish its protected, verified
backing before bulk inventory. Record the backing relationships of created log
directories, journals and recovery companions, then check each target binding
against them. With no target yet, an ordinary pathname or state-directory
convention cannot prove independence from every later candidate. Exclude current
conflicts or offer an explicit independent destination/none choice before work.
Preserve a bounded startup prelude while setup is unresolved. [C17]

Moving the log later does not undo earlier writes. Retain their attribution and
do not describe the whole session as having made no target writes if its setup
artifacts were already written there. Inspection eligibility and log-destination
eligibility remain separate: explain a destination conflict as such rather than
claiming the drive cannot be inspected. The [logging contract](LOGGING.md) owns
the artifact lifecycle and coverage boundary.

### 3.6 Privilege guidance must preserve entrypoint trust

The current engine recommends `sudo python3 <resolved source> ...` whenever a
real invocation lacks root privileges. Its `installation_trust()` helper is
expressly advisory and is not called by that branch. By contrast, the managed
launcher requires administrator-owned runtime/interpreter paths before elevated
execution. This is an existing source/UX mismatch, not proof of a privilege
vulnerability. [C20] [C21] [C22]

RC3 should recommend the trusted system entrypoint or explain an explicitly
reviewed portable/source invocation. A generic retry command must not turn a
managed trust refusal into an implicit bypass. The trust decision precedes
elevating the selected artifact; already executing code cannot authenticate
itself. Apply this guidance consistently to source, `.pyz`, wheel and managed
entrypoints, alongside import isolation and provider restrictions in the
[packaging contract](LINUX-PACKAGING.md).

## 4. Proposed operation-specific decision matrix

This is a design contract, not a new support claim. “Inspection” means only
supported nonmutating inventory/health observations; it excludes full-read stress,
firmware-test start, unmount/offline, repair, discard and device removal.

| Observed state | Operator explanation | Inspection | Active testing / mutation |
| --- | --- | --- | --- |
| No target selected | Choose a displayed row or exact path | Host inventory only | Not admitted |
| Present/online; no known layout | Availability is not eligibility; content is not proved empty | Where observation requirements pass | Normal identity/ownership/plan gates still required |
| Ordinary partitions/signatures; unmounted and unused | Existing layout detected; show exact intended changes | Available where qualified | Permit only under existing policy and fresh informed approval; partitions alone are not a hard in-use block |
| Inactive array/LVM/filesystem-member metadata | Could belong to retained/offline storage | Available where qualified | Existing narrowly scoped preservation/exception contract applies; never a generic force override |
| Encryption-container metadata | Existing encrypted layout is protected | Only permitted observations/reads | Preserve current hard mutation restriction; this amendment does not authorize its removal |
| Mounted target or child, even read-only | Name mountpoints and roles; active filesystem use | Bounded supported observations only | Block affected active tests/mutations; no second yes bypass |
| Running-system backing, active swap or live storage stack | Identify the actual dependency | Bounded supported observations only | Block; change target or use a suitable independent environment |
| Consumer/topology check incomplete | State the missing evidence; do not falsely assert active use | Only observations whose own requirements are established | Block dependent work until resolved |
| Target identity/attachment changed | Displayed choice no longer names the same verified object | Fresh discovery only | Invalidate plan/approval; retain existing custody until settled |
| Selected log/program dependency overlaps target | Explain the conflicting path/backing relationship | Subject to separate destination/operation rules | Do not admit conflicting effects; select an independent destination/environment |

Do not auto-unmount, disable swap, stop arrays, close encryption mappings or kill
consumers to make a novice workflow proceed. Each is a separate potentially
disruptive operation. In RC3, give an actionable external-resolution explanation
and require a fresh check. A command named “force” must not override technical
holds or missing evidence.

## 5. A clear interaction, without repetitive confirmation theatre

Start with the shared bootstrap and log selection/destination setup, then show
the advisory LSBLK view as the first device overview, followed by typed inventory,
explicit selection and a compact selected-target card. LSBLK need not be the
first literal output ahead of logging setup. Keep the external human display
separate from machine inventory used for validation. util-linux documents that
default columns may change and that mount relationships are not necessarily one-to-one; request
explicit machine columns and preserve the topology checks. [U1]

The installed launcher already has an advisory-inventory path; direct source
execution reaches the engine's compact selector instead. Align installed, source
and `.pyz` startup through one reviewed presentation contract. Retain Adaptive
LSBLK byte-for-byte and do not parse its human output into authority. The current
launcher refuses to adopt a user shell provider under elevation; preserve that
trust boundary when making startup consistent. [C19]

Use separate questions only for separate decisions:

1. **Identity:** does this model/serial match the physical drive selected?
2. **Effects:** after the evaluated plan, does the operator approve these specific
   changes and the loss of the identified existing layout?

Do not ask the same yes/no question twice with stronger adjectives. For a blocked
system/in-use disk, show **Inspect / Choose another / Refresh / Quit**, with a safe
navigation default and only actions actually available. A “very sure” choice
would communicate a false ability to override the condition.

For a permitted destructive plan, retain one deliberate target-bound final
approval. Evaluate a short exact-target token at that boundary if it meaningfully
reduces wrong-target errors; do not add a third unexplained prompt or ask the user
to retype a path as if the original input failed. Freeze this choice after actual
operator/PTY trials. Noninteractive use needs the same current target binding,
declared effects and approval semantics; `--yes` alone is not that proof.

Warnings/details precede the complete available choices; the final prompt stays
short with its default in brackets. Quiet display modes retain these facts.
Each semantic warning/decision is logged once; menu repaint does not duplicate it.
Changed identity, plan or risk facts invalidate the relevant approval and produce
a new clearly explained decision, rather than silently continuing.

## 6. Test and qualification plan

| Gate | Required positive and adversarial cases |
| --- | --- |
| Target defaults | Empty startup; Enter; no devices; one device; row zero/out-of-range; filter/refresh; explicit path; source/installed/pyz parity; no selection from an example, old preference or previous target |
| Retry lifecycle | Invalid/missing path followed by correction with default logging active; explicit retry versus Change drive; failed journal close; no new target with unresolved worker custody |
| Setup writes and target epochs | Protected log established before bulk inventory; candidate overlaps current or earlier log/companion backing; moved log retains truthful write history; distinct target frames/summaries; inspection remains distinct from destination admission |
| Privileged entry guidance | Non-root source, `.pyz`, wheel and managed entries; user-install elevation refusal; trusted system route; no automatic suggestion that bypasses the trust boundary; arbitrary user shell providers never inherited under elevation |
| Snapshot binding | Hotplug/reorder between list and discovery; reused path/device number; changed disk sequence, serial/model/WWN/capacity; same-model drives; stable aliases and conflicting identifiers |
| Layout semantics | Empty signature list, ordinary GPT/MBR partitions, stale filesystem signatures, unreadable probe, malformed/truncated output, inactive members, encrypted layout; no claim of blankness or existing user files without evidence |
| Use classification | Whole-disk/child mounts; read-only mounts; bind mounts; separate namespace; unrelated mount churn; active swap partition/file; dm-crypt/LVM/md; multi-device Btrfs/ZFS; persistent inaccessible evidence |
| System/rescue backing | Root and separate boot/EFI roles; live ISO/loop/overlay dependencies; verified RAM-resident case; program, cwd and selected log on candidate target; restricted container/proc visibility; unresolved backing fails clearly |
| Race and custody | Mount/holder/process user appears after review; disappeared foreign PID benign; persistent foreign FD restrictive; target removal/replacement; pause/resume revalidation; ambiguous native activity cannot be released by UI navigation |
| Approval | Enter never grants effects; physical match distinct from plan approval; stale pasted/queued input; changed plan/target revokes approval; hard holds never become eligible through repeated yes/force; scoped retained-layout authorization stays bounded |
| Output consistency | One typed use/layout assessment drives card, plan, CLI and each log projection; known/unknown states distinct; full choices and warning context survive concise/plain/narrow/resize paths; debug remains structured |
| Actual environment | Controlled software fixtures first; then native Linux namespace/process/disposable-file cases where authorized; separate named expendable-disk/controller and unassisted novice trials before hardware/operator claims |

These tests must reuse existing independent target/custody controls. Avoid
rewriting the oracle from the new assessment producer. A fake mount tree proves
parsing and decision logic, not complete host visibility or real HBA behavior.
Record exact host/kernel/tool/source identities and unavailable prerequisites.

## 7. Scope limits and priority

Prioritise unified truthful usage/layout presentation, entry-route parity,
default-on-log selection recovery, and explicit rescue/system dependency tests.
Preserve the existing safety mechanisms while reducing duplicated rule ownership.
No new automatic deactivation workflow or universal storage-stack framework is
needed for this amendment.

This review did not establish a live wrong-target or mounted-disk execution
bypass. It found existing protections and concrete integration/UX gaps. Linux
visibility can be limited by namespaces, permissions, unusual topology and hidden
controller relationships; the product must explain those limits and withhold
affected operations rather than promise every environment can always proceed.

## Source references

Primary documentation checked 5 December 2026; repository links are immutable.

[C1]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L216-L245
[C2]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L14715-L14720
[C3]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L11329-L11443
[C4]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L11446-L11452
[C5]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L14868-L14898
[C6]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L7649-L7838
[C7]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L7839-L7903
[C8]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L7904-L7961
[C9]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L8895-L8958
[C10]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L8120-L8187
[C11]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L11807-L11972
[C12]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L15195-L15236
[C13]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L9046-L9074
[C14]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/tests/test_probe.py#L206-L316
[C15]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/tests/test_ui_09.py#L409-L455
[C16]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L10383-L10415
[C17]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L2797-L2970
[C18]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L15539-L15562
[C19]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/tools/disktest_launcher.py#L491-L528
[C20]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L15342-L15350
[C21]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L15061-L15075
[C22]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/tools/disktest_launcher.py#L585-L592
[U1]: https://man7.org/linux/man-pages/man8/lsblk.8.html
[U2]: https://man7.org/linux/man-pages/man8/wipefs.8.html
[U3]: https://man7.org/linux/man-pages/man5/proc_pid_mountinfo.5.html
[U4]: https://man7.org/linux/man-pages/man8/losetup.8.html
