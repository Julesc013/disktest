# RC3: Linux distributions, Intel macOS and BSD feasibility

**Status:** investigated design and qualification plan; no platform implementation or hardware qualification is claimed.

**Checked:** 5 December 2026, Australia/Melbourne.

**Review baseline:** `8f3b4aac26467ad4c93ffeb42ece45032591c8e9`; executable remains DiskTest `0.9.0-rc.2`. Code references below pin the published RC2 source at `78ca6ece36e40464babc7e9bd76958fb7a380866`.

**Scope:** Linux distribution portability, Intel macOS and individual BSD systems. Windows is addressed in [WINDOWS-FEASIBILITY.md](WINDOWS-FEASIBILITY.md). This audit implements the user's latest authorization to consider breaking changes; it does not weaken target, approval, custody or evidence requirements.

## 1. Recommendation

**Keep Debian and the workshop's HBAs as the reference environment. Qualify Arch through the same Linux implementation. Build platform boundaries now; develop Intel macOS and FreeBSD as separately qualified backends.** Other BSD systems remain investigation targets until there is an identified machine, maintainer and operation matrix.

The principal finding is that DiskTest is **Linux-specific, not simply Debian-specific**. Debian appears in package guidance; Linux assumptions run through device identity, process custody, path pinning, topology, persistence and recovery. Replacing command names cannot establish equivalent behavior on another operating system. Conversely, duplicating all orchestration for each Linux distribution would add maintenance without addressing the actual differences.

A portable core should own decisions and results. Platform providers should own the native mechanisms that make those decisions enforceable. The alternative-command system should select an implementation only after its required capabilities and evidence contracts are satisfied. An installed executable is a discovery fact, not authority to operate on a disk.

**Proposed delivery order:** portable core and platform-neutral CLI/reporting; Debian regression preservation; Arch qualification; Windows 10 implementation and qualification under its separate mandatory-target plan; bounded Intel macOS and FreeBSD inventory experiments; individually gated read and mutation operations. Completing an experiment must not silently promote an operating system to supported status.

## 2. What the current source actually assumes

The README explicitly promises Linux, Python 3.8+ and native utilities for real operations. Its installation table is labelled “Typical Debian/Ubuntu packages”; this is not evidence that the runtime requires an apt-based distribution. The baseline already has useful tool discovery and a host-capability report. [C1] [C8]

| Area | Source evidence | Consequence for the redesign |
| --- | --- | --- |
| Imports and host model | Unconditional `fcntl`, `termios`, `pwd`; POSIX credentials; fixed `SAFE_PATH`. [C2] | Platform-neutral help, parsing and replay must import without loading device or terminal providers. Preserve trusted executable resolution. |
| Device identity and topology | `Probe` uses `/sys/dev/block`, sysfs relationships and `/proc/swaps`; inventory and activity inspection use Linux task/device state. [C3] | Identity includes attachment generation and parent/consumer relationships, beyond a path or serial number. Another OS needs its own topology provider. |
| Geometry | `independent_block_geometry` checks Linux and an architecture allowlist, uses Linux block ioctls, verifies major/minor identity and validates alignment. [C4] | Keep ABI constants within a reviewed Linux implementation. They are not operator configuration. Independent validation must remain available or the operation must be unavailable. |
| Ownership | `Ownership` uses root-owned `/run/drivecheck` locks and `flock`; `OwnershipSet` combines physical and stable identities, including sysfs path and disk sequence. [C5] | Separate platform locking from the invariant of one owner for the actual target. Retain the Linux namespace while old and new releases can coexist. |
| Worker custody | Native worker supervision uses `fork`, Unix sockets and descriptor transfer. The launcher specifically requires Linux subreaper and pidfd behavior. [C6] [C7] | Do not treat numeric PID signalling or process groups as a portable substitute for stable custody. Native runtime and launcher mechanisms are distinct code paths today. |
| Pinned access | Execution binds verified descriptors through `/proc/self/fd/N`; directory identity checks also depend on procfs. [C9] | Other platforms need a proven handle-based access strategy. Reopening a remembered pathname is not an equivalent fallback. |
| Operation semantics | Flush, partition refresh, wipe, GPT creation, ext4 formatting, checking and `dd` arguments are Linux/GNU oriented. `udevadm settle` participates in refresh. [C10] | A provider must implement the operation's postconditions, not merely supply a command with a similar name. |
| Evidence destinations | Secure directory handling, recovery checks and backing-device guards combine descriptor checks with Linux topology. [C11] | Portable logging must still reject a destination on the tested device and detect changes. A generic `Path` wrapper cannot replace backing-volume analysis. |

The source already distinguishes a host report from hardware qualification. Preserve that distinction while replacing loosely coupled checks with typed capability results carrying reason, scope and provenance. [C8]

## 3. Linux distributions: a manageable first expansion

### 3.1 One backend, explicit capabilities

**Fact:** `lsblk` obtains information from sysfs and the udev database; its documentation warns against relying on default output columns and describes synchronization issues after device changes. [U1] The existing Linux provider should therefore request explicit fields, validate their schema and account for topology changes. A distribution name is insufficient evidence that these features or the required data are available.

**Proposal:** select the Linux backend by OS, then evaluate requirements individually: trusted utility resolution; required arguments and output schemas; kernel process-handle behavior; device identity and geometry; readable consumer topology; supported I/O engine; persistence commands; and terminal capabilities. Use distro identification only to improve installation guidance and record reproducibility metadata.

At minimum, capability results should distinguish:

- **Available:** the necessary probe passed for a stated operation and scope.
- **Unavailable:** a known prerequisite is absent or explicitly unsupported.
- **Unverified:** the prerequisite could not be established, including permission failures or ambiguous output.
- **Qualified:** a separate validation record covers the particular implementation and environment; availability alone never supplies this status.

Do not encode `if arch: use this workflow` or a blanket `linux_supported = true`. Return actionable failures such as an unsupported JSON field or missing custody primitive, and keep independent operations usable where their own requirements are met.

### 3.2 Package recipes and executable trust

Official Arch repositories publish `fio` and `smartmontools`, making a concrete second-distribution trial reasonable. Their availability does not establish every required tool, option or HBA path. [U2] [U3] Produce a reviewed package-hint table for Debian and Arch; add Fedora or another family when its recipe and tests have been checked. Installation hints should remain data. Installing packages or changing system services should not occur as a side effect of a test.

Distinguish GNU tools from superficially similar BusyBox or BSD utilities. The present `dd` invocation depends on flags such as byte-count semantics and progress output. A minimal Linux installation cannot qualify by supplying an executable named `dd`. Likewise, absence of systemd is not automatically disqualifying, but a workflow requiring `udevadm settle` needs a separately verified topology-synchronization implementation when that facility is absent. [C10]

`SAFE_PATH` currently excludes `/usr/local/bin`. Broadening it indiscriminately would change the executable trust boundary. [C2] Resolve tools from a finite set of platform-approved locations or an explicitly configured, validated absolute path; record the selected path, ownership/trust result, version and relevant features. Package managers and user shell configuration must not silently change the elevated executable selected for an approved operation.

### 3.3 Kernel, architecture and libc boundaries

Linux pidfds are OS-specific process handles. [U4] The launcher already tests actual open, signal and wait behavior and refuses numeric-PID degradation. [C7] Preserve feature probes rather than claiming that one kernel version or a recent Python interpreter proves the complete custody contract.

The Python baseline should be decided once for the project, including the Windows requirement. Raising it can remove compatibility adapters, but it does not remove kernel, architecture, libc or device-driver requirements. Start qualified Linux deployment with the actual workshop architecture; add other architectures only through their own ABI and supervision tests. A musl-based distribution, an unusual kernel build and a restricted container should report their real capability results instead of inheriting a desktop Linux approval.

**Proposed Linux matrix:** Debian is the reference; Arch is the required first additional distribution; another distribution is optional additional coverage. Record exact OS, kernel, architecture, Python, utility and driver versions in qualification evidence. Passing a container's parser and process tests does not qualify physical storage access.

## 4. Intel macOS: feasible core, substantially different device backend

### 4.1 Identity, topology and access

Apple documents IOMedia as representing real and virtual media, including partitions and RAID structures, and describes BSD names as dynamically assigned. [U5] **Inference:** `/dev/diskN` or `/dev/rdiskN` must be treated as a current access name, not durable target identity. A macOS provider needs the whole-device/partition relationship, registry attachment identity, geometry, writable state, mounted consumers and reattachment detection. A serial number cannot replace the whole model.

Disk Arbitration provides appearance, disappearance and description notifications together with approval callbacks for mount/unmount/eject activity. Apple also warns that unusual media events can alter callback order. [U6] A native adapter must own that event lifecycle and translate it into the same internal state transitions used elsewhere. User concern about uncontrolled callbacks is a reason to confine them to this boundary, not to ignore the OS's supported notification mechanism.

Claiming a disk, requesting unmount and holding an open device are separate steps requiring explicit outcomes. Do not describe a successful unmount as perpetual exclusivity, assume every writer participates in arbitration, or assume unplugging can be prevented. Revalidate topology and the pinned target at the appropriate operation boundaries; unknown ownership or consumer state blocks mutation.

### 4.2 Concrete HBA and SMART limitation

The official smartmontools installation documentation lists Darwin/macOS builds. [U7] However, its current `smartctl` manual states that Darwin SCSI support is not implemented, describes macOS NVMe support through NVMeSMARTLib, and identifies additional SAT-driver requirements for some USB/FireWire access. [U8]

**Implication:** installing smartmontools on an Intel Mac does not establish SAS/HBA coverage comparable to the Debian workshop. Qualify a tuple of OS release, driver, controller, transport, firmware, device type and operation. Report missing protocol access plainly. Do not replace a required SMART or firmware-test result with a generic “disk healthy” conclusion from filesystem or ordinary read success.

The `fio` project supports multiple operating systems but explicitly documents platform-specific features and engines: Linux `libaio`/`io_uring` are different from POSIX AIO and Windows engines. [U9] Share operation intent and result parsing where schemas match; select and validate native engine behavior separately, including exact ranges, alignment, caching, process behavior and termination.

### 4.3 Persistence and custody are release gates

Apple's archived `fsync` documentation distinguishes draining host buffers from forcing a drive's volatile cache to permanent storage, and describes `F_FULLFSYNC` as a stronger request. [U10] This is API background, **not proof** that any current raw-device/controller combination satisfies DiskTest's persistence requirement. A macOS backend needs a documented native barrier for its actual access path, observed outcomes and hardware-specific qualification; an unsupported or ambiguous barrier leaves completion unproven.

Linux `/proc/self/fd`, subreaper behavior and pidfds cannot be inherited on macOS. Before launching real test workers, specify how handles remain associated with the approved target, how child and descendant lifetime is tracked, how cancellation is delivered without PID reuse races, and what happens if the supervisor fails. A POSIX process group alone is an insufficient implementation claim; the port must demonstrate the invariant under hostile or stalled children.

**Proposed macOS progression:** importable CLI, report/replay and simulator; nonmutating inventory and supported health queries; pinned bounded reads; full reads; only then separately approved destructive operations. Starting firmware self-tests changes device state and belongs in its own gated category. Do not include it in an “inventory/read-only” milestone.

No Intel macOS release range or HBA model is qualified by this audit. Select actual available Intel hardware and a defined OS range before making a compatibility promise. Archived Apple guides identify relevant interfaces; implementation must verify behavior and currently available APIs on the selected releases.

## 5. FreeBSD: a distinct candidate, not a generic BSD backend

FreeBSD's GEOM tooling describes storage classes and their provider/consumer relationships, with facilities for inspecting topology and machine-readable output. [U11] This is a foundation for a topology provider, not a substitute for checking every consumer relevant to an operation. The design must cover mounted filesystems, swap and layered storage in the selected environment; incomplete mappings block destructive access and evidence destinations whose backing storage is uncertain.

FreeBSD CAM exposes device inspection and capacity queries through `camcontrol`. The same utility also exposes state-changing and destructive functions. [U12] Therefore allowlisting an executable name is insufficient. Operation definitions must identify the particular action, approved arguments, side effects, output contract and supported target mapping. Do not let an “alternative command” data entry change an observation into a reset, format, sanitize or firmware operation.

Device access, stable identity and the relationship between block I/O and protocol pass-through endpoints require explicit FreeBSD implementation. Linux major/minor, disk sequence and sysfs relationships cannot simply be renamed. Nor should Linux `/proc/self/fd/N` pinning be assumed available with equivalent semantics.

FreeBSD offers process descriptors through `pdfork`, including lifetime behavior affected by descriptor closure and flags. [U13] It also provides process-reaper controls through `procctl`; acquiring reaper status affects subsequently created descendants, making setup order part of correctness. [U14] These are promising custody primitives. They are not source-compatible replacements for Linux pidfds, and a descriptor for one child is not by itself proof of the entire worker tree's terminal state.

**Proposal:** implement a dedicated FreeBSD supervisor only after tests cover descriptor inheritance and closure, parent death, child exit/reaping, descendant escape attempts, cancellation and ambiguous terminal states. Prove which process owns each resource throughout the lifecycle. Keep platform-specific callbacks and native error handling behind this interface.

The first FreeBSD experiment should cover CLI/report/simulation, topology and nonmutating device observations. Subsequent reads, firmware tests, writes, partition changes and persistence barriers need separate gates. Linux's temporary GPT/ext4 workflow must not silently become a UFS or ZFS workflow: filesystem choice changes commands, postconditions, retained artifacts and what the operator approves. A test that does not need a filesystem should not create one to imitate the existing workflow.

NetBSD, OpenBSD and DragonFly BSD are distinct systems. Their tools having related names, or a portable utility listing them, does not qualify DiskTest's topology, ownership, process or persistence requirements. Keep them explicitly unqualified until a separate provider and test owner exist.

## 6. Proposed capability and support matrix

This table is a **target sequence**, not a declaration of current support. “Qualified” means recorded evidence for an operation/environment combination, not a global OS badge.

| Capability | Debian reference | Additional Linux, beginning with Arch | Intel macOS | FreeBSD |
| --- | --- | --- | --- | --- |
| CLI, report/replay, simulator | Preserve and expand regression tests | Same core and packaging checks | First portable milestone | First portable milestone |
| Inventory, identity, topology | Existing Linux implementation; retain its gates | Same provider; verify fields and environment | New IOKit/Disk Arbitration provider | New GEOM/CAM provider |
| Health observations | Per protocol/controller | Same rules; verify transport reachability | Only proven interfaces; Darwin SCSI limitation applies | Per CAM/controller/driver evidence |
| Worker custody and cancellation | Preserve and strengthen native/launcher contracts | Probe actual kernel behavior | New native design; no Linux fallback | New process-descriptor/reaper design |
| Pinned reads and exact coverage | Preserve range/evidence requirements | Qualify native tools and engine behavior | After identity and custody gates | After identity and custody gates |
| Firmware self-test | Separate state-changing action | Separately qualified | Unavailable until lifecycle proven | Unavailable until lifecycle proven |
| Writes, partitioning, filesystem work | Existing gates plus physical qualification | Explicit operation qualification | Deferred until native preconditions proven | Deferred until native preconditions proven |
| Persistence, recovery and safe log placement | Preserve existing refusal rules | Verify native mapping and barriers | New proof required | New proof required |

Every capability result should include the selected provider, relevant versions, evidence origin, target scope, observation time and invalidation conditions. Device removal, reattachment, geometry change or consumer change can invalidate a previous result. Unsupported operations remain visible with an explanation; the UI must not silently remove a failed requirement from the procedure.

## 7. Architecture changes to make now

Create a small set of explicit platform interfaces: `DeviceAccess`, `StorageTopology`, `ProcessSupervisor`, `ToolResolver`, `EvidenceDestination` and `TerminalInput`. Keep native implementations together by OS. The portable workflow owns operation ordering, approval state, cancellation intent, results and events. It should not contain platform-specific ioctl constants or shell commands.

Operation definitions can carry stable identifiers, effect category, capability requirements, default parameters, display text and result/evidence schema. Native implementations remain reviewed code. Arbitrary shell fragments, executable callbacks or filesystem operations must not become user-editable configuration in the name of removing hardcoding.

Use explicit outcomes for expected unavailable or unsupported capabilities; use typed exceptions for actual failures. A failed probe must preserve its reason and native details in debug evidence. Avoid catch-all exception handling that converts “unknown” into an empty device list or an apparently successful optional step.

All providers should emit the same structured events, including internal API calls and state transitions where no external command exists. Record arguments, outcomes, selected capabilities, timing and invalidations once. Human and machine renderers consume these events; they must not reconstruct missing native evidence from display strings. This also prevents a macOS or FreeBSD implementation from quietly providing less debug detail than Linux.

Delete compatibility code only after identifying the contract it serves. Python-version shims can be removed with a declared baseline change. Linux lock coordination with still-deployable older releases protects concurrent ownership and needs a migration decision. User-facing historical aliases can be retired deliberately; target custody and evidence completeness cannot be retired as “legacy complexity.”

## 8. Validation, sequencing and completion criteria

1. **Extract without expanding authority.** Move Linux-specific imports and services behind interfaces. Run existing regression coverage and positive controls; verify denied operations still do not execute.
2. **Qualify the portable surface.** Exercise CLI/help, simulation, event replay and report generation on each selected OS without disk access. Parser fixtures should include unfamiliar fields, truncation, localisation, duplicate identities and permission failures.
3. **Qualify native custody and I/O on disposable files.** Use controlled child processes to test cancellation, supervisor death, blocked pipes, output pressure and descriptor lifetime. Verify exact byte ranges and alignment. These tests establish software behavior only.
4. **Qualify Linux distribution behavior.** Run the same contracts on Debian and Arch; capture actual capabilities rather than asserting equality from package versions. Resolve discrepancies in shared code or explicit native implementations.
5. **Run separately authorized physical qualification.** Use known expendable media and a recorded controller/driver/firmware matrix. Exercise unplug/replug, reused device names, new mounts, HBA resets, persistence failures, cancellation and recovery. Log placement must remain safe as topology changes.
6. **Publish support by operation.** Include tested versions and exclusions, capability-failure examples and representative complete evidence. An untested feature is unverified, not passed. Release gates must remain open where hardware or native supervision proof is missing.

For workshop planning, collect the tower's Debian version, architecture, HBA model/firmware/driver, SATA/SAS/NVMe mix, sector formats and intended Windows configuration. For macOS/FreeBSD, first identify available machines and expendable media. These are implementation inputs; their absence does not block this design report, but it prevents honest physical-support claims or a reliable porting schedule.

This audit used source inspection and official documentation. It did not execute disk utilities against devices, run native macOS/FreeBSD tests, change runtime code or qualify any physical controller. The next chat can begin with interface extraction and fixtures while preserving these unresolved gates.

## Sources and verification notes

Primary web references were checked on **5 December 2026**. Live upstream pages can change; qualification records should pin tool releases and source revisions. Apple archive pages are explicitly historical API guidance, not current hardware certification. Source-derived conclusions and proposed implementation choices are distinguished in the text.

[C1]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/README.md#L20
[C2]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L1
[C3]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L7357
[C4]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L7235
[C5]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L6333
[C6]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L4710
[C7]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/tools/disktest_launcher.py#L126
[C8]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L15106
[C9]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L12672
[C10]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L9729
[C11]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L1930
[U1]: https://man7.org/linux/man-pages/man8/lsblk.8.html
[U2]: https://archlinux.org/packages/extra/x86_64/fio/
[U3]: https://archlinux.org/packages/extra/x86_64/smartmontools/
[U4]: https://man7.org/linux/man-pages/man2/pidfd_open.2.html
[U5]: https://developer.apple.com/library/archive/documentation/DeviceDrivers/Conceptual/IOKitFundamentals/Families_Ref/Families_Ref.html
[U6]: https://developer.apple.com/library/archive/documentation/DriversKernelHardware/Conceptual/DiskArbitrationProgGuide/ArbitrationBasics/ArbitrationBasics.html
[U7]: https://github.com/smartmontools/smartmontools/blob/main/doc/INSTALL.md
[U8]: https://github.com/smartmontools/smartmontools/blob/main/src/smartctl.8.in
[U9]: https://fio.readthedocs.io/en/latest/fio_doc.html
[U10]: https://developer.apple.com/library/archive/documentation/System/Conceptual/ManPages_iPhoneOS/man2/fsync.2.html
[U11]: https://man.freebsd.org/cgi/man.cgi?query=geom&sektion=8&format=html
[U12]: https://man.freebsd.org/cgi/man.cgi?query=camcontrol&sektion=8&format=html
[U13]: https://man.freebsd.org/cgi/man.cgi?query=pdfork&sektion=2
[U14]: https://man.freebsd.org/cgi/man.cgi?query=procctl&sektion=2&format=html
