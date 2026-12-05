# RC3 follow-up: Windows feasibility and implementation design

**Checked:** 5 December 2026, AEDT. **Status:** source/official-document research
and proposed implementation plan; no Windows port, Windows execution or physical
qualification was performed. The reviewed runtime is published RC2 at
`78ca6ece36e40464babc7e9bd76958fb7a380866`, SHA-256
`13d0681c807627d29d5c6b451ff1ba04b4b43f02c069164e7301db27922b4feb`.

## 1. Decision

Treat **native Windows 10 support as a required product target**, as requested.
Implement it through explicit platform capabilities, not a table replacing Linux
command names. Windows 7 is a separate desirable legacy target with a deliberate
runtime/custody decision; its feasibility must not silently weaken the Windows 10
or Linux contracts. Start with portable CLI/planning and inventory, then qualify
each real operation against the actual Windows tower/HBA configuration.

Breaking changes to CLI, internal types and backend structure are authorized by
the owner. The earlier RC3 review's Python-minimum/deployment constraints are
therefore decisions that can be reconsidered with evidence. The single-file,
standard-library artifact remains a useful preference, but preserving it must not
justify an unauditable native-API shim or falsely portable safety model.

**FACT:** Windows supplies the necessary classes of APIs for device handles,
storage queries, volume exclusion, process groups and asynchronous I/O. **INFERENCE:**
a robust Windows backend is technically plausible. **UNVERIFIED:** DiskTest's
equivalent custody, device binding, interruption, persistence and HBA behavior on
Windows. A successful `--help`, a running fio binary or a JSON fixture cannot
establish those operational properties.

## 2. The actual portability boundary

RC2 imports `fcntl`, `termios` and `pwd` unconditionally before argument parsing.
These modules are Unix-only in CPython. Native Windows therefore encounters an
import barrier even for help/simulation, before the deeper Linux behavior is
considered. This is a source/platform-contract conclusion, not a Windows test
result. [Runtime imports][src-imports]; [fcntl][py-fcntl]; [termios][py-termios];
[pwd][py-pwd].

| Current responsibility | Linux dependency in RC2 | Windows design boundary |
| --- | --- | --- |
| CLI/bootstrap | Unix imports, effective UID, uname/sysconf, Linux labels | Portable composition root; load platform facilities only after capability selection |
| Discovery/identity | lsblk, sysfs, block ioctls, major/minor and instance data | Typed storage/device/volume topology from Windows APIs and verified native observations |
| Target binding | Pinned `/proc/self/fd/N` paths and inherited descriptors | Owned native device handle and a proven worker binding; numeric disk path alone is insufficient |
| Ownership/activity | flock, mount/holder/swap checks, target/controller namespaces | Cooperative ownership plus Windows volume/system-use exclusion and retained handles |
| Worker supervision | fork, signals, pidfd/subreaper, POSIX pipe readiness | Windows process/job/handle lifecycle and Windows pipe-I/O implementation |
| Terminal input | termios/raw input and POSIX signals | Console/redirected-input adapter with the same fresh-decision and stop semantics |
| Persistence and installation | UID/mode trust, POSIX directories/locks, shell functions | Windows ACL/reparse-point trust, native paths and an explicit Windows installer/launcher |
| Operations | parted, wipefs, udevadm, blockdev, ext4 tools, protocol barriers | Per-operation Windows implementations, each with declared evidence/side effects |

Sources: [local workers][src-workers], [ownership][src-ownership],
[discovery][src-discovery], [target pinning][src-pinning], [operation tools][src-tools],
[launcher][src-launcher], [installer][src-installer]. Windows Python `selectors`
supports sockets but not pipes; the existing pipe readiness mechanism cannot be
made portable merely by choosing `DefaultSelector` on Windows. [Python selectors][py-selectors]

There is an important naming boundary: current `config.platform` and `PLATFORMS`
describe deployment/acceptance routes, including HPE/Sun guidance. Introduce a
distinct `HostPlatform`/backend identity. Running on Windows must not change the
intended-system acceptance policy or make a generic local pass certify an OEM
deployment. [Current platform catalog][src-catalog]

## 3. Windows 10 and Windows 7 runtime policy

The official Python 3.14 Windows documentation explicitly supports Windows 10 and
newer; it directs Windows 7 users to Python 3.8 and Windows 8.1 users to Python
3.12. Python 3.8 reached upstream end-of-life on 7 October 2024. Those facts make
Windows 7 a real packaging/support decision, not a harmless lower version number.
[Python Windows support][py-windows]; [Python lifecycle][py-lifecycle]

**PROPOSAL:** choose a currently supported CPython runtime for the primary native
Windows 10 lane and record exact build, architecture and tool versions. Start
with x64 on the actual workshop installation; do not silently claim every Windows
10 build, SKU or 32-bit combination. Capability tests and an explicit supported
build list decide any older Windows 10 lane. Windows 11 can share the backend but
needs its own execution evidence before appearing in the support table.

Record the OS servicing profile separately from application compatibility.
Microsoft lists 14 October 2025 as the Windows 10 Home/Pro support end and notes
separate LTSC lifecycles. Exact edition and any applicable extended-servicing
status therefore belong in the qualification record; that lifecycle fact does
not cancel the requested Windows 10 compatibility target. [Windows lifecycle][win-lifecycle]

Windows 7 cannot be made compatible with a modern shared core merely by selecting
a Python 3.8 backend. Every module imported by that entrypoint must parse on
Python 3.8, use compatible standard-library APIs and load compatible dependencies.
This includes CLI, models, policy, renderers and module initialization. Conditional
OS imports do not repair unsupported syntax in a shared module.

Resolve a short Windows 7 decision gate before raising the project baseline.
The central recommendation is one modern shared core targeting Python 3.11 or
newer, conditional on the actual workshop baseline and this explicit legacy
decision. The available choices are:

1. **Retain a Python 3.8-compatible shared core.** Test every shared imported
   module and dependency under that interpreter, while using supported modern
   interpreters on primary hosts. Any native Windows 7 operation still needs
   separate process-custody, handle/driver, console and hardware qualification.
2. **Define a bounded legacy report-reader/launcher artifact.** This is a separate,
   explicitly limited product scope with its own compatible imports and schema
   tests. It cannot import the modern core, grant disk-operation authority or make
   the modern runtime execute on Windows 7. Report viewing or directing the user
   to a compatible host is not native Windows 7 disk-testing support.
3. **Defer Windows 7.** Record its unsupported status and a compatible-host route;
   proceed with the single modern core without maintaining a second application
   fork or compatibility branches that no declared product actually uses.

The central decisions document should select and record the disposition before
implementation. Do not silently substitute Wine, WSL or Linux VM execution for
native Windows evidence. Backend isolation remains useful for OS mechanisms; it
does not isolate the interpreter requirements of shared code.

Native tool availability is encouraging but not sufficient. fio documents
Windows 7/Server 2008 R2 as its minimum and provides Windows-specific I/O behavior;
smartmontools has a Windows implementation. Their published platform support
does not establish that a particular HBA driver exposes every command or member
disk. The actual binary build and controller path belong in the capability
snapshot. [fio][fio-doc]; [smartmontools Windows source][smart-win]

## 4. Device identity, topology and exclusive effects

### Open and retain an actual target

Windows `CreateFileW` can open a physical-disk or volume handle for direct access.
The documented physical path form is `\\.\PhysicalDriveN`; direct disk access
has administrative and opening/share requirements. A volume's extents can span
multiple physical disks. These are distinct object types, not interchangeable
spellings. [CreateFileW][win-create]; [volume extents][win-extents]

`IOCTL_STORAGE_GET_DEVICE_NUMBER` returns a device/partition number, but Microsoft
only guarantees its stability until removal or restart. Therefore the number is
an address in the current session, not a durable drive identity. Build a typed
target context from the opened handle, observed device identifiers, geometry,
topology and a current attachment epoch. Revalidate before each effect and after
any relevant change; conflicting or unavailable independent identity remains
restrictive. [Device-number contract][win-number]

`IOCTL_STORAGE_QUERY_PROPERTY` provides device/adapter descriptors and capability
queries. Validate variable-length buffer sizes, offsets, encodings and unavailable
fields before accepting them. The access-alignment descriptor separates logical
sector size, physical sector size and offsets. Keep those units explicit and
cross-check them with native protocol observations where available. Do not turn
an absent field into zero or assume sector-format/protection support because an
API returned successfully. [Storage properties][win-property]; [alignment descriptor][win-align]

### Map all uses of the target, not only drive letters

**PROPOSAL:** discover volume GUIDs and extents, mount paths, system/boot roles,
pagefile/dump use and applicable composite/encrypted/virtual storage relationships.
Exclude the active system's storage and any unresolved sharing/backing relation.
Drive-letter absence is not proof that a disk is idle. Fail closed on topology
that the backend cannot establish, rather than assuming a familiar-looking
physical-disk number is safe.

Use a cooperative target/controller ownership mechanism with explicit security
and abandonment semantics, plus the necessary OS exclusion for each operation.
A named mutex by itself does not prevent another application using the disk;
an OS volume lock by itself does not coordinate all DiskTest session state.

Microsoft documents that `FSCTL_LOCK_VOLUME` fails for system/pagefile volumes and
open files. Its lock is handle-scoped and is released when that handle closes.
`FSCTL_DISMOUNT_VOLUME` does not perform the same in-use check, and an unlocked
dismounted volume can be remounted. Therefore dismount success cannot replace
exclusive access or pre-effect revalidation. [Volume lock][win-lock];
[dismount semantics][win-dismount]

Any lock, dismount, offline action or temporary-layout change is a declared side
effect in the reviewed procedure. The discovery phase must not silently perform
these operations just to make a diagnostic command succeed. Preserve original
state and report partial/failed restoration; do not promise rollback of arbitrary
device effects.

### Prove that the worker uses the approved object

The critical gap is between a retained Windows handle and a third-party tool that
reopens `PhysicalDriveN` itself. RC2's descriptor pinning cannot be replaced by a
displayed path plus an assumption that the tool opened the same device. An
identity check before and after a mutation cannot undo a wrong-target write.

Evaluate two explicit routes: a code-owned worker operating on a specifically
inherited/duplicated device handle; or a native tool adapter with a separately
demonstrated equivalent binding contract. If neither proof exists, that mutating
operation is unavailable. Use capability-based admission so read-only inventory
still works without pretending full qualification is supported. This is a design
requirement; this audit did not establish that current Windows fio accepts an
externally pinned handle.

## 5. Windows process custody, cancellation and I/O

### Process containment is a native backend

Job Objects manage related processes as a unit. Ordinary `CreateProcess` children
join a parent's job by default, but breakaway settings and alternative creation
paths matter. Windows 7 permits only one job association and has no nested jobs;
Windows 8 introduced nesting. Treat these differences as capability boundaries.
[Job Objects][win-jobs]; [assignment constraints][win-assign]

For Windows 10, investigate creation-time association through
`PROC_THREAD_ATTRIBUTE_JOB_LIST`, documented for Windows 10 and newer, together
with an explicit inherited-handle list. Configure the job before admitting work.
`JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE` terminates associated processes when the last
job handle closes; do not accidentally inherit a handle that defeats that
last-owner contract. These primitives require adversarial implementation tests;
their presence is not itself proof of complete DiskTest custody.
[Process attributes][win-attributes]; [job limits][win-job-limits]

The supervisor must witness preparation, dispatch, launch, stop requests and
actual terminal settlement through owned handles/receipts. Keep every failure
after reservation attached to the same dispatch identity. Test caller death at
each creation/assignment boundary, job-assignment failure, inherited outer jobs,
child/grandchild escape attempts, output failure, handle leaks and target removal.
Do not silently fall back to an uncontained process when job association fails.

Windows 7's potential suspended-create/assign/resume route needs a separate proof
for the parent-death window and non-nested outer-job restrictions. The existence
of `CREATE_SUSPENDED` is not a complete containment argument. An unsupported
hosting arrangement must be reported before effects rather than bypassing the
job boundary to keep running.

### Cancellation requests are not completion evidence

`TerminateJobObject` terminates associated processes, while `CancelIoEx` requests
cancellation of I/O issued in the current process. `CancelIoEx` does not wait for
all requests to finish; a request can ultimately complete normally, be cancelled,
or fail differently. Keep buffers, overlapped structures and target custody alive
until owned terminal completion is observed. Never credit interrupted bytes from
an inferred stop. [Job termination][win-terminate]; [I/O cancellation][win-cancel]

Stopping a userspace process also does not prove that a firmware self-test or a
controller operation has stopped. Declare those capabilities independently.
Unknown activity remains a hold; a fixed timeout cannot justify releasing
ownership or launching replacement mutations.

For unbuffered I/O, offsets/lengths and buffer alignment have explicit Windows
requirements; obtain logical/physical sector information rather than inserting
a universal 512-byte assumption. Validate alignment, short completions and exact
range coverage. Define the persistence/barrier evidence for each backend;
`FlushFileBuffers` is a Windows flush primitive, not measured proof of the entire
HBA/drive power-loss behavior. [File buffering][win-buffering]; [flush primitive][win-flush]

### Pipes, console and native argument handling

Provide a Windows pipe pump using a reviewed native overlapped-I/O adapter or a
small bounded reader-thread design, with explicit blocking, shutdown and handle
lifetime rules. Keep supervision/control responsive while consuming large stdout
and stderr. Do not retrofit pipe polling through a selector that only supports
sockets on this platform.

Console input and redirected stdin need different adapters. Start with a reliable
line/plain mode, then qualify richer console controls. ConPTY is documented from
Windows 10 version 1809, so it cannot be a universal Windows 7 or all-Windows-10
prerequisite. Console capability detection should affect presentation, not drive
acceptance or whether a selected complete log is recorded. [ConPTY][win-conpty]

Record a semantic argv array and the actual native invocation representation.
Windows `CreateProcess` receives a command-line string; Python documents its
sequence conversion against Microsoft C-runtime parsing rules. This is distinct
from POSIX `shlex` quoting. [Python Windows arguments][py-subprocess] Use code-owned
adapters, explicit executable identities and `shell=False`/direct process creation;
test spaces, quotes, Unicode and long paths against the actual binaries. Do not
use arbitrary PowerShell or batch text as the platform execution authority.

## 6. Operation support must be declared independently

| Capability | Initial Windows target | Gate before claiming support |
| --- | --- | --- |
| Help, plan, simulation, report decoding | Portable core first | No Unix import/API requirement; identical domain outcomes and strict schemas |
| Host/tool doctor and disk inventory | First native Windows capability | Actual enumeration/topology, bounded errors, no side effects, ordinary/elevated behavior distinguished |
| SMART/protocol observations | Capability-by-controller adapter | Actual smartctl JSON/return contracts and HBA/member-disk identity; unsupported fields remain unknown |
| Full read and sample verification | After handle/custody backend | Approved target binding, exact coverage, aligned I/O, cancellation and completion proof |
| Firmware self-test | Separate per-protocol capability | Start/query/stop semantics and attribution proven on the actual driver/controller |
| Payload write/compare | After all safety and persistence gates | Exclusion, pinned worker target, all close/stop failures, exact ranges and persistence evidence |
| Partition/filesystem scratch lifecycle | Separate Windows operation design | Explicit reviewed metadata effects and rollback limits; filesystem choice and resulting evidence are not assumed equivalent to ext4/e2fsck |
| Deallocation, device removal, specialised formats | Explicitly unsupported until implemented and qualified | No guessed substitute for blkdiscard, sg_start or protocol-specific barriers |

fio supports Windows-native asynchronous I/O and documents limitations such as
synchronous engines not providing direct I/O there. Its output/capability and
process models therefore need Windows-specific contracts. smartmontools' Windows
implementation contains multiple ATA/SCSI/NVMe/controller routes; availability
is driver/path-specific, not a promise that every Linux HBA adapter exists on
Windows. Microsoft documents StorNVMe as available from Windows 8.1 and its
current feature tables for Windows 10 version 1903 onward. Identify the actual
driver rather than inferring NVMe functionality from an OS name.
[fio][fio-doc]; [smartmontools][smart-win]; [StorNVMe][win-stornvme]

For Windows-native API work, the preview/log must name the actual operation,
parameters, target binding, effects and result. Do not manufacture a copyable shell
command that was never run. The common execution model should accommodate a
code-owned native action as well as an external command while preserving one
approval and evidence authority.

## 7. Packaging, minimal abstractions and implementation order

A Python `ctypes` backend can in principle call Windows APIs without a runtime
package dependency. That does not make it automatically smaller or safer: ABI
sizes, calling conventions, pointer ownership, variable buffers, handle cleanup
and error propagation all need tests. Prototype the smallest custody/device
slice, compare its maintenance cost with a narrowly scoped binding dependency or
helper, and record the decision. Do not implement a general foreign-function
framework or duplicate all Linux policy in a Windows class hierarchy.

Use narrow ports for host discovery, target custody, process supervision,
storage operations, persistence and terminal input. Keep policy/planning/evidence
shared. Capabilities carry evidence/reason and backend identity; OS branching
belongs at composition and native adapters, not scattered through every formatter
or operation. Shared action semantics do not imply identical OS mechanisms.

Windows installation must have explicit per-user/system behavior, absolute tool
identity, trusted binary resolution, ACL/reparse-point rules, private output
creation and atomic update/rollback. Current POSIX ownership/mode checks and shell
installer are not Windows trust checks. Keep the main process unprivileged where
possible for planning/reporting; elevation is explicit before privileged target
work and triggers fresh target/plan validation. Test native terminal, PowerShell,
Command Prompt, redirected output and process launch outside a shell.

| Increment | Deliverable | Evidence / stop condition |
| --- | --- | --- |
| WIN-01 | Platform/capability contracts and exact support matrix | Linux contract tests unchanged; unsupported OS yields a meaningful result without import failure |
| WIN-02 | Portable CLI/simulation/report and Windows terminal/log adapter | Real Windows 10 interpreter tests; machine stdout is valid structured output, human/raw streams do not corrupt framing |
| WIN-03 | Windows supervisor on disposable controlled processes | Job/handle/parent-death/large-pipe/interrupt fixtures pass; no uncontained fallback |
| WIN-04 | Read-only discovery and topology | Actual Windows 10 tower/HBA evidence, system/volume/composite exclusions and access-denied controls |
| WIN-05 | Bound-handle reads on disposable files, then authorised media | Exact range/alignment/identity/cancellation tests; actual HBA target identity required |
| WIN-06 | Mutations and firmware capabilities individually | Named-operation qualification, fresh approval, custody/persistence and failure tests; unavailable operations remain unavailable |
| WIN-07 | Installer/support documentation and optional Windows 7 lane | Exact package/runtime/tool hashes, native-host matrix, explicitly bounded legacy disposition |

RC3 can restructure the interfaces and run safe Windows experiments without
claiming a completed Windows port. Because Windows 10 is a mandatory target, a
release that lacks its declared required qualification must state that incomplete
scope explicitly; successful Linux tests cannot close it. Do not let an exploratory
Windows 7/BSD/macOS ambition silently consume the Linux workshop correctness work
or create a generic fallback that admits unverified effects.

## 8. Evidence needed from the workshop and unresolved questions

Before physical qualification, record the actual Windows build/architecture,
Python/tool binaries, HBA model/firmware/driver, operating mode, exposed member vs
logical devices, target transports and intended test operations. These are future
qualification inputs, not blockers to the current report or portable design.

The decisive unknowns are whether each HBA path exposes reliable independent
identity and required protocol commands, how device removal/driver stalls affect
owned handles, which process creation model the chosen tools use, whether their
target access can meet the binding contract, and what persistence/firmware evidence
the driver exposes. No benchmark, Windows execution or HBA claim is fabricated
to fill those gaps. Native virtual-disk/file tests establish software behavior;
physical media/controller and unassisted operator qualification remain distinct.

## Sources

All external sources below are primary project/vendor documentation or source,
checked 5 December 2026. Their facts inform the proposed design; they do not
constitute DiskTest Windows test receipts.

[src-imports]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L8-L45
[src-workers]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L4710-L5014
[src-ownership]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L6333-L6401
[src-discovery]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L7615-L7983
[src-pinning]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L12641-L12684
[src-tools]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L10185-L10205
[src-catalog]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L9163-L9255
[src-launcher]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/tools/disktest_launcher.py#L126-L199
[src-installer]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/install.py#L7-L28
[py-fcntl]: https://docs.python.org/3/library/fcntl.html
[py-termios]: https://docs.python.org/3/library/termios.html
[py-pwd]: https://docs.python.org/3/library/pwd.html
[py-selectors]: https://docs.python.org/3/library/selectors.html
[py-windows]: https://docs.python.org/3.14/using/windows.html#supported-windows-versions
[py-lifecycle]: https://devguide.python.org/versions/
[py-subprocess]: https://docs.python.org/3.14/library/subprocess.html#converting-an-argument-sequence-to-a-string-on-windows
[win-lifecycle]: https://learn.microsoft.com/en-us/lifecycle/products/windows-10-home-and-pro
[win-create]: https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-createfilew
[win-extents]: https://learn.microsoft.com/en-us/windows/win32/api/winioctl/ni-winioctl-ioctl_volume_get_volume_disk_extents
[win-number]: https://learn.microsoft.com/en-us/windows/win32/api/winioctl/ni-winioctl-ioctl_storage_get_device_number
[win-property]: https://learn.microsoft.com/en-us/windows/win32/api/winioctl/ni-winioctl-ioctl_storage_query_property
[win-align]: https://learn.microsoft.com/en-us/windows/win32/api/winioctl/ns-winioctl-storage_access_alignment_descriptor
[win-lock]: https://learn.microsoft.com/en-us/windows/win32/api/winioctl/ni-winioctl-fsctl_lock_volume
[win-dismount]: https://learn.microsoft.com/en-us/windows/win32/api/winioctl/ni-winioctl-fsctl_dismount_volume
[win-jobs]: https://learn.microsoft.com/en-us/windows/win32/procthread/job-objects
[win-assign]: https://learn.microsoft.com/en-us/windows/win32/api/jobapi2/nf-jobapi2-assignprocesstojobobject
[win-attributes]: https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-updateprocthreadattribute
[win-job-limits]: https://learn.microsoft.com/en-us/windows/win32/api/winnt/ns-winnt-jobobject_basic_limit_information
[win-terminate]: https://learn.microsoft.com/en-us/windows/win32/api/jobapi2/nf-jobapi2-terminatejobobject
[win-cancel]: https://learn.microsoft.com/en-us/windows/win32/api/ioapiset/nf-ioapiset-cancelioex
[win-buffering]: https://learn.microsoft.com/en-us/windows/win32/fileio/file-buffering
[win-flush]: https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-flushfilebuffers
[win-conpty]: https://learn.microsoft.com/en-us/windows/console/createpseudoconsole
[win-stornvme]: https://learn.microsoft.com/en-us/windows-hardware/drivers/storage/nvme-features-supported-by-stornvme
[fio-doc]: https://fio.readthedocs.io/en/latest/fio_doc.html
[smart-win]: https://www.smartmontools.org/static/doxygen/os__win32_8cpp.html
